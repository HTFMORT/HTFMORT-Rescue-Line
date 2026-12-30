// The real guard.cpp, servos.cpp and power.cpp on a small model of the servo rail: INA226, PCA9685 and EEPROM are simulated,
// loop times like on the robot. Prints ok / FAIL for every case.
#include "Arduino.h"
#include <functional>
#include <map>
#include <string>
#include "bus.h"
#include "comms.h"
#include "config.h"
#include "display.h"
#include "guard.h"
#include "leds.h"
#include "motors.h"
#include "turn.h"
#include "power.h"
#include "servomap.h"
#include "servos.h"
#include "show.h"
uint32_t g_millis = 1000;
TwoWire Wire, Wire2;
SerialStub Serial;
static uint8_t ee[0x8000];
static bool eeOk = true, inaOk = true, pcaOk = true, relayPin = false;
static int pulse[16];                                       // ticks, 0 = no pulse
static std::function<int(uint32_t)> amps = [](uint32_t) { return 0; };
static int beepsN = 0, fails = 0; static std::string evt;
namespace Display { bool eeRead(uint16_t a, uint8_t *b, size_t n) { if (!eeOk) return false; memcpy(b, ee + a, n); return true; }
bool eeWrite(uint16_t a, const uint8_t *b, size_t n) { if (!eeOk) return false; memcpy(ee + a, b, n); return true; } }
namespace Comms { void event(const char *j) { evt = j; } }
namespace Leds { void beep(uint16_t, uint16_t) { beepsN++; } }
namespace Show { bool partyOn() { return false; } void stopParty() {} void stopSpin() {} }
namespace Motors { void stop() {} } namespace Turn { void cancel() {} }
void digitalWrite(int p, int v) { if (p == RELAY_SERVOS_PIN) relayPin = v == LOW; }
namespace Bus {
bool probe(TwoWire &, uint8_t) { return true; }
bool write8(TwoWire &, uint8_t, uint8_t reg, uint8_t v) { if (!pcaOk) return false; if (reg == 0xFD && v & 0x10) memset(pulse, 0, sizeof pulse); return true; }
bool write16be(TwoWire &, uint8_t, uint8_t, uint16_t) { return true; }
bool write(TwoWire &, uint8_t, uint8_t reg, const uint8_t *d, size_t) { if (!pcaOk) return false; int off = d[2] | d[3] << 8; pulse[(reg - 6) / 4] = off & 0x1000 ? 0 : off; return true; }
bool read16be(TwoWire &, uint8_t addr, uint8_t reg, uint16_t &v) {
  if (!inaOk && addr == ADDR_INA_SRV) return false;
  if (reg == 0xFE) v = 0x5449; else if (reg == 2) v = 4800; else v = (uint16_t)(int16_t)((relayPin && addr == ADDR_INA_SRV ? amps(g_millis) : 0) * 2);
  return true;
} }
static uint32_t t50 = 0; static int worst = 0;
static void run(int ms, int loopMs = 5) {
  for (uint32_t e = g_millis + ms; g_millis < e;) { g_millis += 1 + rand() % loopMs; if (g_millis - t50 >= 50) { t50 = g_millis; Power::update(); Guard::sample(); }
    static uint32_t t20 = 0; if (g_millis - t20 >= 20) { t20 = g_millis; Servos::update(); } Guard::update();
    char j[300]; worst = max(worst, (int)Guard::json(j, sizeof j, false)); }
}
static int until(int ms, int loopMs = 5) { uint32_t t = g_millis; while (!Guard::tripped() && g_millis - t < (uint32_t)ms) run(1, loopMs); return Guard::tripped() ? g_millis - t : -1; }
static void ok(bool c, const char *what, long v = -99999) { printf("%s %s", c ? "ok  " : "FAIL", what); if (v != -99999) printf("  (%ld)", v); puts(""); fails += !c; }
static bool limp() { for (int p : pulse) if (p) return false; return true; }
static void fresh() { Power::setArmed(false); amps = [](uint32_t) { return 150; }; run(300); Power::setArmed(true); run(1500); Servos::setAngle(0, 100); Servos::setAngle(3, 35); run(500); evt = ""; beepsN = 0; Guard::zeroPeaks(); }
int main() {
  memset(ee, 0xFF, sizeof ee);
  Power::begin(); Servos::begin(); const uint8_t here[4] = {0, 7, 4, 3}; ServoMap::begin(); ServoMap::set(here); Guard::begin();      // this test has its shoulder on channel 0
  ok(Guard::limitMa() == GUARD_LIMIT_MA && !Guard::shoulderSet(), "empty EEPROM: start values");
  ok(limp(), "nothing gets a pulse at the start");

  fresh(); uint32_t t0 = g_millis; amps = [](uint32_t) { return 3400; }; int d = until(3000);
  ok(d >= 950 && d <= 1250, "3.4 A all the time: fires after about 1 s, ms", d); run(1000);
  ok(limp() && Power::relay(2) && relayPin == true, "every servo without a pulse"); ok(beepsN == 3, "3 beeps", beepsN);
  ok(evt.find("servos relaxed: 3.40 A for 1 s, limit 2.50 A") != std::string::npos, "event says why"); puts(evt.c_str());
  fresh(); amps = [](uint32_t) { return Guard::tripped() ? 20 : 3400; }; until(3000); run(3000);
  ok(!Guard::powerCut() && Power::relay(2), "current gone after relaxing: relay stays on"); ok(Guard::tripAngle(0) == 100 && Guard::tripAngle(3) == 35, "angles at that moment kept");
  ok(!Servos::setAngle(0, 90) && !Servos::setMicros(3, 1500) && limp(), "commands refused afterwards");
  amps = [](uint32_t) { return 100; }; Guard::reset(); run(2000); ok(limp(), "reset moves nothing"); ok(Servos::setAngle(0, 90) && pulse[0] > 0, "then a command works again");
  fresh(); amps = [](uint32_t) { return Guard::tripped() ? 20 : 3400; }; until(3000); Power::setArmed(false); run(500); ok(Guard::tripped(), "disarm: the reason stays"); Power::setArmed(true); run(200); ok(!Guard::tripped() && limp(), "ARM again: ready, nothing moves");
  fresh(); amps = [](uint32_t) { return 3400; }; until(3000); run(2500); ok(Guard::powerCut() && !Power::relay(2), "still 3.4 A when relaxed: servo power off");
  fresh(); amps = [](uint32_t) { return pulse[0] ? 3400 : 20; }; pcaOk = false; until(3000); run(300); ok(Guard::tripped() && !limp(), "servo driver deaf at that moment"); pcaOk = true; run(200); ok(limp(), "relaxed as soon as it hears again");
  fresh(); amps = [](uint32_t) { return pulse[0] ? 3400 : 20; }; pcaOk = false; until(3000); run(2500); ok(!Power::relay(2), "servo driver deaf for good: servo power off"); pcaOk = true;

  fresh(); amps = [](uint32_t t) { return t / 100 % 10 < 8 ? 4500 : 300; }; d = until(20000); ok(d < 0, "4.5 A for 0.8 s, then 0.2 s pause, 20 s long: stays quiet", d);
  fresh(); amps = [](uint32_t t) { return t / 50 % 12 == 0 ? 900 : 3400; }; d = until(5000); ok(d > 0 && d < 2500, "blocked servo with short dips: fires, ms", d);
  fresh(); amps = [](uint32_t) { return 2450; }; d = until(20000); ok(d < 0, "2.45 A for 20 s: below the limit", d);
  char j[300]; Guard::json(j, sizeof j, false); printf("%s\n", j); ok(strstr(j, "\"top\":2450"), "highest 1 s value is right");
  fresh(); t0 = g_millis; amps = [t0](uint32_t t) { return t - t0 < 700 ? 6000 : 200; }; d = until(3000); Guard::json(j, sizeof j, false); ok(d < 0 && strstr(j, "\"pk\":6000"), "0.7 s peak of 6 A: only noted");
  fresh(); amps = [](uint32_t) { return -3400; }; d = until(3000); ok(d > 0, "sensor turned round (minus): fires too", d);
  fresh(); amps = [](uint32_t) { return 3400; }; d = until(4000, 90); ok(d > 0 && d < 1700, "screen very busy (loops up to 90 ms), ms", d);
  Power::setArmed(false); run(300); amps = [](uint32_t) { return 3400; }; Power::setArmed(true); run(60); d = until(3000); ok(d >= 950 && d < 1250, "high right after ARM: full second first, ms", d);
  fresh(); inaOk = false; amps = [](uint32_t) { return 3400; }; run(3000); ok(Guard::blind() && !Guard::tripped(), "sensor silent: says 'not protected'"); inaOk = true; d = until(3000); ok(d > 950 && !Guard::blind(), "sensor back: protects again, ms", d);

  fresh(); ok(!Guard::setLimit(400) && !Guard::setLimit(20000), "nonsense limits refused"); ok(Guard::setLimit(1500), "limit 1.5 A saved"); amps = [](uint32_t) { return Guard::tripped() ? 20 : 1700; }; ok(until(3000) > 0, "and used");
  fresh(); ok(!Guard::setShoulder(100, 60) && !Guard::setShoulder(-5, 90) && !Guard::setShoulder(10, 190), "nonsense angles refused");
  int before = pulse[0]; ok(Guard::setShoulder(110, 150), "shoulder 110..150 while it stands at 100"); run(1000); ok(pulse[0] == before, "setting limits moves nothing");
  Servos::setAngle(0, 170); run(1500); ok(Servos::angle(0) == 150, "170 asked: stops at", Servos::angle(0)); Servos::setAngle(0, 20); run(1500); ok(Servos::angle(0) == 110, "20 asked: stops at", Servos::angle(0));
  Servos::setMicros(0, 2500); ok(Servos::angle(0) == 150 && abs(pulse[0] - (int)lroundf((500 + 2000 * 150 / 180.f) / 4.88f)) <= 1, "raw pulse of 2500 us: limited too, ticks", pulse[0]);
  Servos::setMicros(5, 2600); ok(abs(pulse[5] - 2600 / 4.88f) <= 2, "other channels as before");
  Guard::begin(); Servos::begin(); Guard::begin(); ok(Guard::limitMa() == 1500 && Guard::shoulderMin() == 110 && Guard::shoulderMax() == 150, "still there after a restart");
  Servos::setAngle(0, 180); ok(Servos::angle(0) == 150, "and used", Servos::angle(0));
  eeOk = false; ok(!Guard::setLimit(3000) && Guard::limitMa() == 3000, "EEPROM silent: used, but says not saved"); run(2500); ok(Guard::limitMa() == 3000, "not taken back"); eeOk = true; run(2500); Guard::json(j, sizeof j, false); ok(strstr(j, "\"mem\":1") && Guard::shoulderMin() == 110, "saved later by itself");
  ee[0x7E00 + 4] ^= 0x55; Servos::begin(); Guard::begin(); ok(Guard::limitMa() == 3000 || Guard::limitMa() == GUARD_LIMIT_MA, "damaged EEPROM: no nonsense value", Guard::limitMa());
  printf("longest JSON %d of 300\n%s\n", worst, fails ? "SOMETHING FAILED" : "ALL OK"); return fails;
}
