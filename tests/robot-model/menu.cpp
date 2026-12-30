#include "Arduino.h"
#include "ui.h"
#include "face.h"
#include "display.h"
#include <lvgl.h>
extern uint16_t fb[320 * 240]; extern int touchX, touchY; extern int simPi;
static void step(int ms) { for (int i = 0; i < ms / 5; i++) { g_millis += 5; for (int k = 0; k < 6; k++) Ui::loop(); } }
int main() { Display::begin(); Ui::begin(nullptr); step(3000); simPi = 1; step(1500);
  FILE *f = fopen("menu.ppm", "wb"); fprintf(f, "P6 320 240 255\n");
  for (int i = 0; i < 320 * 240; i++) { uint16_t c = fb[i]; unsigned char r[3] = {(unsigned char)((c >> 11 & 31) * 255 / 31), (unsigned char)((c >> 5 & 63) * 255 / 63), (unsigned char)((c & 31) * 255 / 31)}; fwrite(r, 1, 3, f); } fclose(f); }
