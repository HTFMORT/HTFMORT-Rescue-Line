// The real servomap.cpp, guard.cpp, servos.cpp, power.cpp and show.cpp (party on the touch screen) on simulated chips:
// does every servo get its signal on the chosen channel, and nothing on the others? Prints ok / FAIL for every case.
#include "Arduino.h"
#include <functional>
#include <set>
#include "bus.h"
#include "comms.h"
#include "config.h"
#include "display.h"
#include "guard.h"
#include "imu.h"
#include "leds.h"
#include "motors.h"
#include "power.h"
#include "servomap.h"
#include "servos.h"
#include "show.h"
#include "turn.h"
#include "ui_config.h"
using namespace ServoMap;
uint32_t g_millis = 1000; TwoWire Wire, Wire2; SerialStub Serial;
static uint8_t ee[0x8000]; static bool eeOk = true, eeW = true, pcaOk = true; static int pulse[16], fails = 0; static std::set<int> used;
namespace Display { bool eeRead(uint16_t a, uint8_t *b, size_t n) { if (!eeOk) return false; memcpy(b, ee + a, n); return true; }
bool eeWrite(uint16_t a, const uint8_t *b, size_t n) { if (!eeOk || !eeW) return false; memcpy(ee + a, b, n); return true; } }
namespace Comms { void event(const char *) {} }
namespace Leds { void beep(uint16_t, uint16_t) {} void setMode(Mode) {} Mode mode() { return OFF; } void setSpeed(float) {} float speed() { return 1; } void setColor(uint8_t, uint8_t, uint8_t) {} void setBrightness(uint8_t) {} uint8_t brightness() { return 9; } uint32_t color() { return 0; } }
namespace Imu { bool present() { return true; } float yaw() { return 0; } }
namespace Motors { void drive(int, int) {} void stop() {} } namespace Turn { void cancel() {} }
void digitalWrite(int, int) {}
namespace Bus {
bool probe(TwoWire &, uint8_t) { return true; }
bool write8(TwoWire &, uint8_t, uint8_t reg, uint8_t v) { if (!pcaOk) return false; if (reg == 0xFD && v & 0x10) memset(pulse, 0, sizeof pulse); return true; }
bool write16be(TwoWire &, uint8_t, uint8_t, uint16_t) { return true; }
bool write(TwoWire &, uint8_t, uint8_t reg, const uint8_t *d, size_t) { if (!pcaOk) return false; int off = d[2] | d[3] << 8, c = (reg - 6) / 4; pulse[c] = off & 0x1000 ? 0 : off; if (pulse[c]) used.insert(c); return true; }
bool read16be(TwoWire &, uint8_t, uint8_t reg, uint16_t &v) { v = reg == 0xFE ? 0x5449 : reg == 2 ? 4800 : 300; return true; } }
static void run(int ms) { static uint32_t t20 = 0, t50 = 0; for (uint32_t e = g_millis + ms; g_millis < e;) { g_millis += 2; if (g_millis - t50 >= 50) { t50 = g_millis; Power::update(); Guard::sample(); ServoMap::update(); } if (g_millis - t20 >= 20) { t20 = g_millis; Servos::update(); } Guard::update(); Show::update(); } }
static void ok(bool c, const char *what) { printf("%s %s\n", c ? "ok  " : "FAIL", what); fails += !c; }
static bool limp() { for (int p : pulse) if (p) return false; return true; }
static void boot() { Power::setArmed(false); memset(pulse, 0, sizeof pulse); Servos::begin(); ServoMap::begin(); Guard::begin(); }
static bool is(int a, int b, int c, int d) { return ch(SHOULDER) == a && ch(CLAW_L) == b && ch(CLAW_R) == c && ch(CAM_TILT) == d; }
static const char *put(int a, int b, int c, int d) { uint8_t x[4] = {(uint8_t)a, (uint8_t)b, (uint8_t)c, (uint8_t)d}; return set(x); }
static int goes(int c, int deg) { Servos::setAngle(c, deg); run(1500); return Servos::angle(c); }
int main() {
  memset(ee, 0xFF, sizeof ee); Power::begin(); boot();
  ok(is(1, 7, 4, 3) && state() == 1, "empty EEPROM: shoulder 1, claws 7 and 4, camera 3 (start values)");
  ok(limp(), "nothing gets a signal at the start");
  ok(Guard::setShoulder(60, 120), "shoulder limits 60..120 saved"); Power::setArmed(true); run(500);
  ok(goes(1, 170) == 120 && goes(1, 10) == 60, "channel 1 is limited (170 stops at 120, 10 at 60)"); ok(goes(0, 170) == 170 && goes(7, 170) == 170, "channel 0 and the claw are not");
  ok(put(5, 7, 4, 3) != nullptr && is(1, 7, 4, 3) && pulse[1] > 0, "servo power on: refused, nothing changed");
  Power::setArmed(false); run(200);
  ok(put(4, 7, 4, 3) && put(16, 7, 4, 3) && put(1, 7, 7, 3) && put(255, 7, 4, 3) && is(1, 7, 4, 3), "two servos on one channel, channel 16: refused");
  pcaOk = false; ok(put(5, 7, 4, 3) && is(1, 7, 4, 3), "servo driver deaf: refused (the old channel would keep its signal)"); pcaOk = true;
  eeW = false; ok(put(5, 7, 4, 3) && is(1, 7, 4, 3) && state() == 1, "EEPROM does not save: refused, the old ones stay in use"); eeW = true;
  Servos::setAngle(1, 90);
  ok(!put(5, 7, 4, 3) && is(5, 7, 4, 3) && state() == 2, "shoulder to channel 5: saved"); ok(limp(), "every signal off after saving"); Power::setArmed(true); run(1500); ok(limp(), "ARM: nothing moves");
  ok(goes(5, 170) == 120 && goes(5, 10) == 60, "the limits went to channel 5"); ok(goes(1, 170) == 170, "channel 1 is free again");
  Servos::setMicros(5, 2500); ok(Servos::angle(5) == 120, "raw pulse on channel 5: limited too");
  boot(); ok(is(5, 7, 4, 3) && state() == 2 && limp(), "still there after a restart"); Power::setArmed(true); run(300); ok(goes(5, 170) == 120, "and limited there");
  Power::setArmed(false); run(100); ok(!put(7, 5, 3, 4) && is(7, 5, 3, 4), "all four swapped in one go");
  Power::setArmed(true); run(300); ok(goes(7, 170) == 120 && goes(5, 170) == 170, "limits on the shoulder's new channel, not on the claw's");
  Servos::relaxAll(); used.clear(); Show::begin(); Show::setDance(true); Show::setMood(Show::DISCO); run(6000); Show::stopParty(); run(500);
  ok(used == std::set<int>({5, 3, 4}), "party with dance: claws and camera move on their new channels, the shoulder (7) gets nothing");
  eeOk = false; boot(); ok(state() == 0, "EEPROM silent at the start: channels not known"); Power::setArmed(true); run(300); used.clear(); Show::setMood(Show::DISCO); run(3000); Show::stopParty(); ok(used.empty(), "the party moves no servo then");
  eeOk = true; run(2500); ok(is(7, 5, 3, 4) && state() == 2, "read later by itself"); ok(goes(7, 170) == 120, "with the limits of the shoulder");
  ee[0x7D00 + 5] ^= 3; boot(); ok(state() == 0 && is(1, 7, 4, 3), "damaged EEPROM: says 'not known'"); ok(!put(1, 7, 4, 3) && state() == 2, "saving repairs it");
  ok(Guard::shoulderMin() == 60 && Guard::shoulderMax() == 120 && Guard::limitMa() == GUARD_LIMIT_MA, "the protection's own settings are untouched");
  puts(fails ? "SOMETHING FAILED" : "ALL OK"); return fails;
}
