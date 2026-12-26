#include "Arduino.h"
#include "ui.h"
#include "display.h"
#include <lvgl.h>
#include <string>
extern uint16_t fb[320 * 240];
extern int touchX, touchY;
extern int simPi, simVb, simMa, simL, simR;
namespace Bus { extern uint32_t err1, recov1; }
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

static FILE *F; static int feed(const char *until, int n) {   // lines from the Pi, n lines that start with "until"
  static char l[2400]; while (n && fgets(l, sizeof l, F)) { l[strcspn(l, "\n")] = 0; bool hit = !strncmp(l, until, strlen(until));
    if (!strncmp(l, "IMG ", 4)) Ui::onImagePart(l + 4); else if (!strncmp(l, "VIS ", 4)) Ui::onVision(l + 4); else if (!strncmp(l, "PI ", 3)) Ui::onPi(l + 3);
    else if (!strncmp(l, "LN ", 3)) Ui::onLine(l + 3); else if (!strncmp(l, "NET ", 4)) { char q[] = "wifi 192.168.1.50 MyWiFi eth 192.168.137.50 -"; Ui::onNet(q); }
    step(l[0] == 'I' ? 10 : 60); if (l[0] == 'V') { simL = 40 + rand() % 40; simR = 40 + rand() % 40; simMa = 900 + rand() % 3000; simVb = 12100 - simMa / 5; }
    if (hit) n--; } return n; }
static void rail(int i) { tap(22, 32 + 17 + i * 34); step(400); }
static void tab(int i, int n) { tap(44 + (276 / n) * i + 276 / n / 2, 46); step(300); }
int main(int, char **argv) {
  F = fopen(argv[1], "r"); Display::begin(); Ui::begin(nullptr);
  step(700); shot("n00.ppm"); step(600); simPi = 1; step(1500); shot("n01.ppm");
  Power::setArmed(true); feed("PI ", 2); simL = simR = 0; step(900); shot("n02.ppm");
  rail(1); feed("VIS 0 RUN-", 1); step(260); shot("n03.ppm"); feed("VIS 0 RUN-", 9); shot("n04.ppm");
  for (int i = 0; i < 60; i++) { simMa = 800 + (i * 137) % 2600; simVb = 12150 - i * 6 - simMa / 6; if (i == 30) { Bus::err1 += 4; Bus::recov1++; } char q[40]; snprintf(q, 40, "%d %d 1450 4096 2900 0", 30 + (i * 7) % 40, 520 + i); Ui::onPi(q); step(1000); }
  simVb = 11020; step(500); tap(40 + 0, 14); step(500); shot("n05.ppm"); tab(1, 4); shot("n06.ppm"); tab(2, 4); shot("n07.ppm");
  feed("VIS 0 i", 2); step(1500); tab(3, 4); step(300); shot("n08.ppm");
  rail(3); feed("VIS", 6); step(200); shot("n09.ppm"); tab(1, 2); shot("n10.ppm");
  rail(4); shot("n11.ppm"); tap(100, 32 + 28 + 158); step(700); shot("n12.ppm"); step(2600); shot("n13.ppm"); step(3000);
  tab(1, 3); tap(180, 32 + 28 + 14); step(300); shot("n14.ppm"); tab(2, 3); shot("n15.ppm");
  rail(5); shot("n16.ppm"); tab(1, 3); shot("n17.ppm"); tab(2, 3); shot("n18.ppm"); tap(290, 14); step(400); shot("n19.ppm");
  return 0; }
