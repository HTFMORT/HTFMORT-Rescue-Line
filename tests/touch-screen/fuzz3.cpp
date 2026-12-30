// random taps, lines and broken lines on the whole screen program. fuzz3 ../beat/lines.txt <seed> ../beat/beats_only.txt <how many, 600 = 1 minute>. Good = "END ok" and the counts are not 0
#include "Arduino.h"
#include "ui.h"
#include "display.h"
#include "beat.h"
#include "face.h"
#include <lvgl.h>
#include <string>
extern uint16_t fb[320 * 240];
extern int touchX, touchY;
extern int simPi, simVb, simMa, simL, simR;
namespace Bus { extern uint32_t err1, recov1; }
namespace Power { void setArmed(bool); }
static void step(int ms) { for (int i = 0; i < ms / 5; i++) { g_millis += 5; Beat::update(); Ui::loop(); } }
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
static void pi(const char *t) { char b[400]; strncpy(b, t, 399); b[399] = 0;            // same filter as handle() in comms.cpp
  if (b[0] == 'F' && b[1] && strchr("CBSHGXLWAMKV", b[1]) && (b[2] == ' ' || !b[2])) Ui::onFace(b); else if (!strncmp(b, "MU ", 3)) Ui::onMusic(b + 3); else if (!strncmp(b, "CL ", 3)) Ui::onCal(b + 3); else if (!strcmp(b, "CL")) { b[0] = 0; Ui::onCal(b); } }
namespace Display { extern int simZ; } namespace Poses { bool set(const int16_t *); }
static void fresh() {      // the lines of the Calibrate page, the shows and the jackpot song: good ones, odd ones, broken ones
  char l[400]; int n = 1 + rand() % 12;
  for (; n--; step(rand() % 90)) switch (rand() % 9) {
    case 0: snprintf(l, 300, "CL S %d %d %d %d %d", rand() % 2, rand() % 2, rand() % 2, rand() % 2, rand() % 2); pi(l); break;
    case 1: snprintf(l, 300, "CL K %d %d %d %s", rand() % 7 - 1, rand() % 5 - 1, rand() % 2, rand() % 2 ? "29 Dec 23:41" : rand() % 2 ? "" : "a text that is much longer than the small field"); pi(l); break;
    case 2: { int k = snprintf(l, 300, "CL R %d %d ", rand() % 8 - 1, rand() % 6 - 1), z = rand() % 240; for (int i = 0; i < z; i++) l[k + i] = rand() % 6 ? 'a' + rand() % 26 : ' '; l[k + z] = 0; pi(l); break; }
    case 3: { int m = rand() % 36, k = snprintf(l, 300, "MU V %d %d", rand() % 3, m); for (int i = 0; i < m && k < 280; i++) k += snprintf(l + k, 12, " %d", rand() % 8 ? rand() % 26 : rand() % 90000 - 100); pi(l); break; }
    case 4: snprintf(l, 300, "MU %c %d %s", rand() % 2 ? 'J' : 'L', rand() % 14 - 1, rand() % 3 ? "Some song" : rand() % 2 ? "" : "a really long title of a jackpot song 1234567890 1234567890 1234567890"); pi(l); break;
    case 5: { int16_t v[7]; for (auto &x : v) x = rand() % 12 ? rand() % 182 - 1 : rand() % 900 - 200; Poses::set(v); break; }
    case 6: Ui::setSlot(rand() % 101, rand() % 6, 30 + rand() % 61); break;
    case 7: Display::simZ = rand() % 5 ? 900 : 200 + rand() % 1800; if (Display::touchMin() > 700) Ui::setTouchMin(300); break;
    default: { const char *bad[] = {"CL", "CL ", "CL S", "CL K", "CL K 9 9 9 9", "CL K x", "CL R", "CL R 1", "CL R 99 99", "CL R -1 -1 x", "CL X", "CL S 1", "MU V", "MU V 1", "MU V 1 99", "MU V 0 5 1 2", "MU V x y z", "MU J", "MU J x", "MU J 99999", "MU J -7 x", "MU L", "MU L x", "MU L 99999", "MU L -7 x", "MU X 1 1 1", "MU X 1 1 2", "MU X 1 0 0", "MU X 0 1 9", "MU X", "MU X x y", "MU X -1 99999 -3"}; pi(bad[rand() % (sizeof bad / sizeof *bad)]); } }
}
static FILE *G; static int beats, mus, junk;
static void song() {
  char l[400]; int n = rand() % 60;
  if (rand() % 3) for (; n--; step(55)) { if (!fgets(l, 200, G)) { rewind(G); continue; } l[strcspn(l, "\n")] = 0; if (!strncmp(l, "FM", 2) && rand() % 4 == 0) snprintf(l, 200, "FM %d %06x %06x %d %d %d %d", rand() % 10, rand() & 0xffffff, rand() & 0xffffff, 60 + rand() % 130, rand() % 101, rand() % 2, rand()); pi(l); beats++; }
  int rev = rand() % 3, m = rand() % 14; for (int i = 0; i < m; i++) { snprintf(l, 300, "MU E %d %d %d %d Song name number %d%s", rev, m, i, rand() % 2, i, rand() % 3 ? "" : " with a really long title 123456"); pi(l); mus++; }
  snprintf(l, 300, "MU S %d %d %d %d %d %d%s", rand() % 3, rand() % 300, rand() % 300, rand() % 101, rand() % 4, rand() % 15 - 1, rand() % 3 ? " Some song" : ""); pi(l);
  const char *bad[] = {"FM", "FM ", "FM x", "FM 99 zz zz -5 999 9 -1", "FM -3 ffffff 000000 0 0 0 0", "FK", "FK 1", "FK -9 -99999 0 99999 0", "FK 999999999 1 1 1 1", "FV", "FV zz", "FV 12", "FV ffffffffffffffff", "MU ", "MU S", "MU E", "MU E 1 999 999 1 x", "MU E 1 5 -4 1 x", "MU S 9 -1 -1 999 99 99 x", "MU S 1 99999999 0 50 3 0", "MU X", "FM 3 ff0000 00ff00 1 100 0 5", "FM 3 ff0000 00ff00 9999 100 0 5"};
  if (rand() % 2) { pi(bad[rand() % (sizeof bad / sizeof *bad)]); junk++; if (rand() % 4 == 0) { for (int i = 0; i < 390; i++) l[i] = 33 + rand() % 90; l[390] = 0; memcpy(l, rand() % 2 ? "MU E 1 3 1 1 " : "MU S 1 1 9 9 3 1 ", 13); pi(l); } step(200); }
}
static void rail(int i) { tap(22, 32 + 17 + i * 34); step(400); }
static void tab(int i, int n) { tap(44 + (276 / n) * i + 276 / n / 2, 46); step(300); }

int main(int, char **argv) {
  F = fopen(argv[1], "r"); srand(atoi(argv[2])); Display::begin(); Ui::begin(nullptr); step(500); simPi = 1; unsigned worst = 0;
  G = fopen(argv[3], "r"); int N = atoi(argv[4]); if (!F || !G || N < 1) { puts("FAIL: files or count missing"); return 1; }
  for (int i = 0; i < N; i++) {
    if (rand() % 12 == 0) song(); if (rand() % 6 == 0) fresh();
    int r = rand() % 100;
    if (r < 25) tap(22, 32 + 17 + (rand() % 6) * 34, 40); else if (r < 40) tap(44 + rand() % 276, 46, 40);
    else if (r < 85) { touchX = rand() % 320; touchY = rand() % 240; step(30); if (rand() % 3 == 0) { touchX = rand() % 320; touchY = rand() % 240; step(40); } touchX = -1; step(rand() % 200); }
    else if (r < 97) { if (feed("", 1 + rand() % 12)) rewind(F); } else { simPi = rand() % 5 != 0; simVb = 9000 + rand() % 3600; Bus::err1 += rand() % 2; Bus::recov1 += rand() % 2; char q[60]; snprintf(q, 60, "%d %d 1450 4096 -1 %d", rand() % 101, rand() % 900, rand() % 3 - 1); Ui::onPi(q); step(rand() % 3000); }
    if (i % 5 == 0) { lv_mem_monitor_t mm; lv_mem_monitor(&mm); worst = max(worst, (unsigned)(mm.total_size - mm.free_size)); }
  }
  fflush(stdout); printf("beat lines %d, list lines %d, broken lines %d, face pictures seen %d\n", beats, mus, junk, 0);
  lv_mem_monitor_t mm; lv_mem_monitor(&mm); printf("END ok: worst used %u of %u, now %u, frag %u%%\n", worst, (unsigned)mm.total_size, (unsigned)(mm.total_size - mm.free_size), (unsigned)mm.frag_pct); return 0; }
