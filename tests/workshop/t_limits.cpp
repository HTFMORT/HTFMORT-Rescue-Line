// Min / max of all four servos and the current limit of the motors: the real guard.cpp, servomap.cpp, servos.cpp and power.cpp
// on simulated chips. Prints ok / FAIL for every case.
#include "Arduino.h"
#include <functional>
#include <string>
#include "bus.h"
#include "comms.h"
#include "config.h"
#include "display.h"
#include "guard.h"
#include "leds.h"
#include "motors.h"
#include "power.h"
#include "servomap.h"
#include "servos.h"
#include "show.h"
#include "turn.h"
uint32_t g_millis = 1000; TwoWire Wire, Wire2; SerialStub Serial;
static uint8_t ee[0x8000]; static bool eeOk = true, inaOk = true; static int beepsN = 0, stops = 0, fails = 0; static std::string evt;
static std::function<int(uint32_t)> mot = [](uint32_t) { return 0; };
namespace Display { bool eeRead(uint16_t a, uint8_t *b, size_t n) { if (!eeOk) return false; memcpy(b, ee + a, n); return true; }
bool eeWrite(uint16_t a, const uint8_t *b, size_t n) { if (!eeOk) return false; memcpy(ee + a, b, n); return true; } }
namespace Comms { void event(const char *j) { evt = j; } }
namespace Leds { void beep(uint16_t, uint16_t) { beepsN++; } }
namespace Show { bool partyOn() { return false; } void stopParty() {} void stopSpin() {} }
namespace Motors { void stop() { stops++; } } namespace Turn { void cancel() {} }
void digitalWrite(int, int) {}
namespace Bus {
bool probe(TwoWire &, uint8_t) { return true; } bool write8(TwoWire &, uint8_t, uint8_t, uint8_t) { return true; } bool write16be(TwoWire &, uint8_t, uint8_t, uint16_t) { return true; }
bool write(TwoWire &, uint8_t, uint8_t, const uint8_t *, size_t) { return true; }
bool read16be(TwoWire &, uint8_t addr, uint8_t reg, uint16_t &v) {
  if (reg == 0xFE) { v = 0x5449; return true; } if (addr == ADDR_INA_MOT && !inaOk) return false;
  v = reg == 2 ? 9600 : (uint16_t)(int16_t)((addr == ADDR_INA_MOT ? (Power::relay(1) ? mot(g_millis) : 0) : 150) * 2); return true; } }
static void run(int ms) { static uint32_t t20 = 0, t50 = 0; for (uint32_t e = g_millis + ms; g_millis < e;) { g_millis += 2; if (g_millis - t50 >= 50) { t50 = g_millis; Power::update(); Guard::sample(); ServoMap::update(); } if (g_millis - t20 >= 20) { t20 = g_millis; Servos::update(); } Guard::update(); } }
static void ok(bool c, const char *what, long v = -99999) { printf("%s %s", c ? "ok  " : "FAIL", what); if (v != -99999) printf("  (%ld)", v); puts(""); fails += !c; }
static int goes(int c, int deg) { Servos::setAngle(c, deg); run(1500); return Servos::angle(c); }
static void boot() { Power::setArmed(false); Servos::begin(); ServoMap::begin(); Guard::begin(); run(100); }
static int until(int ms) { uint32_t t = g_millis; while (!Guard::motorTripped() && g_millis - t < (uint32_t)ms) run(2); return Guard::motorTripped() ? g_millis - t : -1; }
static void fresh() { Power::setArmed(false); mot = [](uint32_t) { return 300; }; run(300); Power::setArmed(true); run(1500); Guard::zeroMotorPeaks(); beepsN = stops = 0; evt = ""; }
int main() {
  memset(ee, 0xFF, sizeof ee);
  // what is on his robot now: the record of Dec 27, limit 3 A, shoulder 40..140
  struct { uint32_t m; uint16_t l; uint8_t a, b, s, sum; } old = {0x48544731, 3000, 40, 140, 1, 0}; { uint8_t c = 0x5A, b[10]; memcpy(b, &old, 10); for (uint8_t v : b) c = (c << 1 | c >> 7) ^ v; old.sum = c; } memcpy(ee + 0x7E00, &old, 10);
  Power::begin(); boot(); char j[300];
  ok(Guard::limitMa() == 3000 && Guard::shoulderMin() == 40 && Guard::shoulderMax() == 140, "what he saved with the older firmware is still there");
  ok(Guard::motorLimitMa() == 0 && !Guard::servoSet(1) && Guard::servoMax(1) == 180, "motor limit off, claws and camera open"); Guard::limitsJson(j, sizeof j); puts(j);
  Power::setArmed(true); run(300); ok(goes(7, 175) == 175 && goes(1, 175) == 140, "claw free, shoulder limited");
  ok(Guard::setServo(1, 80, 170) && Guard::setServo(2, 60, 130) && Guard::setServo(3, 20, 90), "limits for both claws and the camera saved"); int b0 = Servos::angle(7); run(500); ok(Servos::angle(7) == b0, "saving moves nothing", b0);
  ok(goes(7, 175) == 170 && goes(7, 10) == 80, "claw L 80..170"); ok(goes(4, 0) == 60 && goes(4, 180) == 130, "claw R 60..130"); ok(goes(3, 0) == 20 && goes(3, 180) == 90, "camera 20..90"); ok(goes(1, 0) == 40 && goes(0, 170) == 170, "shoulder as before, other channels free");
  ok(!Guard::setServo(1, 90, 92) && !Guard::setServo(1, 100, 50) && !Guard::setServo(1, -1, 90) && !Guard::setServo(1, 90, 181) && !Guard::setServo(4, 10, 90) && Guard::servoMin(1) == 80, "nonsense refused");
  Power::setArmed(false); run(200); uint8_t n[4] = {7, 1, 4, 3}; ok(!ServoMap::set(n), "shoulder and claw L change places"); Power::setArmed(true); run(300); ok(goes(7, 180) == 140 && goes(1, 180) == 170, "the limits went along");
  boot(); Power::setArmed(true); run(300); ok(Guard::servoMin(2) == 60 && goes(3, 180) == 90 && Guard::limitMa() == 3000, "all still there after a restart");
  ok(Guard::clearServo(1) && !Guard::servoSet(1) && Guard::servoSet(2) && goes(1, 180) == 180, "clear: only that servo is open again");
  // motors
  fresh(); mot = [](uint32_t) { return 9000; }; int d = until(6000); Guard::motorJson(j, sizeof j); ok(d < 0 && strstr(j, "\"top\":9000"), "no limit set: 9 A for 6 s changes nothing, only measured"); puts(j);
  ok(!Guard::setMotorLimit(500) && !Guard::setMotorLimit(16000) && !Guard::setMotorLimit(-1) && Guard::setMotorLimit(6000), "limit 6 A saved, nonsense refused");
  fresh(); mot = [](uint32_t t) { return t / 100 % 12 < 8 ? 12000 : 1500; }; d = until(15000); ok(d < 0, "12 A for 0.8 s again and again (starting, turning): stays quiet", d);
  fresh(); mot = [](uint32_t) { return 5900; }; ok(until(15000) < 0, "5.9 A for 15 s: below the limit");
  fresh(); Servos::setAngle(3, 50); mot = [](uint32_t) { return 7350; }; d = until(3000); run(1200); ok(d >= 950 && d <= 1250, "7.35 A all the time: fires after about 1 s, ms", d);
  ok(!Power::relay(1) && stops > 0, "tracks and piston stopped, motor relay off"); ok(Power::relay(2) && Servos::angle(3) == 50 && !Guard::tripped(), "servos keep their power, a raised arm stays up"); ok(beepsN == 3, "3 beeps", beepsN); puts(evt.c_str());
  ok(evt.find("motor power cut: 7.35 A for 1 s, limit 6.00 A") != std::string::npos && evt.find("mguard") != std::string::npos, "event says why"); Guard::motorJson(j, sizeof j); puts(j);
  run(5000); ok(Guard::motorTripped() && !Power::relay(1), "stays off, does not start again by itself"); mot = [](uint32_t) { return 200; }; Power::setArmed(true); run(300); ok(!Guard::motorTripped() && Power::relay(1), "ARM: ready again"); ok(Guard::motorTrips() == 1, "counted once");
  fresh(); mot = [](uint32_t) { return -7350; }; ok(until(3000) > 0, "sensor turned round (minus): fires too");
  fresh(); inaOk = false; run(3000); ok(Guard::motorBlind() && !Guard::motorTripped(), "sensor silent: says 'not protected'"); inaOk = true; run(300); ok(!Guard::motorBlind(), "and again fine");
  Guard::setMotorLimit(0); inaOk = false; run(3000); ok(!Guard::motorBlind(), "limit off: no such warning"); inaOk = true; Guard::setMotorLimit(6000); boot(); ok(Guard::motorLimitMa() == 6000 && Guard::servoMin(2) == 60, "motor limit there after a restart");
  eeOk = false; ok(!Guard::setServo(3, 30, 80) && Guard::servoMin(3) == 30, "EEPROM silent: used, but says not saved"); eeOk = true; run(2500); boot(); ok(Guard::servoMin(3) == 30 && Guard::motorLimitMa() == 6000 && Guard::limitMa() == 3000, "saved later by itself");
  ee[0x7C00 + 7] ^= 0x41; boot(); ok(Guard::servoMin(2) == 0 && Guard::motorLimitMa() == 0 && Guard::shoulderMin() == 40, "damaged record: open, the shoulder keeps its own");
  puts(fails ? "SOMETHING FAILED" : "ALL OK"); return fails;
}
