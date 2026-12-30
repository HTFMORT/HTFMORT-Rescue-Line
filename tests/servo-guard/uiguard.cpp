// The whole screen program (ui.cpp, LVGL, face) when the servo protection fires. uiguard <folder>: pictures g*.ppm, prints ok / FAIL
#include "Arduino.h"
#include "ui.h"
#include "face.h"
#include "beat.h"
#include "stage.h"
#include "display.h"
#include <lvgl.h>
#include <string>
extern uint16_t fb[320 * 240]; extern int touchX, touchY, simPi, simGuard, simGuardN; extern bool simBlind;
namespace Power { void setArmed(bool); bool relay(uint8_t); }
static std::string dir; static int fails = 0;
static void step(int ms) { for (uint32_t e = g_millis + ms; g_millis < e; g_millis += 2) { Beat::update(); Stage::update(); Ui::loop(); } }
static void tap(int x, int y) { touchX = x; touchY = y; step(80); touchX = -1; step(200); }
static void shot(const char *n) { FILE *f = fopen((dir + "/g_" + n + ".ppm").c_str(), "wb"); fprintf(f, "P6 320 240 255\n"); for (uint16_t c : fb) { unsigned char r[3] = {(unsigned char)((c >> 11 & 31) * 255 / 31), (unsigned char)((c >> 5 & 63) * 255 / 63), (unsigned char)((c & 31) * 255 / 31)}; fwrite(r, 1, 3, f); } fclose(f); }
static void ok(bool c, const char *t) { printf("%s %s\n", c ? "ok  " : "FAIL", t); fails += !c; }
static void trip(int st) { simGuard = st; if (st == 1) simGuardN++; step(500); }
static void line(const char *s) { char b[200]; strcpy(b, s); if (!strncmp(s, "VIS ", 4)) Ui::onVision(b + 4); else Ui::onFace(b); }
int main(int, char **v) {
  dir = v[1]; Display::begin(); Ui::begin(nullptr); step(3000); simPi = 1; step(1500); Power::setArmed(true); step(2500);
  shot("0_before"); trip(1); shot("1_robot"); step(45000); ok(!Face::on(), "the face doesn't come over it"); shot("1b_after_45s");
  tap(22, 32 + 17 + 3 * 34); ok(simGuard == 1, "changing the page does not switch the servos on"); step(300); shot("2_rescue");
  touchX = 160; touchY = 150; step(60); touchX = -1; step(200); ok(simGuard == 1, "a tap on the text does nothing");
  trip(2); shot("3_cut"); tap(180, 190); ok(simGuard == 0, "the button resets"); step(500); shot("4_after");
  tap(22, 32 + 17 + 2 * 34); step(300); tap(44 + 69 * 3 + 34, 46); step(500); shot("5_log");
  simBlind = true; step(500); shot("6_blind"); simBlind = false; step(500);
  step(34000); ok(Face::on(), "face comes as always"); trip(1); ok(!Face::on(), "trip closes the face"); shot("7_from_face"); tap(180, 190); step(300); ok(simGuard == 0, "reset");
  for (int i = 0; i < 90; i++) { line("VIS 0 RUN-follow -1 - 12 "); line("FC follow"); step(400); } ok(Face::on(), "face during a run");
  simGuard = 1; simGuardN++; for (int i = 0; i < 3; i++) { line("VIS 0 RUN-follow -1 - 12 "); step(400); } ok(Face::on(), "in a run the face stays"); shot("8_run_face");
  for (int i = 0; i < 3; i++) tap(100, 100); line("VIS 0 RUN-follow -1 - 12 "); step(600); ok(!Face::on(), "closed by hand"); shot("9_run_menu");
  lv_mem_monitor_t m; lv_mem_monitor(&m); printf("LVGL memory %u of %u\n%s\n", (unsigned)(m.total_size - m.free_size), (unsigned)m.total_size, fails ? "SOMETHING FAILED" : "ALL OK"); return fails;
}
