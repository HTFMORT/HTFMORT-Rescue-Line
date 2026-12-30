// The whole screen program when the motor protection fires. uimotor <folder>: pictures m_*.ppm, prints ok / FAIL
#include "Arduino.h"
#include "ui.h"
#include "face.h"
#include "beat.h"
#include "stage.h"
#include "display.h"
#include <lvgl.h>
#include <string>
extern uint16_t fb[320 * 240]; extern int touchX, touchY, simPi, simMotN;
namespace Power { void setArmed(bool); bool relay(uint8_t); }
static std::string dir; static int fails = 0;
static void step(int ms) { for (uint32_t e = g_millis + ms; g_millis < e; g_millis += 2) { Beat::update(); Stage::update(); Ui::loop(); } }
static void tap(int x, int y) { touchX = x; touchY = y; step(80); touchX = -1; step(200); }
static void shot(const char *n) { FILE *f = fopen((dir + "/m_" + n + ".ppm").c_str(), "wb"); fprintf(f, "P6 320 240 255\n"); for (uint16_t c : fb) { unsigned char r[3] = {(unsigned char)((c >> 11 & 31) * 255 / 31), (unsigned char)((c >> 5 & 63) * 255 / 63), (unsigned char)((c & 31) * 255 / 31)}; fwrite(r, 1, 3, f); } fclose(f); }
static void ok(bool c, const char *t) { printf("%s %s\n", c ? "ok  " : "FAIL", t); fails += !c; }
static void line(const char *s) { char b[200]; strcpy(b, s); if (!strncmp(s, "VIS ", 4)) Ui::onVision(b + 4); else Ui::onFace(b); }
int main(int, char **v) {
  dir = v[1]; Display::begin(); Ui::begin(nullptr); step(3000); simPi = 1; step(1500); Power::setArmed(true); step(2500);
  simMotN++; step(700); shot("1_banner"); step(3000); shot("2_after");
  tap(22, 32 + 17 + 2 * 34); step(300); tap(44 + 69 * 3 + 34, 46); step(500); shot("3_log");
  step(40000); ok(Face::on(), "face comes as always"); simMotN++; step(600); ok(!Face::on(), "the face makes room"); shot("4_from_face");
  step(40000); for (int i = 0; i < 60; i++) { line("VIS 0 RUN-follow -1 - 12 "); line("FC follow"); step(400); } ok(Face::on(), "face during a run");
  simMotN++; for (int i = 0; i < 3; i++) { line("VIS 0 RUN-follow -1 - 12 "); step(400); } ok(Face::on(), "in a run the face stays and says it"); shot("5_run_face");
  puts(fails ? "SOMETHING FAILED" : "ALL OK"); return fails;
}
