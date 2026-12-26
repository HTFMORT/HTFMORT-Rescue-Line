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
  F = fopen(argv[1], "r"); srand(atoi(argv[2])); Display::begin(); Ui::begin(nullptr); step(500); simPi = 1; unsigned worst = 0;
  for (int i = 0; i < 6000; i++) {
    int r = rand() % 100;
    if (r < 25) tap(22, 32 + 17 + (rand() % 6) * 34, 40); else if (r < 40) tap(44 + rand() % 276, 46, 40);
    else if (r < 85) { touchX = rand() % 320; touchY = rand() % 240; step(30); if (rand() % 3 == 0) { touchX = rand() % 320; touchY = rand() % 240; step(40); } touchX = -1; step(rand() % 200); }
    else if (r < 97) { if (feed("", 1 + rand() % 12)) rewind(F); } else { simPi = rand() % 5 != 0; simVb = 9000 + rand() % 3600; Bus::err1 += rand() % 2; Bus::recov1 += rand() % 2; char q[60]; snprintf(q, 60, "%d %d 1450 4096 -1 %d", rand() % 101, rand() % 900, rand() % 3 - 1); Ui::onPi(q); step(rand() % 3000); }
    if (i % 5 == 0) { lv_mem_monitor_t mm; lv_mem_monitor(&mm); worst = max(worst, (unsigned)(mm.total_size - mm.free_size)); }
  }
  lv_mem_monitor_t mm; lv_mem_monitor(&mm); printf("END ok: worst used %u of %u, now %u, frag %u%%\n", worst, (unsigned)mm.total_size, (unsigned)(mm.total_size - mm.free_size), (unsigned)mm.frag_pct); return 0; }
