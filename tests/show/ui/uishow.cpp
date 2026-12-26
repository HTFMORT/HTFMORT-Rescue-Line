// the WHOLE screen program (ui.cpp with its pages, LVGL, face, beat, stage) with a song show on top: finds what core.cpp can't, because there the pages are missing.
// uishow <page 0..5> <lines.txt: "ms line"> <out.raw>: every 100 ms the picture of the screen (320 x 240, RGB565)
#include "Arduino.h"
#include "ui.h"
#include "face.h"
#include "beat.h"
#include "stage.h"
#include "show.h"
#include "display.h"
#include <lvgl.h>
#include <string>
#include <fstream>
extern uint16_t fb[320 * 240]; extern int touchX, touchY, simPi;
namespace Display { extern long simBytes; }
// at the speed of the robot: drawing and sending a pixel takes time (about 1.2 us: a full picture 0.09 s), so other timers come in between
static float us = 0;
static void step(int ms) {
  uint32_t end = g_millis + ms;
  while ((int32_t)(end - g_millis) > 0) {
    long b = Display::simBytes; Beat::update(); Stage::update(); Ui::loop();
    us += 60 + (Display::simBytes - b) / 2 * 1.2f;
    while (us >= 1000) { us -= 1000; g_millis++; }
  }
}
static void tap(int x, int y) { touchX = x; touchY = y; step(80); touchX = -1; step(120); }
int main(int, char **v) {
  Display::begin(); Ui::begin(nullptr); step(3000); simPi = 1; step(1500);
  int page = atoi(v[1]); tap(22, 32 + 17 + page * 34); step(9000);
  std::ifstream in(v[2], std::ios::binary); FILE *o = fopen(v[3], "wb"); std::string l; uint32_t t0 = g_millis, next = 0; int n = 0;
  while (std::getline(in, l)) {
    size_t sp = l.find(' '); uint32_t at = atoi(l.c_str());
    while (g_millis - t0 < at) { step(1); if (g_millis - t0 >= next) { fwrite(fb, 2, 320 * 240, o); next += 100; n++; } }
    std::string c = l.substr(sp + 1); char *s = &c[0];
    if (!strncmp(s, "SONG ", 5)) Face::onSong(s + 5); else if (s[0] == 'F') Ui::onFace(s);
  }
  fclose(o); printf("page %d: face %s, %d pictures\n", page, Face::on() ? "on" : "OFF", n);
}
