// The whole screen program (ui.cpp, LVGL): do Arm up / Arm down / Claw move the servo on the channel that was saved? uichan <folder>
#include "Arduino.h"
#include "ui.h"
#include "ui_config.h"
#include "face.h"
#include "beat.h"
#include "stage.h"
#include "display.h"
#include "servos.h"
#include <lvgl.h>
#include <string>
extern uint16_t fb[320 * 240]; extern int touchX, touchY, simPi, simCh[4], simChSt; namespace Power { void setArmed(bool); }
static std::string dir; static int fails = 0;
static void step(int ms) { for (uint32_t e = g_millis + ms; g_millis < e; g_millis += 2) { Beat::update(); Stage::update(); Ui::loop(); } }
static void tap(int x, int y) { touchX = x; touchY = y; step(80); touchX = -1; step(200); }
static void shot(const char *n) { FILE *f = fopen((dir + "/u_" + n + ".ppm").c_str(), "wb"); fprintf(f, "P6 320 240 255\n"); for (uint16_t c : fb) { unsigned char r[3] = {(unsigned char)((c >> 11 & 31) * 255 / 31), (unsigned char)((c >> 5 & 63) * 255 / 63), (unsigned char)((c & 31) * 255 / 31)}; fwrite(r, 1, 3, f); } fclose(f); }
static void ok(bool c, const char *t) { printf("%s %s\n", c ? "ok  " : "FAIL", t); fails += !c; }
static void clear() { for (int i = 0; i < 16; i++) Servos::setAngle(i, -1); }
static std::string on() { std::string s; for (int i = 0; i < 16; i++) if (Servos::angle(i) >= 0) s += std::to_string(i) + "=" + std::to_string(Servos::angle(i)) + " "; return s; }
static const int X[3] = {44 + 46, 44 + 137, 44 + 228}, Y0 = 32 + 28 + 129;             // Claw open, Claw close, Arm up / Arm down, Relax
int main(int, char **v) {
  dir = v[1]; Display::begin(); Ui::begin(nullptr); step(3000); simPi = 1; step(1500); Power::setArmed(true); step(2500);
  tap(22, 32 + 17 + 5 * 34); step(300); tap(44 + 69 * 3 + 34, 46); step(400); shot("arm");         // Tools > Arm
  clear(); tap(X[2], Y0); printf("Arm up:    %s\n", on().c_str()); ok(on() == "1=" + std::to_string(SHOULDER_UP_DEG) + " ", "Arm up moves channel 1");
  simCh[0] = 9; simCh[1] = 0; simCh[2] = 2; simCh[3] = 5; clear(); tap(X[2], Y0); ok(on() == "9=" + std::to_string(SHOULDER_UP_DEG) + " ", "shoulder saved on 9: Arm up moves channel 9 only");
  clear(); tap(X[0], Y0); ok(on() == "0=" + std::to_string(CLAW_L_OPEN_DEG) + " 2=" + std::to_string(CLAW_R_OPEN_DEG) + " ", "Claw open moves 0 and 2 only"); step(300); shot("arm_moved");
  simChSt = 0; clear(); tap(X[2], Y0); tap(X[0], Y0); ok(on() == "", "channels not known: nothing moves"); shot("arm_unknown");
  puts(fails ? "SOMETHING FAILED" : "ALL OK"); return fails;
}
