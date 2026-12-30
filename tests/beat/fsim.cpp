// face only: plays a scene list and writes raw frames
#include "Arduino.h"
#include "face.h"
#include "beat.h"
#include "show.h"
#include "power.h"
#include "display.h"
#include <lvgl.h>
#include <string>
#include <chrono>
extern uint16_t fb[320 * 240];
extern int simVb, simL, simR, simPiston; extern float simPitch, simRoll, simGz, simAcc; extern bool simTurn;
namespace Display { extern long simBytes, simPush; }
namespace Show { extern uint32_t simNotes; extern uint16_t simHz; void simSpin(int); }
static uint8_t buf[320 * 40 * 2] __attribute__((aligned(4)));
static FILE *out; static long nF = 0; static double cpu = 0, worst = 0;
static void check();
static bool chk = getenv("CHECK") != nullptr;
static void frame() {   // 1/30 s
  static double acc = 0; acc += 1000 / 30.0; int ms = (int)acc; acc -= ms;
  for (int i = 0; i < ms; i++) { g_millis++; Beat::update(); auto a = std::chrono::steady_clock::now(); Face::loop(buf, sizeof buf); for (int k = 0; k < 400; k++) Face::loop(buf, sizeof buf); double d = std::chrono::duration<double>(std::chrono::steady_clock::now() - a).count(); cpu += d; worst = max(worst, d); if (chk) check(); }
  if (out) fwrite(fb, 2, 320 * 240, out); nF++;  { static bool by = getenv("BYTES") != nullptr; static long bw = 0; static double cw = 0; if (by) { printf("BY %ld %ld %.0f\n", nF, Display::simBytes - bw, (cpu - cw) * 1e6); bw = Display::simBytes; cw = cpu; } }
  static bool stt = getenv("STATE") != nullptr; if (stt && nF % 2 == 0) { char a[80], b[80]; Face::state(a, sizeof a); Face::gymState(b, sizeof b); printf("ST %ld [%s] [%s]\n", nF - 1, a, b); }
}
static void run(float s) { for (int i = 0; i < s * 30; i++) frame(); }
static void pi(const char *t) { char b[80]; strcpy(b, t); Face::onPi(b); }
static void ball(int x, int cm) { char b[30]; snprintf(b, 30, "%d %d", x, cm); Face::onBall(b); }
static void keep(const char *t, float s) { for (float k = 0; k < s; k += .5f) { pi(t); run(min(.5f, s - k)); } }
static void mark(const char *n) { printf("SCENE %ld %s\n", nF, n); }
namespace Face { void testAct(int); void testJoy(float); void testFail(int); int testNow(); bool testRepaint(uint8_t *); }
static long nChk = 0, nBad = 0; static uint16_t keep_[320 * 240];
static void check() {
  static uint32_t last = 0; if (Face::frames() == last) return;
  memcpy(keep_, fb, sizeof keep_); if (!Face::testRepaint(buf)) return; last = Face::frames(); nChk++;
  int bad = 0, x0 = 999, y0 = 999, x1 = -1, y1 = -1; for (int i = 0; i < 320 * 240; i++) if (fb[i] != keep_[i] && [](uint16_t a, uint16_t b) { return max(max(abs((a >> 11) - (b >> 11)) * 8, abs((a >> 5 & 63) - (b >> 5 & 63)) * 4), abs((a & 31) - (b & 31)) * 8); }(fb[i], keep_[i]) > 48) { bad++; int x = i % 320, y = i / 320; x0 = min(x0, x); x1 = max(x1, x); y0 = min(y0, y); y1 = max(y1, y); }
  if (bad) { if (getenv("DUMPS") && nF == atoi(getenv("DUMPS"))) { FILE *f = fopen("stale.raw", "wb"); fwrite(keep_, 2, 320 * 240, f); fwrite(fb, 2, 320 * 240, f); fclose(f); } if (nBad++ < 12) printf("STALE frame %ld: %d px in %d..%d x %d..%d\n", nF, bad, x0, x1, y0, y1); memcpy(fb, keep_, sizeof keep_); }
}
static void fxl(const char *t) { char b[120]; strcpy(b, t); Face::onShow(b); }
static void gz(int x, int y, int k) { char b[40]; snprintf(b, 40, "%d %d %d", x, y, k); Face::onGaze(b); }
int main(int argc, char **argv) {
  out = argc > 1 ? fopen(argv[1], "wb") : nullptr; std::string only = argc > 2 ? argv[2] : "";
  auto want = [&](const char *n) { if (only.size() && only != n) return false; mark(n); return true; };
  lv_init(); simVb = 11930; simL = simR = 0; Face::show();
  if (only == "script") { FILE *f = fopen(argv[3], "r"); char l[300]; long at = 0; double t0 = 0; uint32_t m0 = g_millis; bool more = fgets(l, sizeof l, f) != nullptr;
    while (more) { int skip = 0; sscanf(l, "%ld %n", &at, &skip); while ((long)(g_millis - m0) < at) frame(); l[strcspn(l, "\n")] = 0; char *s = l + skip;
      if (s[0] == 'F' && strchr("MKV", s[1])) { char z[90]; strcpy(z, s + 2); Beat::onLine(s[1], z); } else if (!strncmp(s, "SONG ", 5)) Face::onSong(s + 5); else if (!strncmp(s, "FX ", 3)) Face::onShow(s + 3); else if (!strncmp(s, "FG ", 3)) Face::onGaze(s + 3); else if (!strncmp(s, "FL ", 3)) Face::onLight(s + 3); else if (!strncmp(s, "FB ", 3)) Face::onBall(s + 3); else if (!strncmp(s, "FC ", 3)) Face::onPi(s + 3); else if (!strncmp(s, "SONG ", 5)) Face::onBeat(s + 5); else if (!strncmp(s, "ACT ", 4)) Face::testAct(atoi(s + 4)); else if (!strncmp(s, "FA ", 3)) Face::onAct(s + 3); else if (!strncmp(s, "NOFAIL", 6)) Face::testFail(0);
      else if (!strncmp(s, "DOWN ", 5)) { int x, y; sscanf(s + 5, "%d %d", &x, &y); Face::touch(true, x, y); } else if (!strncmp(s, "UP", 2)) { for (int i = 0; i < 5; i++) { Face::touch(false, 0, 0); g_millis += 15; } }
      more = fgets(l, sizeof l, f) != nullptr; }
    if (chk) printf("CHECK %ld pictures repainted, %ld with leftovers\n", nChk, nBad); printf("END %ld frames, %u drawn, %.1f KB sent per drawn frame, host cpu %.2f ms per frame\n", nF, (unsigned)Face::frames(), Display::simBytes / 1024.0 / Face::frames(), cpu / max(1L, nF)); return 0; }
  if (want("wake")) run(4);
  if (want("run")) { pi("start"); run(2.2); simL = simR = 50; keep("follow", 2); simL = 20; simR = 80; keep("follow", 1.2); simL = 80; simR = 20; keep("follow", 1.2); simL = simR = 50; keep("near -1", .8);
    keep("green -1", 1.0); simTurn = true; simL = -60; simR = 60; keep("green -1", 1.4); simTurn = false; simL = simR = 55; keep("follow", 2.5); simL = 45; simR = 45; keep("corner 90", .6); simL = 60; simR = -60; keep("corner 90", 1.2);
    simL = simR = 60; keep("follow", 1.5); keep("up", 2.2); keep("down", 2.2); keep("follow", 1); simL = simR = 35; keep("gap", 1.8); simL = 30; simR = -30; keep("search", 3); keep("back", 1.2); simL = simR = 50; keep("follow", 1.6);
    simL = simR = 0; keep("obstacle -1", 1); simL = 20; simR = 60; keep("obstacle -1", 2); keep("around -1", 1.6); simL = simR = 50; keep("follow", 1.6); keep("green 2", 3); keep("follow", 1.5); simL = simR = 90; keep("stuck", 2.4); simL = simR = 50; keep("follow", 1.8); simL = simR = 0; keep("goal", 3); keep("finish 48", 7); }
  if (want("long")) { simL = simR = 50; keep("follow", 26); }
  if (want("rescue")) { simL = simR = 30; keep("evac", 2.4); keep("victim 0", 2.4); for (int i = 0; i < 24; i++) { ball(20 + i * 2, 60 - i * 2); pi("approach"); run(.1); } simL = simR = 0; keep("grab", 2); keep("got", 2.2); simL = simR = 40; keep("carry", 2); simL = simR = 0; keep("drop", 2.6); keep("exit", 2); }
  if (only == "pr") { mark("pr"); simL = simR = 50; keep("follow", 2); simL = simR = 0; keep("finish 48", 7); pi("idle"); run(2); simL = simR = 50; pi("start"); run(1); keep("follow", 2); simL = simR = 0; keep("finish 41", 8.5); }
  if (want("lost")) { keep("lost", 5); }
  pi("idle"); simL = simR = 0;
  if (want("touch")) { run(1); Face::touch(true, 98, 96); run(.1); Face::touch(false, 0, 0); Face::touch(false, 0, 0); Face::touch(false, 0, 0); run(2); Face::touch(true, 160, 190); run(.1); for (int i = 0; i < 3; i++) Face::touch(false, 0, 0); run(1.8);
    for (int i = 0; i < 60; i++) { Face::touch(true, 160 + 60 * sin(i * .3), 60); run(.034); } for (int i = 0; i < 3; i++) Face::touch(false, 0, 0); run(1.5); for (int k = 0; k < 7; k++) { Face::touch(true, 250, 200); run(.1); for (int i = 0; i < 3; i++) Face::touch(false, 0, 0); run(.8); } run(3); }
  if (want("jackpot")) { Power::setArmed(true); Show::jackpot(2, 55); Face::jackpot(true); for (int i = 0; i < 100; i++) { if (i % 7 == 0) { Show::simNotes++; Show::simHz = 500 + (i * 37) % 900; } simGz = i > 40 && i < 70 ? 180 : 0; if (i == 70) Show::simSpin(1); simL = i > 40 ? 55 : 0; simR = -simL; frame(); if (i > 50) { frame(); } } Show::simSpin(2); simL = simR = 0; simGz = 0; for (int i = 0; i < 130; i++) { if (i % 8 == 0) { Show::simNotes++; Show::simHz = 500 + (i * 37) % 900; } frame(); } }
  if (want("party")) { Show::setMood(Show::DISCO); for (int i = 0; i < 1500; i++) { if (i % 9 == 0) { Show::simNotes++; Show::simHz = 400 + (i * 53) % 1100; } frame(); } }
  Show::stopParty(); Power::setArmed(false);
  if (want("song")) { for (int i = 0; i < 8; i++) { char b[20]; strcpy(b, "124 100"); Face::onBeat(b); run(1); } char b[4] = "0"; Face::onBeat(b); }
  if (want("bump")) { simL = simR = 50; run(1); simAcc = 2.4; frame(); simAcc = 1; run(2); simL = simR = 0; simRoll = 60; run(2); simRoll = 0; run(1); }
  static const char *AN[] = {"", "look", "wink", "yawn", "sneeze", "fly", "bubble", "shades", "peek", "slots", "whistle", "hiccup", "think", "love", "stretch", "ball", "pong", "scan", "stache", "sheep", "liftoff", "read", "laser", "hum", "snow", "bench", "curls", "pushup", "flex", "sixseven"};
  if (only == "act_benchfail") { mark("act_benchfail"); run(.5); Face::testFail(1); Face::testAct(25); run(17.5); }
  if (only == "act_bench") Face::testFail(0);
  for (int a = 1; a < 30; a++) { std::string n = std::string("act_") + AN[a]; if (only == n || (only == "acts" && a >= 16)) { mark(n.c_str()); run(.5); Face::testAct(a); run(a == 16 ? 14.5 : a == 24 ? 12.5 : a == 19 ? 13 : a == 25 ? 17 : a == 26 ? 20 : a == 27 ? 10 : a == 29 ? 12.5 : 9); } }
  if (only == "acts_seen") { if (argc > 3) { g_millis += atoi(argv[3]) * 7919; Face::hide(); Face::show(); } int was = 0; double t0 = 0; for (int i = 0; i < 30 * 190; i++) { frame(); int a = Face::testNow(); if (a != was) { if (a) printf("%.0f:%s ", i / 30.0, AN[a]); was = a; } } printf("\n"); }
  if (want("see")) { run(1); for (int i = 0; i < 60; i++) { gz(50 + 45 * sin(i * .12), 45 + 25 * sin(i * .21), 40); run(.1); } gz(-1, 0, 0); run(3); }
  if (want("show")) { static const char *L[] = {"happy 2300 hu Hello there!", "scared 1500 f WOAH! Too close!", "curious 2400 il What is this?", "smug 2600 d #3fe6d4 A phone! My good side.", "love 2400 hu I like you", "sad 2500 - Hey! Who turned off the light?", "laugh 2200 jn There you are!", "content 2200 pu #54e08a So green...", "money 2300 c=HI Hello!", "angry 1800 tk No!", "calm 5000 v Staring contest. Go.", "surprised 1800 sb A cat?!", "smug 3500 a I'm just a normal robot", "sleepy 2600 z Good night", "whee 2000 j Yes! Yes! Yes!"}; for (const char *l : L) { fxl(l); run(atoi(strchr(l, ' ')) / 1000.0 + .8); } }
  if (only == "looks") { static const char *N[] = {"calm","happy","laugh","content","love","stars","focus","brave","angry","sad","worried","surprised","scared","dizzy","sleepy","asleep","bored","smug","curious","effort","whee","money","dead","ouch","green","glad","down"};
    for (const char *n : N) { char b[60]; snprintf(b, 60, "%s 3000 -", n); fxl(b); run(1.7f); char z[80]; Face::state(z, sizeof z); printf("LOOK %ld %s %s\n", nF - 1, n, z); run(.6f); } }
  if (want("mood")) { Face::testJoy(.9); run(14); Face::testJoy(-.95); run(14); Face::testJoy(0); }
  if (want("tired")) { run(178); }
  if (want("idle")) run(150);
  if (want("sleep")) { run(200); run(8); Face::touch(true, 98, 96); run(.1); for (int i = 0; i < 3; i++) Face::touch(false, 0, 0); run(3); }
  if (want("oops")) { Face::oops("Motor driver lost"); run(4); simVb = 10900; run(6); }
  if (chk) printf("CHECK %ld pictures repainted, %ld with leftovers\n", nChk, nBad);
  printf("END %ld frames, %u drawn, %.1f KB sent per drawn frame, %.1f pushes, host cpu %.2f ms per frame\n", nF, (unsigned)Face::frames(), Display::simBytes / 1024.0 / Face::frames(), (double)Display::simPush / Face::frames(), cpu * 1000 / Face::frames());
}
