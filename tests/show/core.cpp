// The robot's screen and LED strip in a box: the real firmware files (face, beat, stage, lights) without the robot.
// Built twice (build.sh): core.wasm = the preview on the web page (Music > Song show), core.dll = the tests in Python (core.py).
// The caller gives it the lines of the Raspberry Pi and the time, and gets the picture (320 x 240, RGBA) and the LEDs (n x RGB).
#include "Arduino.h"
#include <lvgl.h>
#include "face.h"
#include "beat.h"
#include "stage.h"
#include "lights.h"
#include "config.h"
#include "show.h"
#ifdef __wasm__
#define OUT(n) extern "C" __attribute__((export_name(#n)))
#else
#define OUT(n) extern "C" __declspec(dllexport)
#endif
extern uint16_t fb[320 * 240];
extern int simVb;
namespace Display { extern long simBytes; }
namespace Face { bool testRepaint(uint8_t *); }

// ---- the little that face.cpp needs from LVGL: where a letter is in the font
extern "C" bool lv_font_get_glyph_dsc(const lv_font_t *f, lv_font_glyph_dsc_t *d, uint32_t ch, uint32_t next) {
  const lv_font_fmt_txt_dsc_t *fd = (const lv_font_fmt_txt_dsc_t *)f->dsc;
  auto id = [&](uint32_t c) -> uint32_t {
    for (int i = 0; i < fd->cmap_num; i++) { const auto &m = fd->cmaps[i]; if (c >= m.range_start && c - m.range_start < m.range_length && m.type == LV_FONT_FMT_TXT_CMAP_FORMAT0_TINY) return m.glyph_id_start + c - m.range_start; }
    return 0;
  };
  uint32_t g = id(ch), n = next ? id(next) : 0;
  if (!g) return false;
  int kv = 0;
  if (n && fd->kern_dsc) {
    if (fd->kern_classes) { auto *k = (const lv_font_fmt_txt_kern_classes_t *)fd->kern_dsc; int l = k->left_class_mapping[g], r = k->right_class_mapping[n]; if (l && r) kv = k->class_pair_values[(l - 1) * k->right_class_cnt + r - 1]; }
    else { auto *k = (const lv_font_fmt_txt_kern_pair_t *)fd->kern_dsc; if (!k->glyph_ids_size) { auto *p = (const uint8_t *)k->glyph_ids; for (uint32_t i = 0; i < k->pair_cnt; i++) if (p[i * 2] == g && p[i * 2 + 1] == n) kv = k->values[i]; } }
  }
  const auto &q = fd->glyph_dsc[g];
  memset(d, 0, sizeof *d);
  d->resolved_font = f; d->gid.index = g; d->adv_w = (q.adv_w + ((kv * fd->kern_scale) >> 4) + 8) >> 4;
  d->box_w = q.box_w; d->box_h = q.box_h; d->ofs_x = q.ofs_x; d->ofs_y = q.ofs_y;
  return true;
}
extern "C" bool lv_font_get_glyph_dsc_fmt_txt(const lv_font_t *, lv_font_glyph_dsc_t *, uint32_t, uint32_t) { return false; }
extern "C" const void *lv_font_get_bitmap_fmt_txt(lv_font_glyph_dsc_t *, lv_draw_buf_t *) { return nullptr; }
extern "C" const lv_font_t lv_font_montserrat_16 = {}, lv_font_montserrat_12 = {}, lv_font_montserrat_14 = {}, lv_font_montserrat_26 = {}, lv_font_montserrat_44 = {}, lv_font_montserrat_10 = {}, lv_font_montserrat_18 = {}, lv_font_montserrat_24 = {}, lv_font_montserrat_28 = {}, lv_font_montserrat_48 = {};

static uint8_t buf[320 * 40 * 2] __attribute__((aligned(4)));
static uint32_t rgba[320 * 240];
static uint8_t led[LED_COUNT_MAX * 3];
static char text[2048];
static int ma = 0;

static uint16_t film[192 * 144];
static uint8_t jpgs[24 * 1024], work[12 * 1024] __attribute__((aligned(8)));
OUT(start) void start() { Stage::lend(film, jpgs, sizeof jpgs, work, sizeof work); Face::hide(); simVb = 11930; char s[4] = " -1"; Stage::onLine('P', s); Face::show(); }
OUT(textbuf) char *textbuf() { return text; }                    // write a line here (UTF-8, with 0 at the end), then line()
OUT(line) void line() {
  text[sizeof text - 1] = 0;
  char *s = text;
  if (!strncmp(s, "MU S ", 5)) return;
  if (!strncmp(s, "SONG ", 5)) { Face::onSong(s + 5); return; }
  if (s[0] != 'F' || !s[1]) return;
  if (strchr("MKV", s[1])) Beat::onLine(s[1], s + 2);
  else if (strchr("PYZIJ", s[1])) Stage::onLine(s[1], s + 2);
}
OUT(run) void run(int ms) {                                       // at the speed of the robot: a slice of the picture every ms
  while (ms-- > 0) {
    g_millis++;
    Beat::update();
    Stage::update();
    if (g_millis % 4 == 0) for (int i = 0; i < 40; i++) Face::loop(buf, sizeof buf);
  }
}
OUT(screen) uint32_t *screen() {
  for (int i = 0; i < 320 * 240; i++) { uint32_t c = fb[i], r = c >> 11, g = c >> 5 & 63, b = c & 31; rgba[i] = 0xFF000000u | (b * 527 + 23) >> 6 << 16 | (g * 259 + 33) >> 6 << 8 | (r * 527 + 23) >> 6; }
  return rgba;
}
OUT(leds) uint8_t *leds(int n, int bright) {                      // as output() in leds.cpp
  n = constrain(n, 1, LED_COUNT_MAX);
  memset(led, 0, sizeof led);
  ma = 0;
  if (!Beat::lights()) return led;
  Lights::draw(led, n);
  uint32_t sum = 0;
  for (int i = 0; i < n * 3; i++) sum += led[i];
  float k = sqrtf(bright / 255.0f) * Lights::gain(), m = sum * k / 255 * LED_MA_PER_CHANNEL;
  if (m > LED_CURRENT_LIMIT_MA) { k *= LED_CURRENT_LIMIT_MA / m; m = LED_CURRENT_LIMIT_MA; }
  ma = m;
  for (int i = 0; i < n * 3; i++) led[i] *= k;
  return led;
}
OUT(info) int info(int what) {
  switch (what) { case 0: return Stage::scene(); case 1: return Stage::number(); case 2: return Stage::words(); case 3: return (int)Face::frames(); case 4: return ma; case 5: return (int)Display::simBytes; case 6: return Lights::effect(); case 7: return Stage::on(); default: return g_millis; }
}
#ifndef __wasm__
OUT(check) int check() {                                          // paints everything again: how many pixels were left from an older picture
  static uint16_t was[320 * 240];
  static uint32_t last = 0;
  if (Face::frames() == last) return -1;
  memcpy(was, fb, sizeof was);
  if (!Face::testRepaint(buf)) return -1;
  last = Face::frames();
  int bad = 0;
  for (int i = 0; i < 320 * 240; i++) if (abs((fb[i] >> 11) - (was[i] >> 11)) > 5 || abs((fb[i] & 31) - (was[i] & 31)) > 5) bad++;
  return bad;
}
OUT(face_line) void face_line() { if (text[1] == 'X') Face::onShow(text + 2); else if (text[1] == 'C') Face::onPi(text + 2); }
OUT(battery) void battery(int mv) { simVb = mv; }
#endif
