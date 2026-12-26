// the Music tab: list, buttons, volume, LEDs, no Pi, older Pi, face while a song plays. muz.exe <script of lines for the beat>
#include "Arduino.h"
#include "ui.h"
#include "face.h"
#include "beat.h"
#include "show.h"
#include "display.h"
#include <lvgl.h>
#include <string>
#include <vector>
extern uint16_t fb[320 * 240]; extern int touchX, touchY; extern int simPi;
static std::vector<std::pair<long, std::string>> S; static size_t at = 0; static uint32_t s0 = 0; static bool play = false;
static int state = 0, pos = 0, idx = -1, vol = 40, flags = 2; static std::string title; static bool link_ = true, old_ = false; static int rev = 4711;
static const char *T[] = {"Test song one", "Another test song with a really long name", "Jingle Bells", "Tetris", "Mountain King", "Entertainer", "La Cucaracha", "Fuer Elise", "Ode to Joy", "Bella Ciao"};
static void mu(const char *f, ...) { char b[200]; va_list v; va_start(v, f); vsnprintf(b, 200, f, v); va_end(v); Ui::onMusic(b); }
static void list() { for (int i = 0; i < 10; i++) mu("E %d 10 %d %d %s", rev, i, i < 2, T[i]); }
static void step(int ms) { for (int i = 0; i < ms / 5; i++) { g_millis += 5; Beat::update();
  if (link_ && !old_ && g_millis % 1000 < 5) { if (state == 1) pos++; mu("S %d %d 29 %d %d %d %s", state, pos, vol, flags, idx, title.c_str()); if (Ui::musicRev() != rev) list(); }
  if (play && link_) while (at < S.size() && s0 + S[at].first <= g_millis) { char z[90]; strcpy(z, S[at].second.c_str()); if (z[0] == 'F') Ui::onFace(z); at++; }
  for (int k = 0; k < 6; k++) Ui::loop(); } }
static void shot(const char *n) { FILE *f = fopen(n, "wb"); fprintf(f, "P6 320 240 255\n"); for (int i = 0; i < 320 * 240; i++) { uint16_t c = fb[i]; unsigned char r[3] = {(unsigned char)((c >> 11 & 31) * 255 / 31), (unsigned char)((c >> 5 & 63) * 255 / 63), (unsigned char)((c & 31) * 255 / 31)}; fwrite(r, 1, 3, f); } fclose(f); }
static void tap(int x, int y, int hold = 80) { touchX = x; touchY = y; step(hold); touchX = -1; step(160); }
static void check(bool ok, const char *t) { printf("%s %s\n", ok ? "ok  " : "FAIL", t); }
static void start(int i) { idx = i; state = 1; pos = 0; title = T[i]; play = true; at = 0; s0 = g_millis; mu("S 1 0 29 %d %d %d %s", vol, flags, idx, title.c_str()); }
static void halt() { state = 0; idx = -1; title = ""; play = false; mu("S 0 0 0 %d %d -1", vol, flags); }
int main(int argc, char **argv) {
  FILE *f = fopen(argv[1], "r"); char l[200]; while (fgets(l, 200, f)) { long t; int k = 0; sscanf(l, "%ld %n", &t, &k); l[strcspn(l, "\n")] = 0; S.push_back({t, l + k}); }
  setvbuf(stdout, nullptr, _IONBF, 0); Display::begin(); Ui::begin(nullptr); step(5200);
  shot("m0.ppm"); tap(22, 32 + 17 + 4 * 34); step(400); tap(44 + 69 * 3 + 34, 46); step(400); step(4500); link_ = false; step(4500); simPi = 0; step(300); shot("m0.ppm");       // Arcade > Music, no Pi yet
  simPi = 1; step(1000); shot("m1.ppm"); link_ = true; step(1500); check(Ui::musicRev() == rev, "list complete"); step(300); shot("m2.ppm");
  printf("- tap on song 2\n"); tap(100, 60 + 106 + 25 + 11); start(1); step(2500); shot("m3.ppm"); check(!Face::on(), "no face in the first seconds after a tap");
  printf("- LEDs\n"); tap(44 + 228, 60 + 90); flags |= 1; step(1200); shot("m4.ppm"); printf("- LEDs again\n"); tap(44 + 228, 60 + 90); flags &= ~1; step(1000);
  printf("- prev play next stop\n"); tap(44 + 30, 60 + 60); tap(44 + 105, 60 + 60); tap(44 + 180, 60 + 60); tap(44 + 244, 60 + 60);
  printf("- volume: drag\n"); touchX = 44 + 2 + 32 + 40; touchY = 60 + 78 + 12; step(60); for (int i = 0; i < 20; i++) { touchX += 2; step(20); } touchX = -1; step(300); vol = 81; step(1500);
  printf("- page down, down, song\n"); tap(44 + 254, 60 + 160); tap(44 + 254, 60 + 160); step(200); shot("m5.ppm"); tap(100, 60 + 106 + 11); tap(44 + 254, 60 + 160); shot("m6.ppm"); tap(44 + 254, 60 + 160); tap(44 + 254, 60 + 122); step(200);
  check(!Face::on(), "still the menu while he taps"); step(7000); check(Face::on(), "face 6 s after the last touch"); step(1500); shot("m7.ppm");
  for (int i = 0; i < 3; i++) { touchX = 100; touchY = 100; step(60); touchX = -1; step(60); } step(400); check(!Face::on(), "three taps: menu"); at = 0; s0 = g_millis; step(12000); check(!Face::on(), "closed by hand: stays closed while the music goes on");
  flags = 0; halt(); step(1500); shot("m8.ppm"); flags = 2; rev = 99; step(2500); check(Ui::musicRev() == 99, "a new list"); link_ = false; step(6000); shot("m9.ppm");
  link_ = true; step(31000); start(0); step(300); check(Face::on(), "face on"); step(3000); state = 2; play = false; step(3000); check(!Beat::live(), "music over: 1.2 s later nothing dances"); step(500); shot("m10.ppm");
  lv_mem_monitor_t mm; lv_mem_monitor(&mm); printf("LVGL memory %u of %u\n", (unsigned)(mm.total_size - mm.free_size), (unsigned)mm.total_size); return 0;
}
