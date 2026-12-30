#include "Arduino.h"
#include "ui.h"
#include "face.h"
#include "show.h"
#include "display.h"
#include <lvgl.h>
#include <string>
extern uint16_t fb[320 * 240]; extern int touchX, touchY; extern int simPi, simVb, simMa, simL, simR; extern bool simTurn; extern int simBl;
namespace Bus { extern uint32_t err1, recov1; }
namespace Power { void setArmed(bool); }
namespace Show { void simSpin(int); extern uint32_t simNotes; extern uint16_t simHz; }
static void step(int ms) { for (int i = 0; i < ms / 5; i++) { g_millis += 5; for (int k = 0; k < 6; k++) Ui::loop(); } }
static int shots = 0;
static void shot(const char *t) { char n[40]; snprintf(n, 40, "u%02d.ppm", shots++); FILE *f = fopen(n, "wb"); fprintf(f, "P6 320 240 255\n");
  for (int i = 0; i < 320 * 240; i++) { uint16_t c = fb[i]; unsigned char r[3] = {(unsigned char)((c >> 11 & 31) * 255 / 31), (unsigned char)((c >> 5 & 63) * 255 / 63), (unsigned char)((c & 31) * 255 / 31)}; fwrite(r, 1, 3, f); } fclose(f); printf("%s %s face=%d\n", n, t, Face::on()); }
static void tap(int x, int y, int hold = 80) { touchX = x; touchY = y; step(hold); touchX = -1; step(120); }
static void close3(int x, int y, int h = 60) { tap(x, y, h); tap(x, y, h); tap(x, y, h); }
static void rail(int i) { tap(22, 32 + 17 + i * 34); step(400); }
static void tab(int i, int n) { tap(44 + (276 / n) * i + 276 / n / 2, 46); step(300); }
static void line(const char *s) { char b[260]; strcpy(b, s); if (!strncmp(s, "VIS ", 4)) Ui::onVision(b + 4); else if (!strncmp(s, "LN ", 3)) Ui::onLine(b + 3); else Ui::onFace(b); }
static void check(bool ok, const char *t) { printf("%s %s\n", ok ? "ok  " : "FAIL", t); }
int main(int argc, char **argv) {
  if (argc > 1) srand(atoi(argv[1]));
  Display::begin(); Ui::begin(nullptr); step(3000); simPi = 1; step(1000);
  if (argc > 1) {                                                        // random: taps, lines, parties
    unsigned worst = 0; int shows = 0; bool was = false; long gone = 0;
    int N = argc > 2 ? atoi(argv[2]) : 2500; for (int i = 0; i < N; i++) {
      int r = rand() % 100;
      if (r < 45) { touchX = rand() % 320; touchY = rand() % 240; step(20 + rand() % 60); if (rand() % 3 == 0) { touchX = rand() % 320; touchY = rand() % 240; step(40 + rand() % 400); } touchX = -1; step(rand() % 500); }
      else if (r < 55) { int x = rand() % 320, y = rand() % 240; close3(x, y, 40); }
      else if (r < 60) step(20000 + rand() % 20000);
      else if (r < 85) { static const char *W[] = {"FC start", "FC follow", "FC near -1", "FC near 1", "FC green -1", "FC green 1", "FC green 2", "FC corner 90", "FC corner -45", "FC gap", "FC search", "FC back", "FC obstacle 1", "FC around 1", "FC stuck", "FC goal", "FC finish 31", "FC lost", "FC stop", "FC error", "FC evac", "FC victim 1", "FC aim", "FC approach", "FC grab", "FC got", "FC missed", "FC carry", "FC drop", "FC exit", "FC idle", "FC up", "FC down", "FC", "FC x", "FB 50 20", "FB -1", "FB", "FB 100 3", "FS 120 200", "FS 0", "FS", "FS 999 99999", "FH", "FG 10 90 80", "FG 95 5 100", "FG -1", "FG", "FG 999 -999 9999", "FL 4 1", "FL 80", "FL 100 1", "FL", "FX happy 2300 hu Hello there!", "FX scared 1500 f WOAH! Too close!", "FX money 2300 c=HI Hello!", "FX money 900 =", "FX", "FX happy", "FX happy 1000", "FX happy 99999 abcdefghijklmnopqrstuvwxyz0123456789 #zzzzzz A text that is much longer than the forty letters that fit into the caption of the face", "FX nothing 1000 - x", "FX smug 3000 a #ff00ff", "FX calm 4000 vq= x", "FX love -5 h", "FA bench", "FA curls", "FA pushups", "FA flex", "FA pong", "FA rocket", "FA", "FA x", "FA benchbenchbenchbenchbenchbenchbenchbenchbenchbench", "FA scan", "FX asleep 3000 z \xC3\xA8 100% %s %n", "VIS 0 RUN-follow -1 - 12 x", "VIS 0 RUN-corner -1 - 12 corner: left 90", "VIS 1 idle 20 silver 12 run: finished", "VIS 0 done -1 - 12 ok"}; line(W[rand() % (sizeof W / sizeof *W)]); simL = rand() % 201 - 100; simR = rand() % 201 - 100; step(rand() % 700); }
      else if (r < 90) { simL = simR = 0; step(rand() % 2000); }
      else if (r < 93) { Show::setMood((Show::Mood)(rand() % 9)); step(rand() % 9000); } else if (r < 95) { Show::stopParty(); Show::stopSpin(); step(rand() % 3000); }
      else if (r < 97) { Power::setArmed(rand() % 2); Show::jackpot(rand() % 4, 55); for (int k = 0; k < 4; k++) { step(rand() % 3000); Show::simSpin(k); } }
      else { simPi = rand() % 4 != 0; simVb = 9000 + rand() % 3600; Ui::faceOops("Test"); step(rand() % 1000); }
      if (Face::on() && !was) shows++; was = Face::on(); gone += Face::on();
      if (i % 5 == 0) { lv_mem_monitor_t mm; lv_mem_monitor(&mm); worst = max(worst, (unsigned)(mm.total_size - mm.free_size)); }
    }
    printf("END ok: face came up %d times (%ld %% of the steps), %u pictures, LVGL memory at most %u\n", shows, gone * 100 / N, (unsigned)Face::frames(), worst); return 0;
  }
  shot("robot page"); check(!Face::on(), "no face right after the start"); step(24000); check(!Face::on(), "not yet after 28 s"); step(6000); check(Face::on(), "face after 30 s without a touch"); step(3000); shot("face");
  tap(160, 100, 60); check(Face::on(), "one tap: stays"); step(1500); shot("one tap"); for (int i = 0; i < 6; i++) { tap(200, 200, 60); step(700); } check(Face::on(), "six slow taps: stays"); step(4000); tap(290, 14, 60); tap(290, 14, 60); check(Face::on(), "two quick taps: stays"); shot("once more"); step(900); tap(290, 14, 60); check(Face::on(), "a late third one: stays"); step(2500);
  for (int k = 0; k < 6; k++) { touchX = 150; touchY = 120; step(60); touchX = -1; step(25); } touchX = -1; step(200); check(Face::on(), "one flickering finger is one tap"); step(2500);
  touchX = 100; touchY = 100; step(900); touchX = -1; step(100); tap(100, 100, 60); tap(100, 100, 60); check(Face::on(), "a long press doesn't count"); step(2500);
  for (int i = 0; i < 30; i++) { touchX = 60 + i * 7; touchY = 110; step(15); } touchX = -1; step(120); tap(100, 100, 60); tap(100, 100, 60); check(Face::on(), "stroking doesn't count"); step(2500);
  close3(290, 14, 60); check(!Face::on(), "three quick taps: menu"); step(400); shot("menu back"); check(true, "no STOP pressed by the last tap (see EVT lines)");
  rail(5); tab(2, 4); step(300); shot("settings"); tap(80, 32 + 28 + 142); step(300); shot("settings: next value"); for (int i = 0; i < 5; i++) { tap(80, 32 + 28 + 142); step(200); } shot("settings: round"); tap(228, 32 + 28 + 142); step(1500); check(Face::on(), "Show it"); step(800); shot("shown"); close3(100, 100, 50); step(300); check(!Face::on(), "back"); step(2000); line("FW"); step(400); check(!Face::on(), "FW right after a touch: menu stays"); step(9000); line("FW"); step(400); check(Face::on(), "FW after 9 s: face"); line("FX happy 2000 j Hello from the page"); step(900); shot("from the page"); close3(100, 100, 50); step(300); check(!Face::on(), "back again");
  { char g[60]; auto gy = [&] { Face::gymState(g, sizeof g); return atoi(g); };
    step(9500); line("FW"); line("FA bench"); step(1600); check(Face::on() && gy() == 1, "FW + FA bench from the menu"); shot("bench"); step(4000); shot("bench: down"); line("FX happy 2000 j Hello"); step(500); check(gy() == 0, "another wish from the page: bench over"); line("FA bench"); step(6000); check(gy() == 1, "bench goes on"); step(11000); check(gy() == 0, "bench over");
    line("FA curls"); step(1500); check(gy() == 2, "curls"); line("FA flex"); step(900); check(gy() == 3, "flex instead"); line("FA pushups"); step(900); check(gy() == 4, "push-ups"); line("FA x"); step(300); check(gy() == 4, "unknown move: goes on");
    line("FC follow"); step(300); check(gy() == 0, "a run starts: gym over"); line("FA bench"); step(600); check(gy() == 0, "FA in a run: nothing"); line("FC idle"); step(1200); check(gy() == 0, "and not after it");
    line("FA bench"); step(2500); check(gy() == 1, "bench again"); close3(100, 100, 50); step(300); check(!Face::on() && gy() == 0, "three taps close it"); step(9500); line("FW"); step(2500); check(gy() == 0, "face back, no bar"); close3(100, 100, 50); step(300); }
  rail(1); step(500); for (int i = 0; i < 6; i++) { line("VIS 0 RUN-follow -1 - 12 "); line("FC follow"); step(300); } step(1500); check(Face::on(), "run from the page: face at once or after 1.5 s"); simL = 20; simR = 70; line("VIS 0 RUN-intersection -1 - 12 green"); line("FC green -1"); step(700); shot("green left"); line("VIS 0 RUN-follow -1 - 12 "); line("FC follow"); simL = simR = 40; step(600); line("VIS 0 RUN-follow -1 - 12 ");
  close3(100, 100, 50); step(500); check(!Face::on(), "three taps in the run"); for (int i = 0; i < 20; i++) { line("VIS 0 RUN-follow -1 - 12 "); line("FC follow"); step(500); } check(!Face::on(), "menu stays 10 s in the run"); shot("line page in the run"); for (int i = 0; i < 44; i++) { line("VIS 0 RUN-follow -1 - 12 "); line("FC follow"); step(500); } check(Face::on(), "and the face comes back after 30 s");
  simL = simR = 0; line("VIS 0 idle -1 - 12 run: finished"); line("FC finish 41"); step(1800); shot("finished"); close3(100, 100, 50);
  rail(4); Power::setArmed(true); tap(100, 32 + 28 + 158); step(3400); shot("reels"); check(!Face::on(), "reels still visible"); step(2200); check(Face::on(), "face after the jackpot"); shot("jackpot face"); step(1500); shot("spin"); Show::simSpin(1); step(1500); Show::simSpin(3); step(1500); shot("dizzy"); step(4000); Show::stopParty(); step(1200); check(!Face::on(), "party over: slot machine again"); shot("slot again");
  Power::setArmed(false); tab(0, 4); Show::setMood(Show::RAVE); step(2500); check(!Face::on(), "party: not in the first 2.5 s"); step(2500); check(Face::on(), "party: face after 4 s"); step(1500); shot("party"); close3(100, 100, 50); step(6000); check(!Face::on(), "party: closed by hand, stays closed"); Show::stopParty();
  step(32000); check(Face::on(), "idle again"); Ui::requestCalibration(); return 0;
}
