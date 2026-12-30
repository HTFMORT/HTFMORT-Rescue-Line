// The touch screen with the real comms.cpp, show.cpp and poses.cpp, in real time, for tests/touch-screen/both.py: the real server.py talks to it as to the robot.
// stdin / stdout = the serial line to the Pi. File descriptor 3 = the finger: "tap x y [ms]", "hold x y", "drag x0 y x1", "up", "shot file.ppm", "z pressure", "arm 0|1".
#include "Arduino.h"
#include <unistd.h>
#include <fcntl.h>
#include <time.h>
#include <string>
#include <vector>
#include "beat.h"
#include "stage.h"
#include "bus.h"
#include "display.h"
#include "face.h"
#include "guard.h"
#include "leds.h"
#include "motors.h"
#include "power.h"
#include "servomap.h"
#include "servos.h"
#include "show.h"
#include "strip.h"
#include "turn.h"
#include "ui.h"
#include "poses.h"
extern uint16_t fb[320 * 240]; extern int touchX, touchY, simCh[4], simPi; namespace Display { extern int simZ; }
uint32_t simNoteHz = 0;
struct UsbPort : Stream {} static Usb;
#define Serial Usb
#define analogRead(x) 0
#define noInterrupts()
#define interrupts()
#define AVREF 0
#define ATEMP 0
static uint16_t T0 = 1; 
#define TEMPSENSOR_CAL1_ADDR (&T0)
#define TEMPSENSOR_CAL2_ADDR (&T0)
#define VREFINT_CAL_ADDR (&T0)
#define TEMPSENSOR_CAL1_TEMP 30
#define TEMPSENSOR_CAL2_TEMP 110
static struct { uint32_t CR1; } U2, *USART2 = &U2;
#define USART_CR1_UE 1
#define USART_CR1_FIFOEN 2
static TwoWire Wire;
namespace Bus { bool probe(TwoWire &, uint8_t) { return true; } }
namespace Guard { size_t json(char *o, size_t n, bool) { return snprintf(o, n, "{\"st\":0,\"lim\":2500,\"sh\":[0,180,0],\"top\":0,\"pk\":0,\"ts\":[]}"); } size_t limitsJson(char *o, size_t n) { return snprintf(o, n, "[[0,180,0],[0,180,0],[0,180,0],[0,180,0]]"); } size_t motorJson(char *o, size_t n) { return snprintf(o, n, "{\"st\":0,\"lim\":0,\"top\":0,\"pk\":0}"); }
void zeroPeaks() {} void zeroMotorPeaks() {} bool setLimit(long) { return true; } bool setMotorLimit(long) { return true; } bool setServo(uint8_t, long, long) { return true; } bool clearServo(uint8_t) { return true; } int servoMin(uint8_t) { return 0; } int servoMax(uint8_t) { return 180; } bool servoSet(uint8_t) { return false; } }
namespace Strip { void state(char *o, size_t n) { snprintf(o, n, "[1,417,833,1250]"); } }
namespace Turn { bool start(float, int, int) { return true; } }
namespace Power { void setRelay(uint8_t, bool on) { setArmed(on); } }
namespace Motors { void raw(uint8_t, int) {} bool setTrackMin(int) { return true; } bool setType(uint8_t) { return true; } bool setDeadzone(uint16_t) { return true; } }
namespace Servos { bool blocked() { return false; } void relax(uint8_t c) { setAngle(c, -1); } bool setMicros(uint8_t, uint16_t) { return true; } }
namespace ServoMap { const char *set(const uint8_t *c) { for (int i = 0; i < 4; i++) simCh[i] = c[i]; return nullptr; } }
namespace Leds { uint16_t count() { return 24; } uint32_t color() { return 0xff5000; } bool setCount(uint16_t) { return true; } float speed() { return 1; } void setSpeed(float) {} bool setModeByName(const char *) { return true; } }
#include "comms_host.h"
static std::string rx; static size_t rp = 0;
size_t Uart::write(const char *s, size_t n) { size_t k = 0; while (k < n) { ssize_t w = ::write(1, s + k, n - k); if (w <= 0) break; k += w; } return n; }
int Uart::available() { return rx.size() - rp; } int Uart::read() { return (uint8_t)rx[rp++]; }
static uint32_t now() { timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000 + t.tv_nsec / 1000000; }
static void shot(const char *n) { FILE *f = fopen(n, "wb"); fprintf(f, "P6 320 240 255\n"); for (int i = 0; i < 320 * 240; i++) { uint16_t c = fb[i]; unsigned char r[3] = {(unsigned char)((c >> 11 & 31) * 255 / 31), (unsigned char)((c >> 5 & 63) * 255 / 63), (unsigned char)((c & 31) * 255 / 31)}; fwrite(r, 1, 3, f); } fclose(f); }
int main() {
  fcntl(0, F_SETFL, O_NONBLOCK); fcntl(3, F_SETFL, O_NONBLOCK); uint32_t t0 = now() - 1000; g_millis = 1000;
  Display::begin(); Ui::begin(nullptr); Show::begin(); Poses::begin(); std::string fin; uint32_t up = 0, tel = 0; int dx = 0, dn = 0; char b[4096]; uint32_t hz = 0, notes = 0;
  for (;;) {
    ssize_t n; while ((n = ::read(0, b, sizeof b)) > 0) rx.append(b, n); if (n == 0) return 0;
    while ((n = ::read(3, b, sizeof b)) > 0) fin.append(b, n);
    size_t e; while (!up && (e = fin.find('\n')) != std::string::npos) { std::string l = fin.substr(0, e); fin.erase(0, e + 1); int x = 0, y = 0, z = 80; char f[300];
      if (sscanf(l.c_str(), "tap %d %d %d", &x, &y, &z) >= 2) { touchX = x; touchY = y; up = g_millis + z; } else if (sscanf(l.c_str(), "drag %d %d %d", &x, &y, &z) == 3) { touchX = x; touchY = y; dx = z; dn = 60; up = g_millis + 700; }
      else if (sscanf(l.c_str(), "shot %299s", f) == 1) { shot(f); fprintf(stderr, "shot\n"); } else if (sscanf(l.c_str(), "z %d", &z) == 1) Display::simZ = z; else if (sscanf(l.c_str(), "arm %d", &z) == 1) Power::setArmed(z);
      else if (l == "noface") Display::settings().pad[1] = 255; else if (l == "face") Display::settings().pad[1] = 0; else if (l == "state") { fprintf(stderr, "state {\"notes\":%u,\"hz\":%d,\"tune\":\"%s\",\"party\":%d,\"face\":%d,\"film\":%d,\"sv\":[%d,%d,%d,%d],\"touch\":%d}\n", Show::noteCount(), Show::noteHz(), Show::nowPlaying(), Show::partyOn(), Face::on(), Stage::draws(), Servos::angle(simCh[0]), Servos::angle(simCh[1]), Servos::angle(simCh[2]), Servos::angle(simCh[3]), Display::touchMin()); } }
    if (dn && --dn < 40) touchX += (dx - touchX) / max(1, dn); if (up && g_millis >= up) { touchX = -1; up = 0; dn = 0; }
    g_millis = now() - t0; Comms::poll(); Poses::update(); Show::update(); Beat::update(); Stage::update(); Comms::service(); simPi = Comms::piAlive(); Ui::loop(); usleep(1500);
  }
}
