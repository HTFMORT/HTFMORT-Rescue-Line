#include "servos.h"
#include "bus.h"
#include "config.h"

namespace Servos {

static const uint8_t MODE1 = 0x00, MODE2 = 0x01, LED0_ON_L = 0x06, ALL_LED_OFF_H = 0xFD,
                     PRESCALE = 0xFE;

static bool ok = false;
static float usPerTick = 4.88f;
static float cur[NUM_SERVO_CH];    // current angle, < 0 = relaxed
static float tgt[NUM_SERVO_CH];
static uint32_t lastUpdate = 0;
static float lim[NUM_SERVO_CH][2];  // limits in use
static bool limited[NUM_SERVO_CH];  // narrower than config.h
static bool blocked_ = false;

static bool writeTicks(uint8_t ch, uint16_t on, uint16_t off) {
  uint8_t b[4] = {uint8_t(on & 0xFF), uint8_t(on >> 8), uint8_t(off & 0xFF), uint8_t(off >> 8)};
  return Bus::write(Wire, ADDR_PCA9685, LED0_ON_L + 4 * ch, b, 4);
}

static bool writeAngle(uint8_t ch, float deg) {
  const ServoCal &c = SERVO_CAL[ch];
  float us = c.usMin + (c.usMax - c.usMin) * (deg / 180.0f);
  uint16_t ticks = (uint16_t)lroundf(us / usPerTick);
  return writeTicks(ch, 0, ticks);
}

bool begin() {
  digitalWrite(PCA_OE_PIN, HIGH);   // outputs disabled while we configure
  pinMode(PCA_OE_PIN, OUTPUT);
  for (uint8_t i = 0; i < NUM_SERVO_CH; i++) {
    cur[i] = tgt[i] = -1;
    lim[i][0] = SERVO_CAL[i].degMin;
    lim[i][1] = SERVO_CAL[i].degMax;
  }

  if (!Bus::probe(Wire, ADDR_PCA9685)) { ok = false; return false; }
  uint8_t prescale = (uint8_t)lroundf((float)PCA_OSC_HZ / (4096.0f * SERVO_FREQ_HZ)) - 1;
  usPerTick = (prescale + 1) * 1e6f / (float)PCA_OSC_HZ;

  ok = Bus::write8(Wire, ADDR_PCA9685, MODE1, 0x10);          // sleep
  ok &= Bus::write8(Wire, ADDR_PCA9685, PRESCALE, prescale);
  ok &= Bus::write8(Wire, ADDR_PCA9685, MODE2, 0x04);         // totem-pole outputs
  ok &= Bus::write8(Wire, ADDR_PCA9685, MODE1, 0x20);         // wake, auto-increment
  delay(1);
  ok &= Bus::write8(Wire, ADDR_PCA9685, MODE1, 0xA0);         // restart + AI
  ok &= Bus::write8(Wire, ADDR_PCA9685, ALL_LED_OFF_H, 0x10); // every channel full OFF
  if (ok) digitalWrite(PCA_OE_PIN, LOW);                      // enable outputs
  return ok;
}

bool present() { return ok; }

void setLimits(uint8_t ch, float lo, float hi) {
  if (ch >= NUM_SERVO_CH) return;
  const ServoCal &c = SERVO_CAL[ch];
  lim[ch][0] = max(lo, (float)c.degMin);
  lim[ch][1] = min(hi, (float)c.degMax);
  limited[ch] = lim[ch][0] > c.degMin || lim[ch][1] < c.degMax;
}
void block(bool on) { blocked_ = on; }
bool blocked() { return blocked_; }

bool setAngle(uint8_t ch, float deg) {
  if (!ok || blocked_ || ch >= NUM_SERVO_CH || isnan(deg)) return false;
  if (deg < lim[ch][0]) deg = lim[ch][0];
  if (deg > lim[ch][1]) deg = lim[ch][1];
  tgt[ch] = deg;
  if (cur[ch] < 0 || SERVO_MAX_DEG_PER_S == 0) {   // first command: go straight there
    cur[ch] = deg;
    return writeAngle(ch, deg);
  }
  return true;
}

bool setMicros(uint8_t ch, uint16_t us) {
  if (!ok || blocked_ || ch >= NUM_SERVO_CH) return false;
  us = constrain(us, 400, 2600);
  const ServoCal &c = SERVO_CAL[ch];
  float deg = (us - (float)c.usMin) * 180.0f / (c.usMax - c.usMin);
  if (limited[ch]) {
    deg = constrain(deg, lim[ch][0], lim[ch][1]);
    us = (uint16_t)lroundf(c.usMin + (c.usMax - c.usMin) * (deg / 180.0f));
  }
  cur[ch] = tgt[ch] = deg;
  return writeTicks(ch, 0, (uint16_t)lroundf(us / usPerTick));
}

void relax(uint8_t ch) {
  if (!ok || ch >= NUM_SERVO_CH) return;
  cur[ch] = tgt[ch] = -1;
  writeTicks(ch, 0, 0x1000);   // bit 12 of OFF = full off
}

bool relaxAll() {
  if (!ok) return false;
  for (uint8_t i = 0; i < NUM_SERVO_CH; i++) cur[i] = tgt[i] = -1;
  return Bus::write8(Wire, ADDR_PCA9685, ALL_LED_OFF_H, 0x10);
}

int angle(uint8_t ch) { return (ch < NUM_SERVO_CH && cur[ch] >= 0) ? (int)lroundf(cur[ch]) : -1; }

void update() {
  if (!ok) return;
  uint32_t now = millis();
  float dt = (now - lastUpdate) / 1000.0f;
  lastUpdate = now;
  if (SERVO_MAX_DEG_PER_S == 0) return;
  float step = SERVO_MAX_DEG_PER_S * dt;
  for (uint8_t ch = 0; ch < NUM_SERVO_CH; ch++) {
    if (cur[ch] < 0 || tgt[ch] < 0 || cur[ch] == tgt[ch]) continue;
    float d = tgt[ch] - cur[ch];
    cur[ch] = (fabsf(d) <= step) ? tgt[ch] : cur[ch] + (d > 0 ? step : -step);
    writeAngle(ch, cur[ch]);
  }
}
}  // namespace Servos
