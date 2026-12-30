// the new pages of the touch screen: Calibrate, Tools > Arm and Screen, Arcade > Party and Jackpot, with the lines the Pi sends. uinew <cal map.b64> <cal camera.b64>
#include "Arduino.h"
#include "ui.h"
#include "beat.h"
#include "face.h"
#include "show.h"
#include "poses.h"
#include "servos.h"
#include "display.h"
#include <lvgl.h>
#include <string>
#include <vector>
extern uint16_t fb[320 * 240]; extern int touchX, touchY; extern int simPi;
namespace Power { void setArmed(bool); }
namespace Display { extern int simZ; }
namespace Show { extern bool simWinSpk; extern int simTetris; }
static bool pi = false, spk = true, dance = false; static int rev = 4711, state = 0, pos = 0, idx = -1, jack = 0, lose = 0, straight = 1; static std::string jt, lt; static bool cal = false; static int see[4] = {1, 1, 0, 0};
static const char *T[] = {"Bella Ciao", "Phonk night drive with a really long name that never ends", "Ya Lili", "Believer", "Industry Baby", "Montagem", "Stadium", "Tetris", "Jingle Bells"}; static const int OWN = 7;
static const char *K[5] = {"0 1 1 29 Dec 23:12", "1 2 1 by hand", "2 0 0 not yet", "3 3 1 old values", "4 1 1 28 Dec 19:40"};
static std::vector<int> V = {1, 5, 7, 2, 9, 12};      // song * 2 + video
static std::vector<std::string> img[2]; static int pic = 0, fid = 1;
static void mu(const char *f, ...) { char b[400]; va_list v; va_start(v, f); vsnprintf(b, 400, f, v); va_end(v); Ui::onMusic(b); }
static void cl(const char *t) { char b[400]; strcpy(b, t); Ui::onCal(b); }
static void list() { for (int i = 0; i < 9; i++) mu("E %d 9 %d %d %s", rev, i, i < OWN, T[i]); }
static void step(int ms) { for (int i = 0; i < ms / 5; i++) { g_millis += 5; Beat::update();
  if (pi && g_millis % 1000 < 5) { if (state == 1) pos++; mu("S %d %d 185 40 %d %d %s", state, pos, 1 | (spk ? 2 : 0), idx, idx >= 0 ? T[idx] : ""); mu("J %d %s", jack, jt.c_str()); mu("L %d %s", lose, lt.c_str()); if (Ui::musicRev() != rev) list(); else { std::string s = "V " + std::to_string(rev) + " " + std::to_string(V.size()); for (int x : V) s += " " + std::to_string(x); mu("%s", s.c_str()); } }
  if (pi && dance && state == 1 && g_millis % 400 < 5) { char q[] = "FM 1 ff00c8 00e5ff 120 80 1 7"; Ui::onFace(q); }
  if (pi && cal && g_millis % 500 < 5) { char b[60]; sprintf(b, "S %d %d %d %d %d 278 1", straight, see[0], see[1], see[2], see[3]); cl(b); for (const char *k : K) { std::string s = std::string("K ") + k; cl(s.c_str()); }
    auto &I = img[pic]; int n = I.size(), tot = 0; for (auto &x : I) tot += x.size() / 4 * 3 - (x[x.size() - 1] == '=') - (x[x.size() - 2] == '='); fid++; for (int j = 0; j < n; j++) { std::string s = std::to_string(fid) + " " + std::to_string(j) + " " + std::to_string(n) + " " + std::to_string(tot) + " " + I[j]; Ui::onImagePart(&s[0]); } }
  for (int k = 0; k < 6; k++) Ui::loop(); } }
static int shots = 0; static void shot(const char *t) { char n[60]; sprintf(n, "n%02d.ppm", shots++); printf("%s %s\n", n, t); FILE *f = fopen(n, "wb"); fprintf(f, "P6 320 240 255\n"); for (int i = 0; i < 320 * 240; i++) { uint16_t c = fb[i]; unsigned char r[3] = {(unsigned char)((c >> 11 & 31) * 255 / 31), (unsigned char)((c >> 5 & 63) * 255 / 63), (unsigned char)((c & 31) * 255 / 31)}; fwrite(r, 1, 3, f); } fclose(f); }
static void tap(int x, int y, int hold = 80) { touchX = x; touchY = y; step(hold); touchX = -1; step(160); }
static void rail(int i) { tap(22, 32 + 17 + i * 34); step(500); } static void tab(int i, int n) { tap(44 + (276 / n) * i + 276 / n / 2, 46); step(300); }
static void check(bool ok, const char *t) { printf("%s %s\n", ok ? "ok  " : "FAIL", t); }
static void load(const char *f, int k) { FILE *h = fopen(f, "r"); static char l[200000]; if (!h) return; size_t n = fread(l, 1, sizeof l - 1, h); l[n] = 0; std::string s(l); while (!s.empty() && isspace(s.back())) s.pop_back(); for (size_t i = 0; i < s.size(); i += 1200) img[k].push_back(s.substr(i, 1200)); }
int main(int, char **a) {
  load(a[1], 0); load(a[2], 1); setvbuf(stdout, nullptr, _IONBF, 0); Display::begin(); Ui::begin(nullptr); step(5200);
  printf("-- no Pi\n"); rail(3); step(300); shot("calibrate without the Pi"); tap(200, 32 + 18); shot("tap without the Pi"); rail(4); tab(1, 4); shot("party without the Pi"); tab(2, 4); shot("jackpot without the Pi"); tap(44 + 252, 32 + 28 + 97); shot("arrow without the Pi");
  printf("-- older Pi program\n"); simPi = 1; rail(3); step(5000); shot("calibrate with an older Pi program");
  printf("-- Pi\n"); pi = cal = true; step(2500); shot("calibrate");
  tap(200, 32 + 18); shot("black: first tap"); step(800); tap(200, 32 + 18); step(200); shot("black: measuring"); step(1200); cl("R 0 1 Line found: 38 % as bright as the floor. 97 % of it counts as black, 0.3 % of the floor. Now: below x floor 0.59, max 152."); step(300); shot("black: saved");
  tap(200, 32 + 18 + 68); step(600); shot("red: first tap"); tap(200, 32 + 18 + 68); step(900); cl("R 2 0 no red strip found: put it in front of the robot, where the map shows floor, at least 6 cm of it in view"); step(300); shot("red: not calibrated");
  tap(200, 32 + 18 + 136); step(600); tap(200, 32 + 18 + 136); step(900); cl("R 4 2 The line measures 21.4 mm wide. A big change against before (turn +4.1, side +12 mm): was the robot centred on the line and pointing along it? The line isn't straight (it bends 9 degrees): undo brings the old values back."); step(300); shot("camera: long warning"); tap(100, 200); step(300); shot("warning tapped away");
  tap(44 + 259, 32 + 18); step(300); tap(44 + 200, 32 + 189); straight = 0; step(800); shot("bent lines allowed"); pic = 1; tap(44 + 70, 32 + 60); step(1500); shot("camera picture");
  printf("-- arm\n"); rail(5); tab(3, 4); shot("arm, start values"); int16_t p[7] = {100, 160, 170, 88, 55, 126, 40}; check(!Poses::set(p) && Poses::deg(Poses::CLAW_L_OPEN) == 170, "positions of the page are in use"); Power::setArmed(true); tap(44 + 46, 32 + 28 + 129); step(300);
  check(Servos::angle(7) == 170 && Servos::angle(4) == 55, "Claw open goes to the positions of the page"); tap(44 + 137, 32 + 28 + 129); check(Servos::angle(7) == 88 && Servos::angle(4) == 126, "Claw close too"); tap(44 + 46, 32 + 28 + 162); check(Servos::angle(1) == 160, "Arm down too"); shot("arm, positions of the page");
  int16_t q[7] = {100, 160, 170, 181, 55, 126, 40}; check(Poses::set(q) && Poses::deg(Poses::CLAW_L_CLOSED) == 88, "181 degrees refused, nothing changed"); int h = Poses::hash(); Poses::begin(); check(h == Poses::hash(), "hash stays"); printf("hash %d\n", h);
  printf("-- pressure\n"); tab(2, 4); shot("screen tab"); auto drag = [](int from, int to) { touchX = from; touchY = 32 + 28 + 33 + 14; step(80); for (int i = 1; i <= 10; i++) { touchX = from + (to - from) * i / 10; step(20); } step(60); touchX = -1; step(400); };
  int x0 = 44 + 2 + 104 + 12; Display::simZ = 900; drag(x0, x0 + 30); printf("lowest pressure %d\n", Display::touchMin()); check(Display::touchMin() > 500 && Display::touchMin() < 675, "pressure set higher"); shot("pressure higher"); drag(x0 + 30, x0 + 100); printf("lowest pressure %d\n", Display::touchMin()); check(Display::touchMin() == 670, "not higher than 3/4 of his finger"); shot("not higher"); Ui::setTouchMin(300); step(400); check(Display::touchMin() == 300, "TOUCHMIN brings it back");
  printf("-- party\n"); rail(4); tab(1, 4); step(1200); shot("party: shows"); tap(100, 32 + 28 + 28 + 12); step(100); shot("tapped"); state = 1; idx = 2; pos = 0; dance = true; step(1500); check(Face::on(), "the show is on the screen at once"); shot("show on the screen"); for (int i = 0; i < 3; i++) tap(100, 100, 60); step(500); check(!Face::on(), "three taps: menu"); shot("party while a show plays"); tap(44 + 254, 32 + 28 + 100); step(200); shot("next page"); tap(44 + 228, 32 + 28 + 158); state = 0; idx = -1; dance = false; step(1500); shot("stopped");
  V.clear(); step(1500); shot("no show yet");
  printf("-- jackpot\n"); tab(2, 4); step(300); shot("jackpot: Tetris"); check(!Show::simWinSpk, "Tetris: the buzzer plays"); tap(44 + 252, 32 + 28 + 97); tap(44 + 252, 32 + 28 + 97); step(300); shot("two songs further"); step(800); jack = 2; jt = T[1]; step(1500); shot("song chosen"); tap(44 + 24, 32 + 28 + 125); tap(44 + 24, 32 + 28 + 125); tap(44 + 24, 32 + 28 + 125); step(300); shot("lose song: three to the left"); step(800); lose = 5; lt = T[4]; step(1500); shot("lose song chosen"); check(jack == 2, "the win song stays"); check(Show::simWinSpk, "a song: the speaker plays");
  spk = false; step(1500); shot("no speaker"); check(!Show::simWinSpk, "without a speaker: Tetris"); spk = true; step(1500); Ui::setSlot(65, 4, 80); step(500); shot("changed on the page"); check(Display::settings().winChance == 65, "values of the page"); tap(44 + 22, 32 + 28 + 118); tap(44 + 22, 32 + 28 + 118); step(1000); jack = 0; jt = ""; step(1500); shot("back to Tetris"); check(!Show::simWinSpk, "Tetris again"); jack = 2; jt = T[1]; step(1500);
  int t0 = Show::simTetris; Show::jackpot(1, 50); step(400); state = 1; idx = 1; step(4000); check(Show::simTetris == t0, "the song plays: no Tetris"); state = 0; idx = -1; step(1000); Show::jackpot(1, 50); step(4000); check(Show::simTetris == t0 + 1, "the song didn't start: Tetris after 2.5 s");
  lv_mem_monitor_t mm; lv_mem_monitor(&mm); printf("LVGL memory %u of %u\n", (unsigned)(mm.total_size - mm.free_size), (unsigned)mm.total_size); return 0; }
