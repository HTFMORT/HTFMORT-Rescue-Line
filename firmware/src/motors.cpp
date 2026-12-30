#include "motors.h"
#include "bus.h"
#include "config.h"
#include "power.h"

namespace Motors {

// Yahboom registers (from Yahboom's bsp_motor_iic.h)
static const uint8_t REG_TYPE = 0x01;         // motor type (1 byte + padding)
static const uint8_t REG_DEADZONE = 0x02;     // int16 big-endian
static const uint8_t REG_PWM = 0x07;          // 4 x int16 big-endian
static const uint8_t REG_ENC_TOTAL_HI = 0x20; // M1 hi, 0x21 M1 lo, 0x22 M2 hi ...

static float target[5] = {0};   // index 1..4, percent
static float actual[5] = {0};
static int32_t enc[5] = {0};
static uint32_t lastCmd[5] = {0};
static bool isOnline = false;
static uint32_t powerSince = 0;
static uint32_t lastWrite = 0, lastEnc = 0, lastRetry = 0;
static int16_t lastSent[5] = {0};
static uint8_t failCount = 0;
static uint8_t ybType = YB_MOTOR_TYPE;
static uint16_t ybDeadzone = YB_DEADZONE;
static uint8_t minPct[5] = {0};   // per channel: lowest real output while moving (0 = linear)

// command % -> real output %, lifting small commands above the motor dead zone
static float shaped(uint8_t ch, float a) {
  if (fabsf(a) < 0.5f) return 0;
  float m = minPct[ch];
  float out = m + fabsf(a) * (100.0f - m) / 100.0f;
  return a > 0 ? out : -out;
}

static int clampPct(int v) { return v > 100 ? 100 : (v < -100 ? -100 : v); }

static void setTarget(uint8_t ch, int pct, bool invert) {
  if (ch < 1 || ch > 4) return;
  target[ch] = invert ? -clampPct(pct) : clampPct(pct);
  lastCmd[ch] = millis();
}

static bool writePwm() {
  uint8_t b[8];
  for (uint8_t ch = 1; ch <= 4; ch++) {
    int16_t v = (int16_t)lroundf(shaped(ch, actual[ch]) * YB_PWM_MAX / 100.0f);
    lastSent[ch] = v;
    b[(ch - 1) * 2] = uint8_t(uint16_t(v) >> 8);
    b[(ch - 1) * 2 + 1] = uint8_t(uint16_t(v) & 0xFF);
  }
  return Bus::write(YB_WIRE, ADDR_YAHBOOM, REG_PWM, b, 8);
}

// Motor type + dead zone, sent each time the Yahboom comes online
static bool configure() {
  if (ybType == 0) return true;
  uint8_t t[2] = {ybType, 0};
  bool ok = Bus::write(YB_WIRE, ADDR_YAHBOOM, REG_TYPE, t, 2);
  delay(100);                       // it saves the type first: a dead zone sent too soon gets lost
  ok &= Bus::write16be(YB_WIRE, ADDR_YAHBOOM, REG_DEADZONE, ybDeadzone);
  delay(20);
  return ok;
}

static void readEncoders() {
  static uint8_t nth = 0;
  nth = (nth + 1) % 10;
  for (uint8_t ch = 1; ch <= 4; ch++) {
    if (nth && ch != MOTOR_LEFT_CH && ch != MOTOR_RIGHT_CH) continue;   // the tracks each time, the others every 10th
    uint16_t hi = 0, lo = 0;
    uint8_t reg = REG_ENC_TOTAL_HI + (ch - 1) * 2;
    if (Bus::read16be(YB_WIRE, ADDR_YAHBOOM, reg, hi) &&
        Bus::read16be(YB_WIRE, ADDR_YAHBOOM, reg + 1, lo)) {
      enc[ch] = (int32_t)((uint32_t(hi) << 16) | lo);
    }
  }
}

void begin() {
  for (uint8_t ch = 1; ch <= 4; ch++) { target[ch] = actual[ch] = 0; minPct[ch] = 0; }
  minPct[MOTOR_LEFT_CH] = minPct[MOTOR_RIGHT_CH] = TRACK_MIN_PCT;
}

void update() {
  uint32_t now = millis();

  // ---- dead-man: commands must keep coming while moving
  for (uint8_t ch = 1; ch <= 4; ch++) {
    if (target[ch] != 0 && now - lastCmd[ch] > DEADMAN_MS) target[ch] = 0;
  }

  // ---- ramp actual toward target
  static uint32_t lastRamp = now;
  float dt = (now - lastRamp) / 1000.0f;
  lastRamp = now;
  float step = MOTOR_RAMP_PCT_PER_S * dt;
  bool changed = false;
  for (uint8_t ch = 1; ch <= 4; ch++) {
    float d = target[ch] - actual[ch];
    float nv = (fabsf(d) <= step) ? target[ch] : actual[ch] + (d > 0 ? step : -step);
    // going to zero or changing direction: no ramp needed through zero
    if (target[ch] == 0 && fabsf(actual[ch]) < 1.0f) nv = 0;
    if (nv != actual[ch]) { actual[ch] = nv; changed = true; }
  }

  // ---- only talk to the Yahboom when it has power (otherwise I2C2 has no pull-ups)
  if (!Power::motorPowered()) {
    isOnline = false;
    powerSince = 0;
    for (uint8_t ch = 1; ch <= 4; ch++) target[ch] = actual[ch] = 0;
    return;
  }
  if (powerSince == 0) powerSince = now;
  if (now - powerSince < YB_BOOT_MS) return;     // let the Yahboom boot

  if (!isOnline) {
    if (now - lastRetry < 1000) return;
    lastRetry = now;
    for (uint8_t ch = 1; ch <= 4; ch++) actual[ch] = 0;
    isOnline = writePwm();
    if (isOnline) configure();
    failCount = 0;
    return;
  }

  if (changed || now - lastWrite >= YB_REFRESH_MS) {
    lastWrite = now;
    if (writePwm()) failCount = 0;
    else if (++failCount >= 3) isOnline = false;
  }
  if (now - lastEnc >= YB_ENCODER_MS) {
    lastEnc = now;
    readEncoders();
  }
}

void drive(int l, int r) {
  setTarget(MOTOR_LEFT_CH, l, MOTOR_LEFT_INVERT);
  setTarget(MOTOR_RIGHT_CH, r, MOTOR_RIGHT_INVERT);
}
void piston(int pct) { setTarget(PISTON_CH, pct, PISTON_INVERT); }
void raw(uint8_t ch, int pct) { setTarget(ch, pct, false); }

void stop() {
  for (uint8_t ch = 1; ch <= 4; ch++) target[ch] = actual[ch] = 0;
  if (isOnline) writePwm();
}

bool online() { return isOnline; }
int outputPct(uint8_t ch) { return (ch >= 1 && ch <= 4) ? (int)lroundf(actual[ch]) : 0; }
bool setType(uint8_t t) {
  if (t > 5) return false;
  ybType = t;
  return isOnline ? configure() : true;
}
bool setDeadzone(uint16_t dz) {
  ybDeadzone = dz;
  return isOnline ? configure() : true;
}
uint8_t type() { return ybType; }
bool setTrackMin(int pct) {
  if (pct < 0 || pct > 90) return false;
  minPct[MOTOR_LEFT_CH] = minPct[MOTOR_RIGHT_CH] = (uint8_t)pct;
  return true;
}
int trackMin() { return minPct[MOTOR_LEFT_CH]; }
int32_t encoder(uint8_t ch) { return (ch >= 1 && ch <= 4) ? enc[ch] : 0; }
}  // namespace Motors
