#include "Arduino.h"
#include "ui.h"
#include "display.h"
#include <lvgl.h>
#include <string>
extern uint16_t fb[320 * 240];
extern int touchX, touchY;
namespace Power { void setArmed(bool); }
static void step(int ms) { for (int i = 0; i < ms / 5; i++) { g_millis += 5; Ui::loop(); } }
static void mem(const char *tag) { lv_mem_monitor_t m; lv_mem_monitor(&m); printf("MEM %s: used %u free %u biggest %u frag %u%%\n", tag, (unsigned)(m.total_size - m.free_size), (unsigned)m.free_size, (unsigned)m.free_biggest_size, (unsigned)m.frag_pct); fflush(stdout); }
static void shot(const char *name) { mem(name);
  FILE *f = fopen(name, "wb");
  fprintf(f, "P6 320 240 255\n");
  for (int i = 0; i < 320 * 240; i++) {
    uint16_t c = fb[i];
    unsigned char rgb[3] = {(unsigned char)(((c >> 11) & 31) * 255 / 31), (unsigned char)(((c >> 5) & 63) * 255 / 63), (unsigned char)((c & 31) * 255 / 31)};
    fwrite(rgb, 1, 3, f);
  }
  fclose(f);
}
static void tap(int x, int y, int hold = 80) { touchX = x; touchY = y; step(hold); touchX = -1; step(120); }
int main(int argc, char **argv) {
  Display::begin();
  Ui::begin(nullptr);
  step(600);
  shot("p_home.ppm");
  Power::setArmed(true); step(400); shot("p_home_armed.ppm");
  tap(23, 26 + 4 + 15 + 35 * 1); step(400);
  touchX = 46 + 8 + 75 + 30; touchY = 26 + 8 + 75 - 35; step(200); shot("p_drive.ppm"); touchX = -1; step(200);
  tap(23, 26 + 4 + 15 + 35 * 2); step(400); shot("p_arm.ppm");
  tap(23, 26 + 4 + 15 + 35 * 3); step(400);
  // camera frame from a file split in parts
  if (argc > 1) {
    FILE *f = fopen(argv[1], "r"); static char line[2000];
    while (fgets(line, sizeof line, f)) { line[strcspn(line, "\n")] = 0; if (!strncmp(line, "IMG ", 4)) Ui::onImagePart(line + 4); else if (!strncmp(line, "VIS ", 4)) Ui::onVision(line + 4); step(10); }
    fclose(f);
  }
  step(600); shot("p_cam.ppm");
  tap(23, 26 + 4 + 15 + 35 * 4); step(300);
  tap(46 + 6 + 90 + 40, 26 + 6 + 22); step(400); shot("p_party.ppm");
  tap(23, 26 + 4 + 15 + 35 * 5); step(400); shot("p_sys.ppm");
  tap(23, 26 + 4 + 15); step(300);
  tap(46 + 196 + 40, 26 + 146 + 29); step(500); shot("p_slot.ppm");
  tap(10 + 46, 202 + 17); step(900); shot("p_slot_spin.ppm");
  step(2600); shot("p_slot_result.ppm");
  step(1500); shot("p_slot_after.ppm");
  return 0;
}
