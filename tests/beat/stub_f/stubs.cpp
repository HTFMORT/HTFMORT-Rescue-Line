#include "Arduino.h"
#include "comms.h"
#include "display.h"
#include "imu.h"
#include "leds.h"
#include "motors.h"
#include "power.h"
#include "guard.h"
#include "servos.h"
#include "show.h"
#include <vector>
uint32_t g_millis = 1000;
uint16_t fb[320 * 240];
// scripted touch
int touchX = -1, touchY = -1;
#include "bus.h"
TwoWire Wire2;
int simPi = 0, simVb = 11930, simMa = 420, simL = 0, simR = 0; float simPitch = 1, simRoll = 0;
namespace Bus { uint32_t err1 = 0, err2 = 0, recov1 = 0, recov2 = 0; }
#ifndef REAL_COMMS
namespace Comms { bool piAlive() { return simPi; } int chipTemp10() { return 412 + (int)(g_millis / 3000 % 9); } uint32_t crcErrors() { return 0; } void event(const char *j) { printf("EVT %s\n", j); if (getenv("EVTMS")) printf("EVTMS %u %s\n", (unsigned)g_millis, j); } }
#endif
namespace Display {
static Settings S;
bool begin() { S.backlight = 220; S.winChance = 100; S.spins = 2; S.spinPower = 55; S.maxSpeed = 60; S.music = 1; S.calOk = 1; return true; }
Settings &settings() { return S; }
void saveSettings() {}
void setBacklight(uint8_t v) { extern int simBl; simBl = v; }
int simBl = 220; long simBytes = 0, simPush = 0;
void setFlip(bool) {}
extern long simBytes, simPush;
void pushRect(int16_t x0, int16_t y0, int16_t x1, int16_t y1, uint8_t *px, uint32_t nb) {
  simBytes += nb; simPush++;
  for (int y = y0; y <= y1; y++) for (int x = x0; x <= x1; x++) { fb[y * 320 + x] = (px[0] << 8) | px[1]; px += 2; }
}
void fill(uint16_t) {}
void fillRect(int16_t, int16_t, int16_t, int16_t, uint16_t) {}
int simZ = 900;                       // pressure while touched
static uint8_t ee[0x8000]; static bool eeInit = false;
static uint8_t *eeMem() { if (!eeInit) { memset(ee, 0xFF, sizeof ee); eeInit = true; } return ee; }
bool eeRead(uint16_t a, uint8_t *b, size_t n) { memcpy(b, eeMem() + a, n); return true; }
bool eeWrite(uint16_t a, const uint8_t *b, size_t n) { memcpy(eeMem() + a, b, n); return true; }
int touchMin() { return S.pad[2] ? S.pad[2] * 10 : 300; }
int pressure() { return touchX < 0 ? 40 : simZ; }
void touchProbe(bool &p, int &z, int16_t &a, int16_t &b, bool &s) { p = s = false; z = a = b = 0; }
bool touchRaw(int16_t &, int16_t &) { return false; }
bool touched(int16_t &x, int16_t &y) { if (touchX < 0 || simZ < touchMin()) return false; x = touchX; y = touchY; return true; }
bool setCalibration(const int16_t *, const int16_t *, const int16_t *, const int16_t *) { return true; }
}
bool simTurn = false; int simPiston = 0; float simGz = 0, simAcc = 1;
namespace Turn { void cancel() {} bool active() { return simTurn; } }
namespace Imu { float yaw() { return 127.4f; } float pitch() { return simPitch; } float roll() { return simRoll; } float gz() { return simGz; } float accelG(uint8_t a) { return a == 2 ? simAcc : 0; } bool present() { return true; } void zero() {} }
namespace Leds {
static Mode m = RAINBOW; static uint8_t b = 150;
const char *modeName() { static const char *n[] = {"off","solid","breathe","rainbow","chase","police","scanner","confetti","strobe","fire","ocean","heart","disco","sparkle"}; return n[m]; }
uint16_t estimatedMa() { return 860; } bool beat() { return false; } uint32_t shown() { return 0; }
void setBrightness(uint8_t v) { b = v; }
uint8_t brightness() { return b; }
void beep(uint16_t, uint16_t) {}
void setColor(uint8_t, uint8_t, uint8_t) {}
static uint8_t man = 0, bits = 3;
void sledAuto(uint8_t i) { man &= ~(1 << i); } void sledSet(uint8_t i, bool o) { man |= 1 << i; bits = o ? bits | 1 << i : bits & ~(1 << i); } bool sledManual(uint8_t i) { return man >> i & 1; } uint8_t sledBits() { return bits; }
void setMode(Mode x) { m = x; }
Mode mode() { return m; }
}
namespace Motors { bool online() { return true; } int outputPct(uint8_t c) { return c == 1 ? simL : c == 2 ? simR : c == 4 ? simPiston : 0; } int32_t encoder(uint8_t) { return 0; } void drive(int, int) {} void piston(int) {} void stop() {} int trackMin() { return 40; } }
namespace Power {
static Rail mr, sr; static bool armed = false;
const Rail &motor() { mr.present = true; mr.mv = armed ? 11920 : 0; mr.ma = simMa; return mr; }
const Rail &servo() { sr.present = true; sr.mv = armed ? 6010 : 0; sr.ma = 180; return sr; }
int32_t vbatMv() { return simVb; }
bool relay(uint8_t) { return armed; }
void setArmed(bool on) { armed = on; }
bool onBuck() { return true; }
bool motorPowered() { return armed; }
bool servoPowered() { return armed; }
}
namespace Servos { static int a[16] = {-1, 103, -1, 35, 130, -1, -1, 83}; bool present() { return true; } bool setAngle(uint8_t c, float d) { a[c] = d; return true; } int angle(uint8_t c) { return a[c]; } bool relaxAll() { return true; } }
// which servo is on which channel (servomap.h): shoulder, claw L, claw R, camera; simChSt 0 = the EEPROM could not be read
int simCh[4] = {1, 7, 4, 3}, simChSt = 2;
namespace ServoMap { uint8_t ch(uint8_t i) { return simCh[i & 3]; } int state() { return simChSt; } }
#ifndef REAL_COMMS
namespace Show {
static bool party = false; static Mood md = DISCO; static bool spin = false; static uint8_t done = 0, tot = 0;
static const char *N[] = {"Chill","Disco","Rave","Fire","Ocean","Love","Rainbow","Police","Mix"};
void setMood(Mood m) { party = true; md = m; } void stopParty() { party = false; } bool partyOn() { return party; }
Mood mood() { return md; } const char *moodName(Mood m) { return N[m]; } static bool mus = true, dan = false; void setMusic(bool on) { mus = on; } bool music() { return mus; }
void setDance(bool on) { dan = on; } bool dance() { return dan; }
extern uint32_t simWins; void jackpot(uint8_t s, uint8_t) { simWins++; party = true; md = MIX; spin = Power::motorPowered() && s; tot = s; done = 0; }
bool spinning() { return spin; } uint8_t spinsDone() { return done; } uint8_t spinsTotal() { return tot; } void stopSpin() { spin = false; }
static int sg = -1; static const char *SN[] = {"Jingle Bells","Tetris","Entertainer","La Cucaracha"};
uint8_t songCount() { return 4; } const char *songName(int i) { return i < 0 ? "auto" : SN[i % 4]; } int song() { return sg; } void setSong(int i) { sg = i; } void nextSong() { sg = sg >= 3 ? -1 : sg + 1; } const char *nowPlaying() { return party ? "Tetris" : ""; } bool simWinSpk = false; int simTetris = 0; void setWinOnSpeaker(bool on) { simWinSpk = on; } void winTetris() { simTetris++; } void songCame() {}
uint32_t simNotes = 0, simWins = 0; uint16_t simHz = 0; uint32_t noteCount() { return simNotes; } uint16_t noteHz() { return simHz; } uint32_t wins() { return simWins; } void simSpin(int d) { done = d; if (d >= tot) spin = false; }
void click() {} void tick() {} void reelStop() {} void lose() {}
}
#endif
// servo protection: simGuard 0 = watching, 1 = servos relaxed, 2 = servo power cut
int simGuard = 0, simGuardMa = 3420, simGuardN = 0, simMotN = 0; bool simBlind = false;      // simMotN: how often the motor protection has fired
namespace Guard { bool tripped() { return simGuard > 0; } bool powerCut() { return simGuard == 2; } bool blind() { return simBlind; } void reset() { simGuard = 0; } uint32_t trips() { return simGuardN; }
int tripMa() { return simGuardMa; } int tripLimit() { return simGuard == 2 ? 500 : 2500; } int tripAngle(uint8_t c) { return Servos::angle(c); }
uint32_t motorTrips() { return simMotN; } int motorTripMa() { return 7350; } int motorTripLimit() { return 6000; } }
