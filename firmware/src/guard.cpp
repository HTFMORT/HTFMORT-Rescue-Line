#include "guard.h"
#include "comms.h"
#include "config.h"
#include "display.h"
#include "leds.h"
#include "motors.h"
#include "power.h"
#include "servos.h"
#include "show.h"
#include "servomap.h"
#include "turn.h"

namespace Guard {

// ---------------------------------------------------------------- saved ---
static const uint16_t EE_ADDR = 0x7E00;        // the screen settings are at 0x7F00
static const uint32_t MAGIC = 0x48544731;      // "HTG1"
struct Saved { uint32_t magic; uint16_t limitMa; uint8_t shMin, shMax, shSet, sum; };
static Saved S;
// since Dec 29, 2026: the other servos and the motors. An extra record, so what is saved in the first one stays.
static const uint16_t EE_ADDR2 = 0x7C00;       // servomap.cpp has 0x7D00
static const uint32_t MAGIC2 = 0x48544C32;     // "HTL2"
static const uint8_t MORE = ServoMap::COUNT - 1;                 // servo 1, 2, 3 = both claws, camera
struct Saved2 { uint32_t magic; uint16_t motMa; uint8_t lo[MORE], hi[MORE], set, sum; };
static Saved2 X;
static bool loaded = false;                    // false = the EEPROM did not answer yet
static bool dirty = false;                     // changed, but not in the EEPROM yet: tried again every 2 s

static uint8_t sumOf(Saved s) {
  s.sum = 0;
  uint8_t c = 0x5A, b[10];                     // the 10 bytes in use, not the padding
  memcpy(b, &s, sizeof b);
  for (uint8_t v : b) c = (c << 1 | c >> 7) ^ v;
  return c;
}
static uint8_t sumOf(const Saved2 &s) {
  uint8_t c = 0xC3, b[13];                     // everything in front of the sum
  memcpy(b, &s, sizeof b);
  for (uint8_t v : b) c = (c << 1 | c >> 7) ^ v;
  return c;
}
static bool sane(const Saved2 &s) {
  if (s.magic != MAGIC2 || s.sum != sumOf(s) || (s.motMa && (s.motMa < GUARD_MOT_MIN || s.motMa > GUARD_MOT_MAX))) return false;
  for (uint8_t i = 0; i < MORE; i++) if (s.lo[i] >= s.hi[i] || s.hi[i] > 180) return false;
  return true;
}
static void apply() {                          // only the channels of the known servos are limited, all others are open
  for (uint8_t i = 0; i < NUM_SERVO_CH; i++) {
    uint8_t k = 0;
    while (k < ServoMap::COUNT && ServoMap::ch(k) != i) k++;
    bool known = k < ServoMap::COUNT;
    Servos::setLimits(i, known ? servoMin(k) : 0, known ? servoMax(k) : 180);
  }
}

static void load() {
  Saved t;
  Saved2 u;
  if (!Display::eeRead(EE_ADDR, (uint8_t *)&t, sizeof t) || !Display::eeRead(EE_ADDR2, (uint8_t *)&u, sizeof u)) return;
  loaded = true;
  if (sane(u)) X = u;
  if (t.magic == MAGIC && t.sum == sumOf(t) && t.limitMa >= GUARD_LIMIT_MIN && t.limitMa <= GUARD_LIMIT_MAX && t.shMin < t.shMax && t.shMax <= 180) S = t;
  apply();
}
static bool save() {
  S.magic = MAGIC;
  S.sum = sumOf(S);
  X.magic = MAGIC2;
  X.sum = sumOf(X);
  apply();
  Saved t;
  Saved2 u;
  loaded = Display::eeWrite(EE_ADDR, (const uint8_t *)&S, sizeof S) && Display::eeRead(EE_ADDR, (uint8_t *)&t, sizeof t) &&
           t.magic == MAGIC && t.sum == S.sum && t.sum == sumOf(t) &&
           Display::eeWrite(EE_ADDR2, (const uint8_t *)&X, sizeof X) && Display::eeRead(EE_ADDR2, (uint8_t *)&u, sizeof u) &&
           u.sum == X.sum && sane(u);
  dirty = !loaded;
  return loaded;
}
static void before() { if (!loaded && !dirty) load(); }      // a change must not wipe what is saved there

// -------------------------------------------------------------- readings ---
struct Reading { uint32_t t; uint16_t ma; };
static const uint8_t N = 32;                   // one every 50 ms: 1.6 s
static const uint32_t WINDOW = GUARD_HOLD_MS * 9 / 8;       // 1 reading in 8 may be lower: 1 s of high current is left
struct Watch {                                 // the last second of one supply
  Reading ring[N];
  uint8_t used, head;
  uint32_t since, lastAt, onAt;
  uint16_t held, topHeld, topPeak;
  bool wasOn;
  void clear() { used = 0; held = 0; since = millis(); }
  uint16_t heldNow(uint32_t now);
  bool feed(const Power::Rail &r, uint32_t now);
  bool blind(uint8_t relay, const Power::Rail &r);
};
static Watch V, M;                             // servos, motors
static uint8_t fresh = 0;                      // servo readings that were not handed to the telemetry yet

// The current that was there for the whole last second: "held > threshold" is exactly "too high for 1 s".
// A servo that pushes draws its current in bursts, so 1 reading in 8 may be lower.
uint16_t Watch::heldNow(uint32_t now) {
  if (now - since < WINDOW) return 0;
  uint16_t v[N];
  uint8_t n = 0;
  for (uint8_t i = 0; i < used; i++) {
    const Reading &r = ring[(head + N - 1 - i) % N];
    if (now - r.t > WINDOW) break;
    uint8_t k = n++;
    for (; k && v[k - 1] > r.ma; k--) v[k] = v[k - 1];
    v[k] = r.ma;
  }
  return n < 8 ? 0 : v[n / 8];                 // too few readings (I2C trouble): no judgement
}
bool Watch::feed(const Power::Rail &r, uint32_t now) {   // false = no new reading
  if (!r.at || r.at == lastAt) return false;
  if ((int32_t)(r.at - lastAt) > 300) clear();           // a gap in the readings: a whole second is needed again
  lastAt = r.at;
  int32_t a = abs(r.ma);
  ring[head] = {now, (uint16_t)min(a, (int32_t)65535)};
  head = (head + 1) % N;
  if (used < N) used++;
  held = heldNow(now);
  return true;
}
bool Watch::blind(uint8_t relay, const Power::Rail &r) {
  if (!Power::relay(relay)) return false;
  uint32_t now = millis();
  return now - onAt > 1000 && (!r.at || (int32_t)(now - r.at) > 1000);
}

// ------------------------------------------------------------------ trip ---
static bool trip_ = false, cut_ = false, relaxOk = true;
static uint32_t count = 0, tripAt = 0, beepAt = 0;
static uint8_t beeps = 0;
static int tMa = 0, tLimit = 0;
static int16_t tAngle[NUM_SERVO_CH];
static bool mTrip = false;                     // the motors
static uint32_t mCount = 0, mTripAt = 0;
static int mMa = 0, mLimit = 0;

static void alarm() { beeps = 3; beepAt = millis(); }

static void report(const char *what) {
  char b[200];
  snprintf(b, sizeof b, "{\"err\":\"%s: %d.%02d A for 1 s, limit %d.%02d A\",\"guard\":%d}", what,
           tMa / 1000, tMa % 1000 / 10, tLimit / 1000, tLimit % 1000 / 10, cut_ ? 2 : 1);
  Comms::event(b);
  Serial.print(F("! servo protection: "));
  Serial.println(b);
}

static void trip() {
  tMa = V.held;
  tLimit = S.limitMa;
  for (uint8_t i = 0; i < NUM_SERVO_CH; i++) tAngle[i] = Servos::angle(i);
  trip_ = true;
  Servos::block(true);
  relaxOk = Servos::relaxAll();
  tripAt = millis();
  count++;
  if (Show::partyOn()) Show::stopParty();      // its music would cover the beeps
  alarm();
  report("servos relaxed");
  V.clear();
}

// Motors: stop, then relay 1 off (like the watchdog in main.cpp when the motor driver is lost). The servos keep their
// power, a raised arm stays up. Only ARM switches the motors on again.
static void sampleMotors(uint32_t now) {
  bool on = Power::relay(1);
  if (on != M.wasOn) {
    M.wasOn = on;
    M.clear();
    if (on) { M.onAt = now; mTrip = false; }
  }
  if (!on || !M.feed(Power::motor(), now)) return;
  M.topPeak = max(M.topPeak, M.ring[(M.head + N - 1) % N].ma);
  M.topHeld = max(M.topHeld, M.held);
  if (!X.motMa || M.held <= X.motMa) return;
  mMa = M.held;
  mLimit = X.motMa;
  mTrip = true;
  mTripAt = now;
  mCount++;
  Show::stopSpin();
  Turn::cancel();
  Motors::stop();
  Power::setRelay(1, false);
  if (Show::partyOn()) Show::stopParty();      // its music would cover the beeps
  alarm();
  char b[120];
  snprintf(b, sizeof b, "{\"err\":\"motor power cut: %d.%02d A for 1 s, limit %d.%02d A\",\"mguard\":1}", mMa / 1000, mMa % 1000 / 10, mLimit / 1000, mLimit % 1000 / 10);
  Comms::event(b);
  Serial.print(F("! motor protection: "));
  Serial.println(b);
}

void reset() {
  trip_ = cut_ = false;
  beeps = 0;
  Servos::block(false);
  V.clear();
}

void begin() {
  memset(&S, 0, sizeof S);
  S.limitMa = GUARD_LIMIT_MA;
  S.shMax = 180;
  memset(&X, 0, sizeof X);
  for (uint8_t &h : X.hi) h = 180;
  loaded = dirty = false;
  for (uint8_t i = 0; i < NUM_SERVO_CH; i++) tAngle[i] = -1;
  for (uint8_t i = 0; i < 3 && !loaded; i++) load();
}

void sample() {
  uint32_t now = millis();
  static uint32_t tryAt = 0;
  if (!loaded && now - tryAt > 2000) { tryAt = now; if (dirty) save(); else load(); }

  sampleMotors(now);
  bool on = Power::relay(2);
  if (on != V.wasOn) {
    V.wasOn = on;
    V.clear();
    if (on) { V.onAt = now; if (trip_) reset(); }        // somebody pressed ARM: a new start
  }
  if (trip_ && !relaxOk) relaxOk = Servos::relaxAll();   // the servo driver did not hear it: again
  if (!on || !V.feed(Power::servo(), now)) return;       // off, or no new reading
  if (fresh < 8) fresh++;
  if (trip_) {
    if (!cut_ && V.held > GUARD_RELAXED_MA) {            // relaxed for 1 s and something still pulls
      tMa = V.held;
      tLimit = GUARD_RELAXED_MA;
      cut_ = true;
      Power::setRelay(2, false);
      alarm();
      report("servo power cut, relaxing did not help");
    }
    return;
  }
  V.topPeak = max(V.topPeak, V.ring[(V.head + N - 1) % N].ma);
  V.topHeld = max(V.topHeld, V.held);
  if (V.held > S.limitMa) trip();
}

void update() {
  if (!beeps || (int32_t)(millis() - beepAt) < 0) return;
  beeps--;
  beepAt = millis() + 330;
  Leds::beep(900, 200);
}

// ------------------------------------------------------------------- API ---
bool tripped() { return trip_; }
bool powerCut() { return cut_; }
bool blind() { return V.blind(2, Power::servo()); }
uint32_t trips() { return count; }
int tripMa() { return tMa; }
int tripLimit() { return tLimit; }
int tripAngle(uint8_t ch) { return ch < NUM_SERVO_CH ? tAngle[ch] : -1; }

int limitMa() { return S.limitMa; }
bool setLimit(long ma) {
  if (ma < GUARD_LIMIT_MIN || ma > GUARD_LIMIT_MAX) return false;
  before();
  S.limitMa = ma;
  return save();
}
// servo 0 = the shoulder is in the first record, the others in the second one
bool servoSet(uint8_t i) { return i == 0 ? S.shSet : i <= MORE && (X.set >> i & 1); }
int servoMin(uint8_t i) { return !servoSet(i) ? 0 : i ? X.lo[i - 1] : S.shMin; }
int servoMax(uint8_t i) { return !servoSet(i) ? 180 : i ? X.hi[i - 1] : S.shMax; }
static bool store(uint8_t i, uint8_t lo, uint8_t hi, bool on) {
  before();
  if (i == 0) { S.shMin = lo; S.shMax = hi; S.shSet = on; }
  else { X.lo[i - 1] = lo; X.hi[i - 1] = hi; X.set = on ? X.set | 1 << i : X.set & ~(1 << i); }
  return save();
}
bool setServo(uint8_t i, long lo, long hi) {
  if (i > MORE || lo < 0 || hi > 180 || hi - lo < 5) return false;
  return store(i, lo, hi, true);
}
bool clearServo(uint8_t i) { return i <= MORE && store(i, 0, 180, false); }

bool motorTripped() { return mTrip; }
bool motorBlind() { return X.motMa && M.blind(1, Power::motor()); }
uint32_t motorTrips() { return mCount; }
int motorTripMa() { return mMa; }
int motorTripLimit() { return mLimit; }
int motorLimitMa() { return X.motMa; }
bool setMotorLimit(long ma) {
  if (ma && (ma < GUARD_MOT_MIN || ma > GUARD_MOT_MAX)) return false;
  before();
  X.motMa = ma;
  return save();
}
void zeroMotorPeaks() { M.topHeld = M.topPeak = 0; }

void remap() {
  apply();
  for (uint8_t i = 0; i < NUM_SERVO_CH; i++) tAngle[i] = -1;      // angles by channel: they would get the wrong names
}
void zeroPeaks() { V.topHeld = V.topPeak = 0; }

size_t json(char *out, size_t n, bool samples) {
  size_t k = snprintf(out, n, "{\"st\":%d,\"bl\":%d,\"lim\":%d,\"held\":%u,\"top\":%u,\"pk\":%u,\"sh\":[%d,%d,%d],\"mem\":%d", cut_ ? 2 : trip_ ? 1 : 0,
                      blind(), S.limitMa, V.held, V.topHeld, V.topPeak, shoulderMin(), shoulderMax(), S.shSet, loaded);
  if (trip_ && k < n) {
    k += snprintf(out + k, n - k, ",\"tr\":[%d,%d,%lu],\"ts\":[", tMa, tLimit, (unsigned long)((millis() - tripAt) / 1000));
    uint8_t m = 0;
    for (uint8_t i = 0; i < NUM_SERVO_CH && m < 6 && k < n; i++)
      if (tAngle[i] >= 0) k += snprintf(out + k, n - k, "%s[%u,%d]", m++ ? "," : "", i, tAngle[i]);
    if (k < n) k += snprintf(out + k, n - k, "]");
  }
  if (samples) {                                          // every reading since the last telemetry: the Pi logs them
    if (k < n) k += snprintf(out + k, n - k, ",\"ma\":[");
    uint8_t m = min(fresh, V.used);
    for (uint8_t i = m; i > 0 && k < n; i--) k += snprintf(out + k, n - k, "%s%u", i < m ? "," : "", V.ring[(V.head + N - i) % N].ma);
    if (k < n) k += snprintf(out + k, n - k, "]");
    fresh = 0;
  }
  if (k < n) k += snprintf(out + k, n - k, "}");
  return min(k, n - 1);
}
size_t motorJson(char *out, size_t n) {
  size_t k = snprintf(out, n, "{\"st\":%d,\"bl\":%d,\"lim\":%d,\"held\":%u,\"top\":%u,\"pk\":%u", mTrip, motorBlind(), X.motMa, M.held, M.topHeld, M.topPeak);
  if (mTrip && k < n) k += snprintf(out + k, n - k, ",\"tr\":[%d,%d,%lu]", mMa, mLimit, (unsigned long)((millis() - mTripAt) / 1000));
  if (k < n) k += snprintf(out + k, n - k, "}");
  return min(k, n - 1);
}
size_t limitsJson(char *out, size_t n) {
  size_t k = 0;
  for (uint8_t i = 0; i < ServoMap::COUNT && k < n; i++) k += snprintf(out + k, n - k, "%s[%d,%d,%d]", i ? "," : "[", servoMin(i), servoMax(i), servoSet(i));
  if (k < n) k += snprintf(out + k, n - k, "]");
  return min(k, n - 1);
}
}  // namespace Guard
