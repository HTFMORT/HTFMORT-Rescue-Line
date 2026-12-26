// ============================================================================
//  HTFMORT touch screen (LVGL 9)   320 x 240      same style as the web page
//  Top: battery, Pi CPU, STM32 temperature, ARM, STOP (always there).
//  Left: Robot, Line, Monitor, Rescue, Arcade, Tools. Made to watch and understand the robot:
//  driving and tuning are on the web page.
//  The robot's face (face.cpp) covers all this during a run, after 30 s without a touch, while it dances,
//  while a song plays and after a jackpot. Three quick taps get back here.
// ============================================================================
#include "ui.h"
#include <lvgl.h>
#include "beat.h"
#include "bus.h"
#include "comms.h"
#include "config.h"
#include "display.h"
#include "face.h"
#include "imu.h"
#include "leds.h"
#include "motors.h"
#include "power.h"
#include "servos.h"
#include "show.h"
#include "stage.h"
#include "turn.h"
#include "ui_art.h"
#include "ui_config.h"
extern "C" {
#include "src/libs/tjpgd/tjpgd.h"
}

namespace Ui {

// ----------------------------------------------------------------- colours ---
static const uint32_t BG = 0x12060A, P1 = 0x260D14, P2 = 0x3A1520, P3 = 0x55202E, EDGE = 0x8A2C3E, DARK = 0x0A0305,
                      TX = 0xF6ECE8, MU = 0xC9A2A4, DIM = 0x8F6A6E, RED = 0xFF2B4E, CY = 0x3FE6D4, AM = 0xFFB81F,
                      OK = 0x54E08A, TEAL = 0x0F5A54, INK = 0x231300;
static inline lv_color_t col(uint32_t c) { return lv_color_hex(c); }

// --------------------------------------------------------------- geometry ---
static const int HUD_H = 32, RAIL_W = 44, PAGE_W = TFT_W - RAIL_W, PAGE_H = TFT_H - HUD_H;
enum Page { P_ROBOT, P_LINE, P_MON, P_RESCUE, P_ARCADE, P_SHOP, P_COUNT };
static const lv_image_dsc_t *PAGE_ICON[P_COUNT] = {&ico_robot, &ico_line, &ico_monitor, &ico_rescue, &ico_arcade, &ico_shop};
static const char *PAGE_NAME[P_COUNT] = {"Robot", "Line", "Monitor", "Rescue", "Arcade", "Tools"};

// ------------------------------------------------------------------- state ---
static lv_display_t *disp;
static lv_indev_t *indev;
static uint8_t dbuf1[TFT_W * 40 * 2] __attribute__((aligned(4)));
static uint8_t dbuf2[TFT_W * 40 * 2] __attribute__((aligned(4)));
static void (*idleFn)() = nullptr;
static bool calRequest = false, calibrating = false;
static const uint32_t CAL_TIMEOUT_MS = 30000;   // a calibration point waits this long for a tap
static bool settingsDirty = false;
static uint32_t settingsChangedAt = 0, lastLv = 0;
static Page page = P_ROBOT;
static lv_obj_t *pages[P_COUNT], *railBtn[P_COUNT];

// The Pi's addresses, from its NET lines (every 5 s)
struct NetAddr { char kind[6], ip[16], name[33]; };
static NetAddr netAddr[3];
static int netN = 0;
static uint32_t netAt = 0;
static bool netFresh() { return netAt && millis() - netAt < 20000; }

// The Pi itself (PI lines) and its line run (LN lines)
static int piCpu = -1, piT10 = 0, piMem = 0, piMemTot = 0, piFan = -1, piLow = -1;
static uint32_t piAt = 0, lnAt = 0;
static int ln[10];                              // on, time x10, mm, tilt x10, green, corners, turns, gaps, lost, obstacles
static bool piFresh() { return piAt && millis() - piAt < 4000; }

static const uint8_t SV_CH[4] = {SV_SHOULDER_CH, SV_CLAW_L_CH, SV_CLAW_R_CH, SV_CAM_TILT_CH};
static const char *SV_NAME[4] = {"Shoulder", "Claw L", "Claw R", "Cam tilt"};

// Event log: what happened and when (minutes:seconds since the start), newest first
struct Ev { uint32_t s, c; char t[54]; };
static const int EVS = 24;
static Ev evs[EVS];
static int evN = 0;
static bool evNew = false;
static void logEv(uint32_t c, const char *f, ...) {
  memmove(evs + 1, evs, sizeof(Ev) * (EVS - 1));
  if (evN < EVS) evN++;
  evs[0].s = millis() / 1000;
  evs[0].c = c;
  va_list v;
  va_start(v, f);
  vsnprintf(evs[0].t, sizeof evs[0].t, f, v);
  va_end(v);
  evNew = true;
}

// ------------------------------------------------------------------ widgets ---
static lv_obj_t *box(lv_obj_t *parent, int x, int y, int w, int h, uint32_t bg) {
  lv_obj_t *o = lv_obj_create(parent);
  lv_obj_remove_style_all(o);
  lv_obj_set_pos(o, x, y);
  lv_obj_set_size(o, w, h);
  lv_obj_set_style_bg_color(o, col(bg), 0);
  lv_obj_set_style_bg_opa(o, LV_OPA_COVER, 0);
  lv_obj_remove_flag(o, LV_OBJ_FLAG_SCROLLABLE);
  return o;
}

// Cut corners (top left, bottom right), like the plates of the web page. LVGL has only round corners, so the
// corner pixels are painted over in the colour behind: user data = colour behind << 8 | corner size.
static void cutCb(lv_event_t *e) {
  lv_obj_t *o = (lv_obj_t *)lv_event_get_target(e);
  lv_layer_t *layer = lv_event_get_layer(e);
  uint32_t u = (uint32_t)(uintptr_t)lv_event_get_user_data(e);
  int c = u & 0xFF, edge = lv_obj_get_style_border_width(o, 0);
  lv_area_t a, r;
  lv_obj_get_coords(o, &a);
  lv_draw_rect_dsc_t d;
  lv_draw_rect_dsc_init(&d);
  lv_color_t behind = col(u >> 8), border = lv_obj_get_style_border_color(o, 0);
  for (int i = 0; i < c; i++) {
    int w = c - i;                                // pixels to hide in this row
    d.bg_color = behind;
    r = {a.x1, a.y1 + i, a.x1 + w - 1, a.y1 + i};
    lv_draw_rect(layer, &d, &r);
    r = {a.x2 - w + 1, a.y2 - i, a.x2, a.y2 - i};
    lv_draw_rect(layer, &d, &r);
    if (!edge) continue;
    d.bg_color = border;
    r = {a.x1 + w, a.y1 + i, a.x1 + w, a.y1 + i};
    lv_draw_rect(layer, &d, &r);
    r = {a.x2 - w, a.y2 - i, a.x2 - w, a.y2 - i};
    lv_draw_rect(layer, &d, &r);
  }
}
static void cut(lv_obj_t *o, int size, uint32_t behind) {
  lv_obj_add_event_cb(o, cutCb, LV_EVENT_DRAW_MAIN_END, (void *)(uintptr_t)((behind << 8) | size));
}

static lv_obj_t *plate(lv_obj_t *parent, int x, int y, int w, int h, uint32_t bg = P1, uint32_t edge = EDGE, int c = 8) {
  lv_obj_t *o = box(parent, x, y, w, h, bg);
  lv_obj_set_style_border_color(o, col(edge), 0);
  lv_obj_set_style_border_width(o, 1, 0);
  cut(o, c, BG);
  return o;
}

static lv_obj_t *text(lv_obj_t *parent, const char *t, const lv_font_t *f, uint32_t c, int x = 0, int y = 0) {
  lv_obj_t *l = lv_label_create(parent);
  lv_label_set_text(l, t);
  lv_obj_set_style_text_font(l, f, 0);
  lv_obj_set_style_text_color(l, col(c), 0);
  lv_obj_set_pos(l, x, y);
  return l;
}
static lv_obj_t *textR(lv_obj_t *parent, const lv_font_t *f, uint32_t c, int x, int y, int w) {   // right aligned
  lv_obj_t *l = text(parent, "", f, c, x, y);
  lv_obj_set_width(l, w);
  lv_obj_set_style_text_align(l, LV_TEXT_ALIGN_RIGHT, 0);
  return l;
}

static void setBtn(lv_obj_t *b, uint32_t bg, uint32_t fg) {
  lv_obj_set_style_bg_color(b, col(bg), 0);
  lv_obj_set_style_bg_color(b, lv_color_lighten(col(bg), 70), LV_STATE_PRESSED);
  lv_obj_set_style_text_color(lv_obj_get_child(b, 0), col(fg), 0);
}
static lv_obj_t *button(lv_obj_t *parent, const char *t, int x, int y, int w, int h, uint32_t bg, uint32_t fg,
                        const lv_font_t *f, lv_event_cb_t cb, void *ud = nullptr, uint32_t behind = BG,
                        lv_event_code_t ev = LV_EVENT_CLICKED) {
  lv_obj_t *b = box(parent, x, y, w, h, bg);
  lv_obj_add_flag(b, LV_OBJ_FLAG_CLICKABLE);
  cut(b, h >= 34 ? 8 : 6, behind);
  lv_obj_t *l = text(b, t, f, fg);
  lv_obj_set_style_text_align(l, LV_TEXT_ALIGN_CENTER, 0);
  lv_obj_center(l);
  setBtn(b, bg, fg);
  if (cb) lv_obj_add_event_cb(b, cb, ev, ud);
  return b;
}

// health bar: black, slanted feel from the segments
static void segCb(lv_event_t *e) {
  lv_obj_t *o = (lv_obj_t *)lv_event_get_target(e);
  lv_area_t a, r;
  lv_obj_get_coords(o, &a);
  lv_draw_rect_dsc_t d;
  lv_draw_rect_dsc_init(&d);
  d.bg_color = col(DARK);
  int step = (int)(uintptr_t)lv_event_get_user_data(e);
  for (int x = a.x1 + step; x < a.x2 - 2; x += step) {
    r = {x, a.y1, x + 1, a.y2};
    lv_draw_rect(lv_event_get_layer(e), &d, &r);
  }
}
static lv_obj_t *hp(lv_obj_t *parent, int x, int y, int w, int h, uint32_t c) {
  lv_obj_t *b = lv_bar_create(parent);
  lv_obj_remove_style_all(b);
  lv_obj_set_pos(b, x, y);
  lv_obj_set_size(b, w, h);
  lv_obj_set_style_bg_color(b, col(DARK), LV_PART_MAIN);
  lv_obj_set_style_bg_opa(b, LV_OPA_COVER, LV_PART_MAIN);
  lv_obj_set_style_bg_color(b, col(c), LV_PART_INDICATOR);
  lv_obj_set_style_bg_opa(b, LV_OPA_COVER, LV_PART_INDICATOR);
  lv_obj_set_style_anim_duration(b, 350, 0);
  lv_obj_add_event_cb(b, segCb, LV_EVENT_DRAW_MAIN_END, (void *)(uintptr_t)8);
  return b;
}
static void setHp(lv_obj_t *b, int pct, uint32_t c) {
  pct = constrain(pct, 0, 100);
  if (lv_bar_get_value(b) != pct) lv_bar_set_value(b, pct, LV_ANIM_ON);
  lv_obj_set_style_bg_color(b, col(c), LV_PART_INDICATOR);
}
// only touch a label when its text really changes: less to redraw
static void put(lv_obj_t *l, const char *t) { if (strcmp(lv_label_get_text(l), t)) lv_label_set_text(l, t); }
static void putf(lv_obj_t *l, const char *f, ...) {
  char b[220];
  va_list v;
  va_start(v, f);
  vsnprintf(b, sizeof b, f, v);
  va_end(v);
  put(l, b);
}
static void hide(lv_obj_t *o, bool h) { if (h) lv_obj_add_flag(o, LV_OBJ_FLAG_HIDDEN); else lv_obj_remove_flag(o, LV_OBJ_FLAG_HIDDEN); }

static lv_obj_t *slider(lv_obj_t *parent, int x, int y, int w, int lo, int hi, int v, uint32_t c, lv_event_cb_t cb, void *ud) {
  lv_obj_t *s = lv_slider_create(parent);
  lv_obj_remove_style_all(s);
  lv_obj_set_pos(s, x, y);
  lv_obj_set_size(s, w, 8);
  lv_obj_set_style_bg_color(s, col(DARK), LV_PART_MAIN);
  lv_obj_set_style_bg_opa(s, LV_OPA_COVER, LV_PART_MAIN);
  lv_obj_set_style_bg_color(s, col(c), LV_PART_INDICATOR);
  lv_obj_set_style_bg_opa(s, LV_OPA_COVER, LV_PART_INDICATOR);
  lv_obj_set_style_bg_color(s, col(TX), LV_PART_KNOB);
  lv_obj_set_style_bg_opa(s, LV_OPA_COVER, LV_PART_KNOB);
  lv_obj_set_style_pad_ver(s, 6, LV_PART_KNOB);
  lv_obj_set_style_pad_hor(s, 2, LV_PART_KNOB);
  lv_obj_set_ext_click_area(s, 10);
  lv_slider_set_range(s, lo, hi);
  lv_slider_set_value(s, v, LV_ANIM_OFF);
  if (cb) lv_obj_add_event_cb(s, cb, LV_EVENT_VALUE_CHANGED, ud);
  return s;
}

static void fmtV(char *out, size_t n, int32_t mv) {   // "11.92V" without printf floats
  if (mv < 0) mv = 0;
  snprintf(out, n, "%ld.%02ldV", (long)(mv / 1000), (long)((mv % 1000) / 10));
}
static void fmtA(char *out, size_t n, int32_t ma) {
  if (ma < 0) ma = -ma;
  snprintf(out, n, "%ld.%02ldA", (long)(ma / 1000), (long)((ma % 1000) / 10));
}

static int batteryPct(int32_t mv) {               // 3S LiPo, resting-ish voltage
  static const int16_t V[] = {10500, 11100, 11350, 11500, 11650, 11800, 11950, 12100, 12250, 12400, 12600};
  if (mv <= V[0]) return 0;
  for (int i = 1; i < 11; i++)
    if (mv <= V[i]) return (i - 1) * 10 + (mv - V[i - 1]) * 10 / (V[i] - V[i - 1]);
  return 100;
}

static void markSettings() { settingsDirty = true; settingsChangedAt = millis(); }

// ------------------------------------------------------------- LVGL port ---
static uint32_t tickCb() { return millis(); }

static void flushCb(lv_display_t *d, const lv_area_t *a, uint8_t *px) {
  uint32_t n = lv_area_get_width(a) * lv_area_get_height(a);
  lv_draw_sw_rgb565_swap(px, n);                 // ILI9341 wants big-endian pixels
  Display::pushRect(a->x1, a->y1, a->x2, a->y2, px, n * 2);
  lv_display_flush_ready(d);
}

// ---- the face
static bool swallow = false;                    // the finger that closed the face must not press a button below it
static uint32_t touchedAt = 0, faceAt = 0;      // last touch; when to show the face (0 = not planned)
static bool faceBack = false;                   // after the jackpot: back to the slot machine
static uint32_t faceIdleMs() {                  // Tools > Screen; 0 = never by itself
  uint8_t v = Display::settings().pad[1];       // kept in steps of 5 s, 0 (older settings) = 30 s, 255 = never
  return v == 255 ? 0 : v ? v * 5000UL : 30000UL;
}

static void readCb(lv_indev_t *, lv_indev_data_t *d) {
  int16_t x, y;
  if (Face::on()) { d->state = LV_INDEV_STATE_RELEASED; return; }      // the face reads the touch itself
  bool t = !calibrating && Display::touched(x, y);
  if (swallow) {
    static uint8_t free = 0;
    free = t ? 0 : free + 1;
    if (free >= 2) { swallow = false; free = 0; }
    t = false;
  }
  if (t) touchedAt = millis();
  if (t) {
    d->point.x = x;
    d->point.y = y;
    d->state = LV_INDEV_STATE_PRESSED;
  } else {
    d->state = LV_INDEV_STATE_RELEASED;
  }
}

// ======================================================== BANNERS, TOASTS ==
// "Run started" across the whole screen: opens like a shutter, stays a second, closes.
static lv_obj_t *banner = nullptr;
static uint32_t bannerAt = 0;
static void banH(void *o, int32_t h) {
  lv_obj_set_height((lv_obj_t *)o, h);
  lv_obj_set_y((lv_obj_t *)o, 118 - h / 2);
}
static void banAnim(int from, int to, bool del) {
  lv_anim_t a;
  lv_anim_init(&a);
  lv_anim_set_var(&a, banner);
  lv_anim_set_values(&a, from, to);
  lv_anim_set_duration(&a, 170);
  lv_anim_set_path_cb(&a, lv_anim_path_ease_out);
  lv_anim_set_exec_cb(&a, banH);
  if (del) lv_anim_set_completed_cb(&a, [](lv_anim_t *a) { lv_obj_delete_async((lv_obj_t *)a->var); });
  lv_anim_start(&a);
}
static void showBanner(const char *t, const char *sub, uint32_t bg) {
  if (banner) { lv_anim_delete(banner, nullptr); lv_obj_delete(banner); }
  banner = box(lv_layer_top(), 0, 118, TFT_W, 2, bg);
  lv_obj_remove_flag(banner, LV_OBJ_FLAG_CLICKABLE);
  lv_obj_set_style_border_color(banner, col(TX), 0);
  lv_obj_set_style_border_width(banner, 2, 0);
  lv_obj_set_style_border_side(banner, (lv_border_side_t)(LV_BORDER_SIDE_TOP | LV_BORDER_SIDE_BOTTOM), 0);
  lv_obj_t *l = text(banner, t, &cp26, 0xFFFFFF);
  lv_obj_align(l, LV_ALIGN_CENTER, 0, *sub ? -9 : 0);
  if (*sub) {
    lv_obj_t *s = text(banner, sub, &cp12, TX);
    lv_obj_set_width(s, 300);
    lv_label_set_long_mode(s, LV_LABEL_LONG_DOT);
    lv_obj_set_height(s, 16);
    lv_obj_set_style_text_align(s, LV_TEXT_ALIGN_CENTER, 0);
    lv_obj_align(s, LV_ALIGN_CENTER, 0, 15);
  }
  bannerAt = millis();
  banAnim(2, 62, false);
}
static lv_obj_t *toast;
static uint32_t toastAt = 0;
static void say(const char *t, uint32_t bg = TEAL) {
  lv_label_set_text(lv_obj_get_child(toast, 0), t);
  lv_obj_set_style_bg_color(toast, col(bg), 0);
  hide(toast, false);
  lv_obj_move_foreground(toast);
  toastAt = millis();
}

// =========================================================== HUD + RAIL ==
static void showPage(Page p);
static void openMonitor(int tab);
static void faceShow();
static lv_obj_t *hudV[3], *hudB[3], *btnArm;

static bool armed() { return Power::relay(1) && Power::relay(2); }
static void armCb(lv_event_t *) {
  bool on = !armed();
  if (!on) { Show::stopSpin(); Turn::cancel(); Motors::stop(); }
  Power::setArmed(on);
  Leds::beep(on ? 2200 : 1200, 80);
  say(on ? "Armed: motors and servos have power" : "Disarmed", on ? 0x8A5B00 : TEAL);
}
static void estopCb(lv_event_t *) {
  Show::stopSpin();
  Turn::cancel();
  Show::stopParty();
  Motors::stop();
  Power::setArmed(false);
  Leds::beep(900, 300);
  Comms::event("{\"estop\":1,\"from\":\"screen\"}");
  logEv(RED, "STOP pressed on the screen");
  showBanner("STOP", "motors stopped, relays off", 0xB3122F);
}

static void buildHud(lv_obj_t *scr) {
  lv_obj_t *h = box(scr, 0, 0, TFT_W, HUD_H, 0x22090F);
  box(h, 0, HUD_H - 1, TFT_W, 1, EDGE);
  static const char *K[3] = {"BAT", "CPU", "STM"};
  static const int X[3] = {4, 82, 145}, W[3] = {74, 59, 58};
  for (int i = 0; i < 3; i++) {
    lv_obj_t *v = box(h, X[i], 2, W[i], 27, 0x22090F);
    lv_obj_add_flag(v, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_add_event_cb(v, [](lv_event_t *e) { Show::click(); openMonitor((int)(intptr_t)lv_event_get_user_data(e)); }, LV_EVENT_CLICKED,
                        (void *)(intptr_t)(i ? 1 : 0));         // tap a reading: its chart
    text(v, K[i], &cp10, MU, 0, 5);
    hudV[i] = textR(v, &cp14, CY, 20, 1, W[i] - 21);
    hudB[i] = hp(v, 0, 20, W[i] - 1, 5, CY);
  }
  btnArm = button(h, "ARM", 209, 2, 51, 27, 0x0F3F3C, 0xBFFAF2, &cp14, armCb, nullptr, 0x22090F);
  button(h, "STOP", 264, 2, 54, 27, RED, 0xFFFFFF, &cp14, estopCb, nullptr, 0x22090F);
}

static void updateHud() {
  char t[16];
  int32_t vb = Power::vbatMv();
  if (vb > 3000) {
    int pct = batteryPct(vb);
    snprintf(t, sizeof t, "%ld.%ldV", (long)(vb / 1000), (long)(vb % 1000 / 100));
    put(hudV[0], t);
    uint32_t c = vb > 11400 ? CY : vb > 10800 ? AM : RED;
    if (vb < 11100 && (millis() / 400) % 2) c = 0xFFFFFF;      // low battery blinks
    lv_obj_set_style_text_color(hudV[0], col(c), 0);
    setHp(hudB[0], pct, c);
  } else {
    put(hudV[0], "USB");
    setHp(hudB[0], 0, CY);
  }
  bool p = piFresh() && piCpu >= 0;
  if (p) putf(hudV[1], "%d%%", piCpu);
  else put(hudV[1], Comms::piAlive() ? "--" : "off");
  uint32_t c = !Comms::piAlive() ? RED : piCpu > 90 ? RED : piCpu > 70 ? AM : CY;
  lv_obj_set_style_text_color(hudV[1], col(c), 0);
  setHp(hudB[1], p ? piCpu : 0, c);
  int tc = Comms::chipTemp10();
  putf(hudV[2], "%d\xC2\xB0", (tc + 5) / 10);
  c = tc > 850 ? RED : tc > 650 ? AM : CY;
  lv_obj_set_style_text_color(hudV[2], col(c), 0);
  setHp(hudB[2], tc / 10, c);
  static int last = -1;
  if (last != armed()) {
    last = armed();
    lv_label_set_text(lv_obj_get_child(btnArm, 0), last ? "ARMED" : "ARM");
    setBtn(btnArm, last ? AM : 0x0F3F3C, last ? INK : 0xBFFAF2);
  }
}

static void buildRail(lv_obj_t *scr) {
  lv_obj_t *rail = box(scr, 0, HUD_H, RAIL_W, PAGE_H, 0x1A080D);
  for (int i = 0; i < P_COUNT; i++) {
    lv_obj_t *b = box(rail, 1, 1 + i * 34 + i / 2, RAIL_W - 3, 34, RED);
    lv_obj_set_style_bg_opa(b, LV_OPA_TRANSP, 0);
    lv_obj_set_style_bg_opa(b, LV_OPA_COVER, LV_STATE_CHECKED);
    lv_obj_set_style_bg_grad_color(b, col(0x8D1530), 0);
    lv_obj_set_style_bg_grad_dir(b, LV_GRAD_DIR_HOR, 0);
    lv_obj_add_flag(b, LV_OBJ_FLAG_CLICKABLE);
    cut(b, 7, 0x1A080D);
    lv_obj_t *ic = lv_image_create(b);
    lv_image_set_src(ic, PAGE_ICON[i]);
    lv_obj_align(ic, LV_ALIGN_TOP_MID, 0, 0);
    lv_obj_t *l = text(b, PAGE_NAME[i], &cp10, MU);
    lv_obj_align(l, LV_ALIGN_BOTTOM_MID, 0, 0);
    lv_obj_add_event_cb(b, [](lv_event_t *e) { Show::click(); showPage((Page)(intptr_t)lv_event_get_user_data(e)); },
                        LV_EVENT_CLICKED, (void *)(intptr_t)i);
    railBtn[i] = b;
  }
}

static lv_obj_t *newPage() {
  lv_obj_t *p = box(lv_screen_active(), RAIL_W, HUD_H, PAGE_W, PAGE_H, BG);
  hide(p, true);
  return p;
}

// Tabs inside a page
struct Tabs { lv_obj_t *btn[4], *pane[4]; int n, cur; };
static Tabs tMon, tRescue, tArcade, tShop;
static void pickTab(Tabs &t, int k) {
  t.cur = k;
  for (int i = 0; i < t.n; i++) {
    hide(t.pane[i], i != k);
    setBtn(t.btn[i], i == k ? P3 : 0x1E0A10, i == k ? TX : MU);
    lv_obj_set_style_border_width(t.btn[i], i == k ? 3 : 0, 0);
  }
}
static void buildTabs(lv_obj_t *p, Tabs &t, const char *a, const char *b, const char *c = nullptr, const char *d = nullptr) {
  const char *N[4] = {a, b, c, d};
  t.n = d ? 4 : c ? 3 : 2;
  int w = (PAGE_W - 4 - (t.n - 1) * 3) / t.n;
  for (int i = 0; i < t.n; i++) {
    t.btn[i] = button(p, N[i], 2 + i * (w + 3), 2, w, 24, P1, MU, &cp12, [](lv_event_t *e) {
      Show::click();
      lv_obj_t *b = (lv_obj_t *)lv_event_get_target(e);
      for (Tabs *t : {&tMon, &tRescue, &tArcade, &tShop})
        for (int i = 0; i < t->n; i++) if (t->btn[i] == b) pickTab(*t, i);
    });
    lv_obj_set_style_border_color(t.btn[i], col(RED), 0);
    lv_obj_set_style_border_side(t.btn[i], LV_BORDER_SIDE_BOTTOM, 0);
    t.pane[i] = box(p, 0, 28, PAGE_W, PAGE_H - 28, BG);
  }
  pickTab(t, 0);
}

// ================================================= PICTURES (one buffer) ==
// Only one page is on screen at a time, so the 3D robot, the floor map and the camera share this buffer.
static const int CAM_W = 192, CAM_H = 144, MAP_W = 140, MAP_H = 197;
static uint16_t camBuf[CAM_W * CAM_H] __attribute__((aligned(4)));      // 55 KB; the map needs 140 x 197
static lv_obj_t *cvRobot, *cvMap, *cvCam;
static uint8_t jpg[24 * 1024];
static uint32_t jpgLen = 0, jpgWant = 0, lastFrameAt = 0, frames = 0, fpsT = 0;
static int frameId = -1, nextPart = 0, partsTotal = 0, imgW = CAM_W, imgMaxH = CAM_H, mapRows = 119;
static bool jpgReady = false;
static uint8_t jwork[12 * 1024] __attribute__((aligned(4)));
static char visState[24] = "", visColor[16] = "", visMsg[64] = "";
static int visBalls = -1, visNear = -1, visFps = 0;
static uint32_t visAt = 0, camKeepAlive = 0;
static float camFps = 0;

static lv_obj_t *picture(lv_obj_t *parent, int x, int y, int w, int h) {
  lv_obj_t *c = lv_canvas_create(parent);
  lv_canvas_set_buffer(c, camBuf, w, h, LV_COLOR_FORMAT_RGB565);
  lv_obj_set_pos(c, x, y);
  return c;
}
static constexpr uint16_t rgb(uint8_t r, uint8_t g, uint8_t b) { return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3); }
static uint16_t mix565(uint16_t a, uint16_t b, int t) {    // t 0..255
  int r = ((a >> 11) * (255 - t) + (b >> 11) * t) / 255, g = ((a >> 5 & 63) * (255 - t) + (b >> 5 & 63) * t) / 255,
      l = ((a & 31) * (255 - t) + (b & 31) * t) / 255;
  return r << 11 | g << 5 | l;
}

// the 3D robot: one of the ART_N views, unpacked (PackBits + palette)
static int view = 0;
static void drawRobot() {
  if (Face::on()) return;                      // camBuf holds the video of the song show now; faceHide() draws the page again
  const uint8_t *s = ART_ROBOT + ART_OFF[view], *end = ART_ROBOT + ART_OFF[view + 1];
  uint16_t *d = camBuf, *stop = camBuf + ART_W * ART_H;
  while (s < end) {
    int n = *s++;
    if (n < 128) { for (n++; n && d < stop; n--) *d++ = ART_PAL[*s++]; }
    else { uint16_t c = ART_PAL[*s++]; for (n -= 126; n && d < stop; n--) *d++ = c; }
  }
  lv_obj_invalidate(cvRobot);
}

// the floor below / around the map (100 mm squares, 35 px) and the robot from above, same scale as the map
static void drawMapRobot(bool all) {
  if (Face::on()) return;
  for (int y = all ? 0 : mapRows; y < MAP_H; y++)
    for (int x = 0; x < MAP_W; x++)
      camBuf[y * MAP_W + x] = (x % 35 == 0 || (y - mapRows + 350) % 35 == 0) ? rgb(0x5A, 0x1D, 0x2B) : rgb(0x1A, 0x08, 0x0D);
  int y0 = mapRows - TOP_FRONT, x0 = MAP_W / 2 - TOP_MID;
  for (int y = 0; y < TOP_H; y++) {
    if (y0 + y < 0 || y0 + y >= MAP_H) continue;
    for (int x = 0; x < TOP_W; x++) {
      int a = ART_TOP_A[y * TOP_W + x];
      uint16_t &p = camBuf[(y0 + y) * MAP_W + x0 + x];
      if (a) p = a > 250 ? ART_TOP[y * TOP_W + x] : mix565(p, ART_TOP[y * TOP_W + x], a);
    }
  }
}

// The Pi sends "VIS ... RUN-<state> ..." every 0.5 s while a run is on
static bool runActive(char *state, size_t n) {
  state[0] = 0;
  if (!visAt || millis() - visAt > 2000 || strncmp(visState, "RUN-", 4)) return false;
  strlcpy(state, visState + 4, n);
  for (char *c = state; *c; c++) if (*c == '_') *c = ' ';
  return true;
}

static int b64val(char c) {
  if (c >= 'A' && c <= 'Z') return c - 'A';
  if (c >= 'a' && c <= 'z') return c - 'a' + 26;
  if (c >= '0' && c <= '9') return c - '0' + 52;
  if (c == '+') return 62;
  if (c == '/') return 63;
  return -1;
}

void onImagePart(char *s) {
  if (Face::on()) return;                      // the sharp video of the song show has the buffers now
  char *e;
  int fid = strtol(s, &e, 10); s = e;
  int idx = strtol(s, &e, 10); s = e;
  int n = strtol(s, &e, 10); s = e;
  long total = strtol(s, &e, 10); s = e;
  while (*s == ' ') s++;
  if (idx == 0) { frameId = fid; nextPart = 0; jpgLen = 0; jpgWant = total; partsTotal = n; }
  if (fid != frameId || idx != nextPart || total > (long)sizeof(jpg)) { frameId = -1; return; }
  uint32_t acc = 0;
  int bits = 0;
  for (; *s; s++) {
    int v = b64val(*s);
    if (v < 0) continue;                       // '=' padding / junk
    acc = (acc << 6) | v;
    bits += 6;
    if (bits >= 8) {
      bits -= 8;
      if (jpgLen >= sizeof(jpg)) { frameId = -1; return; }
      jpg[jpgLen++] = (acc >> bits) & 0xFF;
    }
  }
  nextPart++;
  if (nextPart == partsTotal) {
    if (jpgLen == jpgWant && (page == P_RESCUE || page == P_LINE)) jpgReady = true;
    frameId = -1;
  }
}

void onVision(char *s) {
  // <balls> <state> <near_cm> <near_colour> <cam_fps> <message...>
  char *e;
  visBalls = strtol(s, &e, 10); s = e;
  while (*s == ' ') s++;
  int k = 0;
  while (*s && *s != ' ' && k < (int)sizeof(visState) - 1) visState[k++] = *s++;
  visState[k] = 0;
  visNear = strtol(s, &e, 10); s = e;
  while (*s == ' ') s++;
  k = 0;
  while (*s && *s != ' ' && k < (int)sizeof(visColor) - 1) visColor[k++] = *s++;
  visColor[k] = 0;
  visFps = strtol(s, &e, 10); s = e;
  while (*s == ' ') s++;
  strncpy(visMsg, s, sizeof(visMsg) - 1);
  visMsg[sizeof(visMsg) - 1] = 0;
  visAt = millis();
}

void onNet(char *s) {
  // <kind> <ip> <name> repeated (max 3); WiFi names come with spaces turned into _
  int n = 0;
  while (*s && n < 3) {
    char *f[3];
    for (int k = 0; k < 3; k++) {
      while (*s == ' ') s++;
      f[k] = s;
      while (*s && *s != ' ') s++;
      if (*s) *s++ = 0;
    }
    if (!*f[0] || !*f[1]) break;
    NetAddr &a = netAddr[n++];
    strlcpy(a.kind, f[0], sizeof a.kind);
    strlcpy(a.ip, f[1], sizeof a.ip);
    strlcpy(a.name, *f[2] ? f[2] : "-", sizeof a.name);
    for (char *c = a.name; *c; c++) if (*c == '_') *c = ' ';
  }
  netN = n;
  netAt = millis();
}

static int nums(char *s, int *out, int n) {
  int k = 0;
  char *e;
  for (; k < n; k++, s = e) { long v = strtol(s, &e, 10); if (e == s) break; out[k] = v; }
  return k;
}
void onPi(char *s) {
  int v[6];
  if (nums(s, v, 6) < 6) return;
  piCpu = v[0]; piT10 = v[1]; piMem = v[2]; piMemTot = v[3]; piFan = v[4]; piLow = v[5];
  piAt = millis();
}
void onLine(char *s) {
  int v[10];
  if (nums(s, v, 10) < 10) return;
  memcpy(ln, v, sizeof ln);
  lnAt = millis();
}

struct JSrc { const uint8_t *p; uint32_t n, pos; };
static size_t jIn(JDEC *jd, uint8_t *buf, size_t n) {
  JSrc *s = (JSrc *)jd->device;
  if (n > s->n - s->pos) n = s->n - s->pos;
  if (buf) memcpy(buf, s->p + s->pos, n);
  s->pos += n;
  return n;
}
static int jOut(JDEC *, void *bitmap, JRECT *r) {
  const uint8_t *src = (const uint8_t *)bitmap;
  for (int y = r->top; y <= r->bottom; y++) {
    for (int x = r->left; x <= r->right; x++, src += 3) {
      if (x < imgW && y < imgMaxH)
        camBuf[y * imgW + x] = ((src[2] & 0xF8) << 8) | ((src[1] & 0xFC) << 3) | (src[0] >> 3);   // B,G,R in
    }
  }
  return 1;
}

static void decodeFrame() {
  jpgReady = false;
  JDEC jd;
  JSrc s = {jpg, jpgLen, 0};
  if (jd_prepare(&jd, jIn, jwork, sizeof(jwork), &s) != JDR_OK) return;
  bool map = page == P_LINE;
  if (map != (jd.width == MAP_W)) return;                 // a picture asked for the page before this one
  imgW = map ? MAP_W : CAM_W;
  imgMaxH = map ? MAP_H : CAM_H;
  if (jd_decomp(&jd, jOut, 0) != JDR_OK) return;
  if (map) { mapRows = constrain((int)jd.height, 16, 150); drawMapRobot(false); }
  lv_obj_invalidate(map ? cvMap : cvCam);
  lastFrameAt = millis();
  frames++;
  if (millis() - fpsT >= 2000) {
    camFps = frames * 1000.0f / (millis() - fpsT);
    frames = 0;
    fpsT = millis();
  }
}
static bool live() { return lastFrameAt && millis() - lastFrameAt < 2500; }
static void keepCam(const char *msg) {                    // ask the Pi to keep streaming
  if (millis() - camKeepAlive < 1000) return;
  camKeepAlive = millis();
  Comms::event(msg);
}

// ===================================================================== RUN ==
static lv_obj_t *btnRun[2];
static void runCb(lv_event_t *) {
  if (!Comms::piAlive()) { Leds::beep(500, 250); say("No Raspberry Pi: the run needs it", 0xA3142E); return; }
  Show::click();
  Comms::event("{\"ui\":\"run\"}");
}
static void updateRun() {
  static int last = -1;
  char st[20];
  int run = runActive(st, sizeof st);
  if (run == last) return;
  bool gone = !visAt || millis() - visAt > 2000;            // no more lines from the Pi
  if (gone) strlcpy(visMsg, "the Pi stopped answering", sizeof visMsg);
  if (last >= 0) {
    if (run && faceIdleMs()) faceAt = millis() + (millis() - touchedAt < 5000 ? 1500 : 1);   // the face takes over
    if (run) showBanner("Run started", "", 0x0C6B62);
    else if (strstr(visMsg, "finished")) showBanner("Run finished", visMsg, 0x0C6B62);
    else if (strstr(visMsg, "lost")) showBanner("Line lost", visMsg, 0xB3122F);
    else showBanner("Run stopped", visMsg, 0x8A5B00);
    if (run) logEv(OK, "Run started");
    else {
      logEv(AM, "Run over: %s", *visMsg ? visMsg : "stopped");
      if (lnAt) logEv(CY, "%d.%d s, %d mm, green %d, corners %d, lost %d", ln[1] / 10, ln[1] % 10, ln[2], ln[4], ln[5], ln[8]);
    }
  }
  last = run;
  for (lv_obj_t *b : btnRun) {
    lv_label_set_text(lv_obj_get_child(b, 0), run ? LV_SYMBOL_STOP " STOP" : LV_SYMBOL_PLAY " RUN");
    setBtn(b, run ? RED : AM, run ? 0xFFFFFF : INK);
  }
}

// =================================================================== ROBOT ==
static lv_obj_t *lblHero, *lblLast, *stV[5], *stB[5], *modDot[6], *lblNet;
static uint32_t dragAt = 0;

static void buildRobot() {
  lv_obj_t *p = pages[P_ROBOT] = newPage();
  cvRobot = picture(p, 2, 2, ART_W, ART_H);
  lv_obj_add_flag(cvRobot, LV_OBJ_FLAG_CLICKABLE);
  lv_obj_add_event_cb(cvRobot, [](lv_event_t *) {        // drag = turn the robot
    static int acc = 0;
    lv_point_t v;
    lv_indev_get_vect(lv_indev_active(), &v);
    acc += v.x;
    int d = acc / 4;
    if (d) { acc -= d * 4; view = ((view - d) % ART_N + ART_N) % ART_N; drawRobot(); }
    dragAt = millis();
  }, LV_EVENT_PRESSING, nullptr);
  box(p, 8, 9, 4, 21, RED);
  text(p, "HTFMORT", &cp26, TX, 16, 2);
  lblHero = text(p, "", &cp12, CY, 9, 34);
  lblLast = text(p, "", &cp10, MU, 8, 134);             // the newest line of the log
  lv_obj_set_size(lblLast, 162, 13);
  lv_label_set_long_mode(lblLast, LV_LABEL_LONG_DOT);

  static const char *K[5] = {"Motors", "Servos", "LED strip", "Pi temp", "Pi mem"};
  lv_obj_t *r = plate(p, 177, 3, 97, 145);
  for (int i = 0; i < 5; i++) {
    text(r, K[i], &cp10, MU, 7, 5 + i * 28);
    stV[i] = textR(r, &cp12, CY, 40, 3 + i * 28, 49);
    stB[i] = hp(r, 7, 19 + i * 28, 82, 5, CY);
  }
  btnRun[0] = button(p, LV_SYMBOL_PLAY " RUN", 2, 152, 92, 53, AM, INK, &cp18, runCb);
  lv_obj_t *m = plate(p, 98, 152, 176, 53);
  static const char *M[6] = {"Pi", "Motors", "Servos", "Gyro", "Meter 1", "Meter 2"};
  for (int i = 0; i < 6; i++) {
    int x = 9 + (i % 3) * 56, y = 5 + (i / 3) * 14;
    modDot[i] = box(m, x, y + 3, 6, 6, DIM);
    text(m, M[i], &cp10, MU, x + 9, y);
  }
  lblNet = text(m, "", &cp12, CY, 8, 34);
  lv_obj_set_size(lblNet, 162, 16);
  lv_label_set_long_mode(lblNet, LV_LABEL_LONG_DOT);
}

static void updateRobot() {
  char a[24], b[24], st[20];
  const Power::Rail &m = Power::motor(), &s = Power::servo();
  fmtA(a, sizeof a, m.ma); put(stV[0], Power::motorPowered() ? a : "off"); setHp(stB[0], Power::motorPowered() ? abs(m.ma) / 100 : 0, AM);
  fmtA(a, sizeof a, s.ma); put(stV[1], Power::servoPowered() ? a : "off"); setHp(stB[1], Power::servoPowered() ? abs(s.ma) / 50 : 0, AM);
  int ma = Leds::estimatedMa();
  fmtA(a, sizeof a, ma); put(stV[2], a); setHp(stB[2], ma / 25, CY);
  if (piFresh()) {
    if (piT10 > 0) putf(stV[3], "%d\xC2\xB0" "C", (piT10 + 5) / 10); else put(stV[3], "--"); setHp(stB[3], piT10 / 10, piT10 > 800 ? RED : piT10 > 700 ? AM : CY);
    putf(stV[4], "%d.%d GB", piMem / 1024, piMem % 1024 * 10 / 1024); setHp(stB[4], piMemTot ? piMem * 100 / piMemTot : 0, CY);
  } else {
    put(stV[3], "--"); put(stV[4], "--"); setHp(stB[3], 0, CY); setHp(stB[4], 0, CY);
  }
  if (runActive(st, sizeof st)) putf(lblHero, "Following the line: %s", st);
  else put(lblHero, armed() ? "Armed" : (Power::relay(1) || Power::relay(2)) ? "Partly armed" : "Not armed");
  if (evN) {
    putf(lblLast, "%lu:%02lu %s", (unsigned long)(evs[0].s / 60), (unsigned long)(evs[0].s % 60), evs[0].t);
    lv_obj_set_style_text_color(lblLast, col(evs[0].c), 0);
  }
  // green = ok, amber = just not powered, red = missing
  bool rl = Power::relay(1);
  uint32_t c[6] = {Comms::piAlive() ? OK : RED, Motors::online() ? OK : rl ? RED : AM, !Servos::present() ? RED : Power::servoPowered() ? OK : AM,
                   Imu::present() ? OK : RED, m.present ? OK : RED, s.present ? OK : RED};
  for (int i = 0; i < 6; i++) lv_obj_set_style_bg_color(modDot[i], col(c[i]), 0);
  // the web page's address; with more than one (WiFi + cable) they take turns every 3 s
  (void)b;
  if (netFresh() && netN > 0) {
    const NetAddr &a = netAddr[(millis() / 3000) % netN];
    putf(lblNet, "%s %s:8080", !strcmp(a.kind, "ap") ? "AP" : !strcmp(a.kind, "eth") ? "LAN" : "WiFi", a.ip);
  } else {
    put(lblNet, Comms::piAlive() ? "Pi: no network" : "Waiting for the Pi");
  }
}

// the turntable: stops while a run is on, so drawing never slows the robot down
static void turnTimer(lv_timer_t *) {
  char st[20];
  for (int c = 1; c <= 4; c++) if (Motors::outputPct(c)) return;      // also while the robot moves
  if (Face::on() || page != P_ROBOT || calibrating || millis() - dragAt < 4000 || runActive(st, sizeof st) || Show::spinning()) return;
  view = (view + 1) % ART_N;
  drawRobot();
}

// ==================================================================== LINE ==
static lv_obj_t *lnSt, *lnMsg, *lnV[9], *lnWait;
static void buildLine() {
  lv_obj_t *p = pages[P_LINE] = newPage();
  lv_obj_t *f = box(p, 2, 3, MAP_W + 4, MAP_H + 4, BG);
  lv_obj_set_style_border_color(f, col(EDGE), 0);
  lv_obj_set_style_border_width(f, 1, 0);
  cvMap = picture(f, 1, 1, MAP_W, MAP_H);
  text(f, "grid 100 mm", &cp10, MU, 5, 1);
  lnWait = text(f, "Waiting for\nthe floor map", &cp12, TX);
  lv_obj_set_style_text_align(lnWait, LV_TEXT_ALIGN_CENTER, 0);
  lv_obj_align(lnWait, LV_ALIGN_TOP_MID, 0, 44);
  btnRun[1] = button(p, LV_SYMBOL_PLAY " RUN", 150, 3, 124, 44, AM, INK, &cp18, runCb);
  lv_obj_t *s = plate(p, 150, 50, 124, 50, DARK);
  lnSt = text(s, "", &cp14, AM, 9, 2);
  lnMsg = text(s, "", &cp10, TX, 7, 19);
  lv_obj_set_size(lnMsg, 112, 27);
  lv_label_set_long_mode(lnMsg, LV_LABEL_LONG_DOT);
  static const char *K[9] = {"time s", "metres", "tilt", "green", "corner", "turns", "gaps", "lost", "obst."};
  for (int i = 0; i < 9; i++) {
    lv_obj_t *c = box(p, 150 + (i % 3) * 42, 103 + (i / 3) * 34, 40, 32, DARK);
    lv_obj_set_style_border_color(c, col(P3), 0);
    lv_obj_set_style_border_width(c, 1, 0);
    lnV[i] = text(c, "-", &cp14, CY, 4, 0);
    text(c, K[i], &cp10, MU, 3, 17);
  }
}
static void updateLine() {
  char st[20];
  bool run = runActive(st, sizeof st), vis = visAt && millis() - visAt < 3000;
  if (st[0]) st[0] = toupper(st[0]);
  put(lnSt, run ? st : "Not running");
  lv_obj_set_style_text_color(lnSt, col(run ? AM : MU), 0);
  put(lnMsg, vis && *visMsg ? visMsg : !Comms::piAlive() ? "no Raspberry Pi" : run ? "" : "Switch 1 or RUN starts it");
  if (lnAt && millis() - lnAt < 4000) {
    static int old[9];
    char t[12];
    int mm = ln[2];
    for (int i = 0; i < 9; i++) {
      int v = i == 0 ? ln[1] : i == 1 ? mm : ln[i + 1];
      if (i == 0 || i == 2) snprintf(t, sizeof t, i ? "%d\xC2\xB0" : "%d", v / 10);
      else if (i == 1) snprintf(t, sizeof t, "%d.%02d", mm / 1000, mm % 1000 / 10);
      else snprintf(t, sizeof t, "%d", v);
      put(lnV[i], t);
      if (i > 2 && v > old[i]) {                        // a new green / corner / ...: flash it
        lv_anim_t a;
        lv_anim_init(&a);
        lv_anim_set_var(&a, lnV[i]);
        lv_anim_set_values(&a, 255, 0);
        lv_anim_set_duration(&a, 900);
        lv_anim_set_exec_cb(&a, [](void *o, int32_t x) { lv_obj_set_style_text_color((lv_obj_t *)o, lv_color_mix(col(0xFFFFFF), col(CY), x), 0); });
        lv_anim_start(&a);
      }
      old[i] = v;
    }
  }
  hide(lnWait, live());
  keepCam("{\"ui\":\"cam\",\"on\":1,\"view\":\"line\"}");
}

// ================================================================= MONITOR ==
// Charts of the last 2 minutes (one point per second: the LOWEST battery voltage and the HIGHEST current of
// that second, so short dips and peaks are not missed), attitude + tracks, and the event log.
static const int PTS = 120;
struct Chart { lv_obj_t *c, *now, *hi, *lo; lv_chart_series_t *s[2]; };
static Chart chBat, chAmp, chCpu, chTemp;
static int32_t secVb = 0, secMa = 0, secSa = 0;             // this second
static int32_t lowVb = 0, topMa = 0, topSa = 0, topCpu = 0, topPi = 0, topStm = 0;   // since the start
static lv_obj_t *att, *dial, *lblAtt, *lblYawV, *trB[3], *trV[3], *lblEnc, *dipB[NUM_DIP], *btnDot, *evRow[EVS];

static void mkChart(lv_obj_t *p, Chart &c, int y, const char *title, uint32_t c1, uint32_t c2) {
  lv_obj_t *b = plate(p, 2, y, 272, 88);
  text(b, title, &cp12, TX, 10, 2);
  c.now = textR(b, &cp12, CY, 86, 2, 178);
  c.hi = textR(b, &cp10, MU, 2, 18, 30);
  c.lo = textR(b, &cp10, MU, 2, 70, 30);
  c.c = lv_chart_create(b);
  lv_obj_remove_style_all(c.c);
  lv_obj_set_pos(c.c, 36, 22);
  lv_obj_set_size(c.c, 228, 58);
  lv_obj_remove_flag(c.c, LV_OBJ_FLAG_CLICKABLE);
  lv_obj_set_style_line_color(c.c, col(P3), LV_PART_MAIN);
  lv_obj_set_style_line_width(c.c, 1, LV_PART_MAIN);
  lv_obj_set_style_line_width(c.c, 2, LV_PART_ITEMS);
  lv_chart_set_type(c.c, LV_CHART_TYPE_LINE);
  lv_chart_set_update_mode(c.c, LV_CHART_UPDATE_MODE_SHIFT);
  lv_chart_set_point_count(c.c, PTS);
  lv_chart_set_div_line_count(c.c, 3, 0);
  c.s[0] = lv_chart_add_series(c.c, col(c1), LV_CHART_AXIS_PRIMARY_Y);
  c.s[1] = c2 ? lv_chart_add_series(c.c, col(c2), LV_CHART_AXIS_PRIMARY_Y) : nullptr;
}
static void scaleChart(Chart &c, int span, int lo, int hi, int div) {   // lo / hi: fixed limits, -1 = from the data
  int32_t a = INT32_MAX, b = INT32_MIN;
  for (lv_chart_series_t *s : c.s) {
    if (!s) continue;
    int32_t *v = lv_chart_get_y_array(c.c, s);
    for (int i = 0; i < PTS; i++) if (v[i] != LV_CHART_POINT_NONE) { a = min(a, v[i]); b = max(b, v[i]); }
  }
  if (a > b) { a = lo < 0 ? 0 : lo; b = a + span; }
  if (lo >= 0) a = lo;
  if (hi >= 0) b = hi;
  if (b - a < span) { if (lo >= 0) b = a + span; else { int32_t m = (a + b) / 2; a = m - span / 2; b = a + span; } }
  int32_t pad = hi >= 0 ? 0 : (b - a) / 12 + 1;
  b += pad;
  if (lo < 0) a -= pad;
  lv_chart_set_range(c.c, LV_CHART_AXIS_PRIMARY_Y, a, b);
  if (div == 1) { putf(c.hi, "%ld", (long)b); putf(c.lo, "%ld", (long)a); }
  else { putf(c.hi, "%ld.%ld", (long)(b / div), (long)(b % div * 10 / div)); putf(c.lo, "%ld.%ld", (long)(a / div), (long)(a % div * 10 / div)); }
}

// every loop: catch the short dips and peaks
static void catchPeaks() {
  int32_t vb = Power::vbatMv(), ma = Power::motorPowered() ? abs(Power::motor().ma) : 0, sa = Power::servoPowered() ? abs(Power::servo().ma) : 0;
  if (vb > 3000 && (!secVb || vb < secVb)) secVb = vb;
  if (ma > secMa) secMa = ma;
  if (sa > secSa) secSa = sa;
}
static void sampleTimer(lv_timer_t *) {
  if (secVb && (!lowVb || secVb < lowVb)) lowVb = secVb;
  topMa = max(topMa, secMa);
  topSa = max(topSa, secSa);
  bool p = piFresh() && piCpu >= 0;
  int tc = Comms::chipTemp10();
  bool pt = p && piT10 > 0;
  if (p) { topCpu = max(topCpu, (int32_t)piCpu); topPi = max(topPi, (int32_t)piT10); }
  topStm = max(topStm, (int32_t)tc);
  lv_chart_set_next_value(chBat.c, chBat.s[0], secVb ? secVb / 10 : LV_CHART_POINT_NONE);
  lv_chart_set_next_value(chAmp.c, chAmp.s[0], secMa / 10);
  lv_chart_set_next_value(chAmp.c, chAmp.s[1], secSa / 10);
  lv_chart_set_next_value(chCpu.c, chCpu.s[0], p ? piCpu : LV_CHART_POINT_NONE);
  lv_chart_set_next_value(chTemp.c, chTemp.s[0], pt ? piT10 : LV_CHART_POINT_NONE);
  lv_chart_set_next_value(chTemp.c, chTemp.s[1], tc);
  char a[12], b[12];
  if (secVb) { fmtV(a, sizeof a, secVb); fmtV(b, sizeof b, lowVb); putf(chBat.now, "%s   lowest %s", a, b); }
  else put(chBat.now, "no battery");
  fmtA(a, sizeof a, topMa); fmtA(b, sizeof b, topSa);
  putf(chAmp.now, "peaks  %s / %s", a, b);
  if (p) putf(chCpu.now, "%d%%   highest %ld%%", piCpu, (long)topCpu);
  else put(chCpu.now, "no data from the Pi");
  putf(chTemp.now, "highest  %ld\xC2\xB0 / %ld\xC2\xB0", (long)(topPi / 10), (long)(topStm / 10));
  scaleChart(chBat, 40, -1, -1, 100);
  scaleChart(chAmp, 100, 0, -1, 100);
  scaleChart(chCpu, 100, 0, 100, 1);
  scaleChart(chTemp, 100, -1, -1, 10);
  secVb = secMa = secSa = 0;
}

static void lineAt(lv_layer_t *l, float x1, float y1, float x2, float y2, int w, uint32_t c) {
  lv_draw_line_dsc_t d;
  lv_draw_line_dsc_init(&d);
  d.p1.x = x1; d.p1.y = y1; d.p2.x = x2; d.p2.y = y2;
  d.width = w;
  d.color = col(c);
  lv_draw_line(l, &d);
}
static void attCb(lv_event_t *e) {                          // horizon: tilts with roll, moves with pitch
  lv_obj_t *o = (lv_obj_t *)lv_event_get_target(e);
  lv_layer_t *l = lv_event_get_layer(e);
  lv_area_t a;
  lv_obj_get_coords(o, &a);
  float cx = (a.x1 + a.x2) / 2.0f, cy = (a.y1 + a.y2) / 2.0f, r = Imu::roll() * DEG_TO_RAD, p = constrain(Imu::pitch(), -28.0f, 28.0f);
  float c = cosf(r), s = sinf(r);
  for (int k = -2; k <= 2; k++) {                           // one line every 10 degrees
    float d = p * 1.3f + k * 13, h = k ? 12 : 44;
    if (fabsf(d) > 40) continue;
    lineAt(l, cx - h * c - d * s, cy - h * s + d * c, cx + h * c - d * s, cy + h * s + d * c, k ? 1 : 3, k ? MU : CY);
  }
  lineAt(l, cx - 30, cy, cx - 12, cy, 3, RED);              // the robot
  lineAt(l, cx + 12, cy, cx + 30, cy, 3, RED);
  lineAt(l, cx, cy - 3, cx, cy + 3, 3, RED);
}
static void dialCb(lv_event_t *e) {
  lv_area_t a;
  lv_obj_get_coords((lv_obj_t *)lv_event_get_target(e), &a);
  float cx = (a.x1 + a.x2) / 2.0f, cy = (a.y1 + a.y2) / 2.0f, r = -Imu::yaw() * DEG_TO_RAD, s = sinf(r), c = cosf(r);
  lineAt(lv_event_get_layer(e), cx - 8 * s, cy + 8 * c, cx + 17 * s, cy - 17 * c, 4, RED);
}

static void buildMon() {
  lv_obj_t *p = pages[P_MON] = newPage();
  buildTabs(p, tMon, "Power", "Heat", "Motion", "Log");
  mkChart(tMon.pane[0], chBat, 0, "Battery V", CY, 0);
  mkChart(tMon.pane[0], chAmp, 91, "Amps", RED, AM);
  text(tMon.pane[0], "motors", &cp12, RED, 54, 93);
  text(tMon.pane[0], "servos", &cp12, AM, 100, 93);
  mkChart(tMon.pane[1], chCpu, 0, "Pi CPU %", CY, 0);
  mkChart(tMon.pane[1], chTemp, 91, "Temp \xC2\xB0" "C", AM, CY);
  text(tMon.pane[1], "Pi", &cp12, AM, 74, 93);
  text(tMon.pane[1], "STM32", &cp12, CY, 92, 93);

  lv_obj_t *m = tMon.pane[2];
  lv_obj_t *f = plate(m, 2, 0, 112, 132);
  att = box(f, 6, 6, 100, 100, DARK);
  lv_obj_add_event_cb(att, attCb, LV_EVENT_DRAW_MAIN_END, nullptr);
  lblAtt = text(f, "", &cp10, CY, 6, 112);
  lv_obj_t *t = plate(m, 117, 0, 157, 74);
  static const char *TN[3] = {"Left", "Right", "Piston"};
  for (int i = 0; i < 3; i++) {
    text(t, TN[i], &cp12, MU, 9, 6 + i * 21);
    trB[i] = hp(t, 48, 11 + i * 21, 66, 8, i == 2 ? AM : RED);
    lv_bar_set_mode(trB[i], LV_BAR_MODE_SYMMETRICAL);
    lv_bar_set_range(trB[i], -100, 100);
    trV[i] = textR(t, &cp12, CY, 114, 6 + i * 21, 37);
  }
  lv_obj_t *y = plate(m, 117, 77, 157, 55);
  dial = box(y, 8, 7, 42, 42, DARK);
  lv_obj_set_style_radius(dial, LV_RADIUS_CIRCLE, 0);
  lv_obj_set_style_border_color(dial, col(EDGE), 0);
  lv_obj_set_style_border_width(dial, 1, 0);
  lv_obj_add_event_cb(dial, dialCb, LV_EVENT_DRAW_MAIN_END, nullptr);
  lblYawV = text(y, "", &cp12, CY, 58, 10);
  lv_obj_t *w = plate(m, 2, 135, 272, 42);
  text(w, "Switches", &cp10, MU, 9, 3);
  for (int i = 0; i < NUM_DIP; i++) {
    dipB[i] = box(w, 9 + i * 15, 18, 11, 17, DARK);
    lv_obj_set_style_border_color(dipB[i], col(EDGE), 0);
    lv_obj_set_style_border_width(dipB[i], 1, 0);
    box(dipB[i], 1, 9, 7, 5, DIM);
  }
  text(w, "Button A", &cp10, MU, 78, 3);
  btnDot = box(w, 92, 20, 12, 12, DARK);
  lv_obj_set_style_border_color(btnDot, col(EDGE), 0);
  lv_obj_set_style_border_width(btnDot, 1, 0);
  text(w, "Encoders M1-M4", &cp10, MU, 132, 3);
  lblEnc = text(w, "", &cp12, CY, 132, 18);

  lv_obj_t *l = tMon.pane[3];
  lv_obj_add_flag(l, LV_OBJ_FLAG_SCROLLABLE);
  lv_obj_set_scroll_dir(l, LV_DIR_VER);
  for (int i = 0; i < EVS; i++) {
    evRow[i] = text(l, "", &cp12, MU, 6, 2 + i * 17);
    lv_obj_set_size(evRow[i], 264, 16);
    lv_label_set_long_mode(evRow[i], LV_LABEL_LONG_DOT);
  }
}

static void updateMon() {
  if (tMon.cur == 2) {
    int pi = (int)lroundf(Imu::pitch()), ro = (int)lroundf(Imu::roll());
    if (Imu::present()) putf(lblAtt, "pitch %d\xC2\xB0   roll %d\xC2\xB0", pi, ro);
    else put(lblAtt, "no gyro");
    lv_obj_invalidate(att);
    lv_obj_invalidate(dial);
    putf(lblYawV, "Yaw %d\xC2\xB0\n%d\xC2\xB0/s", (int)lroundf(Imu::yaw()), (int)lroundf(Imu::gz()));
    static const uint8_t CH[3] = {MOTOR_LEFT_CH, MOTOR_RIGHT_CH, PISTON_CH};
    for (int i = 0; i < 3; i++) {
      int o = Motors::outputPct(CH[i]);
      if (lv_bar_get_value(trB[i]) != o) lv_bar_set_value(trB[i], o, LV_ANIM_ON);
      putf(trV[i], "%d%%", o);
    }
    for (int i = 0; i < NUM_DIP; i++) {
      bool on = digitalRead(DIP_PINS[i]) == LOW;
      lv_obj_t *k = lv_obj_get_child(dipB[i], 0);
      lv_obj_set_y(k, on ? 1 : 9);
      lv_obj_set_style_bg_color(k, col(on ? CY : DIM), 0);
    }
    lv_obj_set_style_bg_color(btnDot, col(digitalRead(BUTTON_A_PIN) == LOW ? OK : DARK), 0);
    putf(lblEnc, "%ld %ld %ld %ld", (long)Motors::encoder(1), (long)Motors::encoder(2), (long)Motors::encoder(3), (long)Motors::encoder(4));
  } else if (tMon.cur == 3 && evNew) {
    evNew = false;
    for (int i = 0; i < evN; i++) {
      putf(evRow[i], "%lu:%02lu  %s", (unsigned long)(evs[i].s / 60), (unsigned long)(evs[i].s % 60), evs[i].t);
      lv_obj_set_style_text_color(evRow[i], col(evs[i].c), 0);
    }
  }
}
static void openMonitor(int tab) { pickTab(tMon, tab); evNew = true; showPage(P_MON); }

// Fills the log: looks for changes, wherever they come from (page, switch, button, faults)
static bool changed(int i, int v) {                         // the first look only remembers
  static int was[16];
  static bool known[16];
  bool c = known[i] && was[i] != v;
  known[i] = true;
  was[i] = v;
  return c;
}
static void watch() {
  bool a = armed(), pi = Comms::piAlive(), yb = Motors::online(), rl = Power::relay(1);
  int32_t vb = Power::vbatMv();
  if (changed(0, a)) { if (a) logEv(AM, "Armed"); else logEv(MU, "Disarmed"); }
  if (changed(1, pi)) { if (pi) logEv(OK, "Raspberry Pi connected"); else logEv(RED, "Raspberry Pi: no answer"); }
  if (changed(2, yb)) { if (yb) logEv(OK, "Motor driver online"); else if (rl) { logEv(RED, "Motor driver stopped answering"); Face::oops("Motor driver lost"); } }
  if (changed(3, Imu::present()) && !Imu::present()) logEv(RED, "Gyro stopped answering");
  if (changed(4, Servos::present()) && !Servos::present()) logEv(RED, "Servo driver stopped answering");
  static int lvl = 0;                                       // battery level only goes down, back up after +0.3 V
  int now = vb < 3000 ? 0 : vb < 10500 ? 2 : vb < 11100 ? 1 : 0;
  if (vb > 3000 && now > lvl) { lvl = now; logEv(now == 2 ? RED : AM, now == 2 ? "Battery EMPTY: %ld.%02ld V" : "Battery low: %ld.%02ld V", (long)(vb / 1000), (long)(vb % 1000 / 10)); }
  if (vb > 11400) lvl = 0;
  if (changed(5, Power::onBuck())) logEv(MU, "5 V now from %s", Power::onBuck() ? "the buck" : "USB-C");
  if (piFresh() && piLow >= 0 && changed(6, piLow) && piLow) logEv(RED, "Pi: 5 V supply too low");
  static uint32_t t = 0, e1 = 0, e2 = 0, r1 = 0, r2 = 0;
  static bool first = true;
  if (first || millis() - t > 2000) {
    t = millis();
    if (!first && Bus::err1 != e1) logEv(AM, "I2C bus 1: %lu errors", (unsigned long)(Bus::err1 - e1));
    if (!first && Bus::err2 != e2) logEv(AM, "I2C bus 2: %lu errors", (unsigned long)(Bus::err2 - e2));
    if (!first && Bus::recov1 != r1) logEv(RED, "I2C bus 1 was stuck: repaired");
    if (!first && Bus::recov2 != r2) logEv(RED, "I2C bus 2 was stuck: repaired");
    e1 = Bus::err1; e2 = Bus::err2; r1 = Bus::recov1; r2 = Bus::recov2;
    first = false;
  }
  if (lnAt && ln[0]) {
    static const char *N[4] = {"Green square", "Sharp corner", "Line lost", "Obstacle"};
    static const uint8_t K[4] = {4, 5, 8, 9};
    static const uint32_t C[4] = {OK, AM, RED, AM};
    for (int i = 0; i < 4; i++) if (changed(8 + i, ln[K[i]]) && ln[K[i]]) logEv(C[i], "%s (%d) at %d.%d s", N[i], ln[K[i]], ln[1] / 10, ln[1] % 10);
  }
}

// ================================================================== RESCUE ==
static lv_obj_t *lblCamWait, *lblBalls, *lblNear, *lblCState, *svBar[4], *svValue[4];

static void poseCb(lv_event_t *e) {
  Show::click();
  if (!Power::servoPowered()) say("No servo power: press ARM", 0xA3142E);
  switch ((int)(intptr_t)lv_event_get_user_data(e)) {
    case 0: Servos::setAngle(SV_CH[1], CLAW_L_OPEN_DEG); Servos::setAngle(SV_CH[2], CLAW_R_OPEN_DEG); break;
    case 1: Servos::setAngle(SV_CH[1], CLAW_L_CLOSED_DEG); Servos::setAngle(SV_CH[2], CLAW_R_CLOSED_DEG); break;
    case 2: Servos::setAngle(SV_CH[0], SHOULDER_UP_DEG); break;
    case 3: Servos::setAngle(SV_CH[0], SHOULDER_DOWN_DEG); break;
    case 4: Servos::relaxAll(); break;
  }
}

static void buildRescue() {
  lv_obj_t *p = pages[P_RESCUE] = newPage();
  buildTabs(p, tRescue, "Balls", "Arm");
  lv_obj_t *a = tRescue.pane[0];
  lv_obj_t *f = box(a, 2, 0, CAM_W + 2, CAM_H + 2, 0x000000);
  lv_obj_set_style_border_color(f, col(EDGE), 0);
  lv_obj_set_style_border_width(f, 1, 0);
  cvCam = picture(f, 0, 0, CAM_W, CAM_H);
  for (int i = 0; i < 4; i++) {                           // corner marks, like on the web page
    int x = i & 1 ? CAM_W - 18 : 4, y = i & 2 ? CAM_H - 6 : 4;
    box(f, x, y, 14, 2, CY);
    box(f, i & 1 ? CAM_W - 6 : 4, i & 2 ? CAM_H - 18 : 4, 2, 14, CY);
  }
  lblCamWait = text(f, "Waiting for the camera", &cp12, TX);
  lv_obj_center(lblCamWait);
  lblCState = text(a, "", &cp12, TX, 4, 148);
  lv_obj_set_size(lblCState, 192, 30);
  lv_label_set_long_mode(lblCState, LV_LABEL_LONG_DOT);
  lv_obj_t *r = plate(a, 200, 0, 74, 92);
  lv_obj_align(text(r, "balls", &cp10, MU), LV_ALIGN_TOP_MID, 0, 3);
  lblBalls = text(r, "-", &cp26, AM);
  lv_obj_align(lblBalls, LV_ALIGN_TOP_MID, 0, 12);
  lblNear = text(r, "", &cp10, TX, 2, 46);
  lv_obj_set_width(lblNear, 68);
  lv_obj_set_style_text_align(lblNear, LV_TEXT_ALIGN_CENTER, 0);
  button(a, "GET", 200, 96, 74, 40, AM, INK, &cp18, [](lv_event_t *) { Show::click(); Comms::event("{\"ui\":\"collect\"}"); });
  button(a, "ABORT", 200, 140, 74, 36, RED, 0xFFFFFF, &cp14, [](lv_event_t *) {
    Show::click();
    Motors::stop();
    Comms::event("{\"ui\":\"abort\"}");
  });

  lv_obj_t *b = tRescue.pane[1];
  for (int i = 0; i < 4; i++) {
    lv_obj_t *row = plate(b, 2, i * 28, 272, 26, P1, P3, 6);
    text(row, SV_NAME[i], &cp12, TX, 10, 4);
    svBar[i] = hp(row, 78, 9, 140, 8, i == 3 ? CY : RED);           // read only: 0..180 degrees
    svValue[i] = textR(row, &cp12, CY, 226, 4, 40);
  }
  static const char *Q[5] = {"Claw open", "Claw close", "Arm up", "Arm down", "Relax all"};
  for (int i = 0; i < 5; i++)
    button(b, Q[i], 2 + (i % 3) * 91, 114 + (i / 3) * 33, 89, 30, i < 4 ? P3 : 0x2A2A30, TX, &cp12, poseCb, (void *)(intptr_t)i);
}

static void updateRescue() {
  if (tRescue.cur == 1) {
    for (int i = 0; i < 4; i++) {
      int a = Servos::angle(SV_CH[i]);
      if (a < 0) { put(svValue[i], "off"); setHp(svBar[i], 0, DIM); }
      else { putf(svValue[i], "%d\xC2\xB0", a); setHp(svBar[i], a * 100 / 180, i == 3 ? CY : RED); }
    }
    return;
  }
  hide(lblCamWait, live());
  if (visAt && millis() - visAt < 3000) {
    putf(lblBalls, "%d", max(visBalls, 0));
    if (visNear >= 0) putf(lblNear, "nearest\n%s\n%d cm", visColor, visNear);
    else put(lblNear, "nothing\nin view");
    if (*visMsg) putf(lblCState, "%s: %s", visState, visMsg);
    else put(lblCState, "GET picks up the nearest ball");
  } else {
    put(lblBalls, "-");
    put(lblNear, Comms::piAlive() ? "camera\noff?" : "no Pi");
    put(lblCState, "");
  }
  keepCam("{\"ui\":\"cam\",\"on\":1,\"view\":\"balls\"}");
}

// ================================================================== ARCADE ==
static const int REEL_W = 58, REEL_H = 76, SYMS = 6, CYCLES = 7, BULBS = 13;
static const char *SYM[SYMS] = {"7", LV_SYMBOL_BELL, LV_SYMBOL_CHARGE, LV_SYMBOL_AUDIO, LV_SYMBOL_EYE_OPEN, "$"};
static const uint32_t SYM_C[SYMS] = {0xE0162F, 0xD99A00, 0xE07800, 0x8B3FE0, 0x0098B8, 0x16994F};
static lv_obj_t *reelWin[3], *reelLbl[3][2], *lblResult, *lever, *lblSpinInfo, *bulb[BULBS], *cab;
static lv_obj_t *moodBtn[Show::MOOD_COUNT], *btnMusic, *btnDance, *lblSong;
static int reelPos[3] = {0, 1, 0}, reelTarget[3], reelsDone = 0;
static bool slotBusy = false;
static uint32_t slotResultAt = 0, winSeen = 0;

static void confetti() {
  for (int i = 0; i < 40; i++) {
    int sz = 4 + lv_rand(0, 5);
    static const uint32_t CC[] = {AM, RED, CY, 0xFF5FFF, OK, 0xC98CFF, 0xFFFFFF};
    lv_obj_t *c = box(lv_layer_top(), lv_rand(RAIL_W, TFT_W - 8), -12, sz, sz + lv_rand(0, 5), CC[lv_rand(0, 6)]);
    lv_obj_remove_flag(c, LV_OBJ_FLAG_CLICKABLE);
    lv_anim_t a;
    lv_anim_init(&a);
    lv_anim_set_var(&a, c);
    lv_anim_set_values(&a, -12 - (int)lv_rand(0, 60), TFT_H + 10);
    lv_anim_set_duration(&a, 1400 + lv_rand(0, 1600));
    lv_anim_set_delay(&a, lv_rand(0, 900));
    lv_anim_set_path_cb(&a, lv_anim_path_ease_in);
    lv_anim_set_exec_cb(&a, [](void *o, int32_t v) { lv_obj_set_y((lv_obj_t *)o, v); });
    lv_anim_set_completed_cb(&a, [](lv_anim_t *a) { lv_obj_delete_async((lv_obj_t *)a->var); });
    lv_anim_start(&a);
  }
}

static void showResult() {
  bool win = reelTarget[0] == reelTarget[1] && reelTarget[1] == reelTarget[2];
  bool two = !win && (reelTarget[0] == reelTarget[1] || reelTarget[1] == reelTarget[2] || reelTarget[0] == reelTarget[2]);
  if (win) {
    bool mega = reelTarget[0] == 0;
    lv_label_set_text(lblResult, mega ? "MEGA JACKPOT!" : "JACKPOT!");
    confetti();
    Display::Settings &S = Display::settings();
    uint8_t spins = S.spins + (mega ? 1 : 0);
    Show::jackpot(spins, S.spinPower);
    winSeen = Show::wins();
    Face::jackpot(mega);
    if (faceIdleMs()) { faceAt = millis() + 1700; faceBack = true; }      // first the reels, then the face
    if (spins && !Power::motorPowered()) lv_label_set_text(lblSpinInfo, "ARM me to see the 360s!");
    lv_anim_t a;                                          // pulsing result and cabinet
    lv_anim_init(&a);
    lv_anim_set_var(&a, lblResult);
    lv_anim_set_values(&a, 0, 255);
    lv_anim_set_duration(&a, 300);
    lv_anim_set_playback_duration(&a, 300);
    lv_anim_set_repeat_count(&a, 10);
    lv_anim_set_exec_cb(&a, [](void *o, int32_t v) {
      lv_obj_set_style_text_color((lv_obj_t *)o, lv_color_mix(col(0xFFFFFF), col(AM), v), 0);
      lv_obj_set_style_border_color(cab, lv_color_mix(col(0xFFFFFF), col(AM), v), 0);
    });
    lv_anim_start(&a);
  } else {
    lv_label_set_text(lblResult, two ? "So close!" : "Try again");
    lv_obj_set_style_text_color(lblResult, col(two ? AM : MU), 0);
    Show::lose();
  }
  slotBusy = false;
  slotResultAt = millis();
}

// A reel is a window with two labels; the "strip" position v (pixels) decides
// which two symbols are shown and where (no long list of objects in memory).
static void drawReel(int r, int32_t v) {
  int32_t pos = -v;                                   // pixels scrolled
  int first = (pos / REEL_H) % SYMS, sub = pos % REEL_H;
  for (int k = 0; k < 2; k++) {
    int s = (first + k) % SYMS;
    lv_label_set_text_static(reelLbl[r][k], SYM[s]);
    lv_obj_set_style_text_color(reelLbl[r][k], col(SYM_C[s]), 0);
    lv_obj_set_y(reelLbl[r][k], k * REEL_H - sub + (s == 0 || s == 5 ? 17 : 19));
  }
}
static void reelExec(void *o, int32_t v) {
  static int lastIdx[3] = {-1, -1, -1};
  for (int i = 0; i < 3; i++) {
    if (o != reelWin[i]) continue;
    int idx = (-v + REEL_H / 2) / REEL_H;
    if (idx != lastIdx[i]) { lastIdx[i] = idx; Show::tick(); }   // a symbol passed the pay line
    drawReel(i, v);
  }
}
static void reelDone(lv_anim_t *a) {
  for (int i = 0; i < 3; i++)
    if (a->var == reelWin[i]) { reelPos[i] = reelTarget[i]; drawReel(i, -reelPos[i] * REEL_H); }   // same symbol, first cycle
  Show::reelStop();
  if (++reelsDone == 3) showResult();
}

static void spinReels() {
  if (slotBusy || Show::spinning()) return;
  slotBusy = true;
  reelsDone = 0;
  lv_label_set_text(lblResult, "");
  lv_label_set_text(lblSpinInfo, "Good luck!");
  // decide the result first
  bool win = (int)lv_rand(1, 100) <= Display::settings().winChance;
  if (win) {
    int s = lv_rand(0, 9) < 2 ? 0 : lv_rand(1, SYMS - 1);   // "7 7 7" is the rare one
    reelTarget[0] = reelTarget[1] = reelTarget[2] = s;
  } else {
    do {
      for (int i = 0; i < 3; i++) reelTarget[i] = lv_rand(0, SYMS - 1);
      if (lv_rand(0, 9) < 4) reelTarget[1] = reelTarget[0];   // tease: two the same
    } while (reelTarget[0] == reelTarget[1] && reelTarget[1] == reelTarget[2]);
  }
  for (int i = 0; i < 3; i++) {
    lv_anim_t a;
    lv_anim_init(&a);
    lv_anim_set_var(&a, reelWin[i]);
    lv_anim_set_values(&a, -reelPos[i] * REEL_H, -((CYCLES - 1) * SYMS + reelTarget[i]) * REEL_H);
    lv_anim_set_duration(&a, 1500 + i * 650);
    lv_anim_set_path_cb(&a, lv_anim_path_ease_out);
    lv_anim_set_exec_cb(&a, reelExec);
    lv_anim_set_completed_cb(&a, reelDone);
    lv_anim_start(&a);
  }
}

static const uint32_t MOOD_C[Show::MOOD_COUNT] = {0x8B7BFF, 0xFF5F9E, 0x3FE6D4, 0xFF8A3D, 0x4FB2FF, 0xFF7FC0, 0x54E08A, 0x6F8BFF, 0xFFB81F};

static lv_obj_t *setting(lv_obj_t *p, int y, const char *name, int lo, int hi, uint8_t *target, const char *unit, uint32_t c) {
  lv_obj_t *row = plate(p, 2, y, 272, 30, P1, P3, 6);
  text(row, name, &cp12, TX, 10, 6);
  lv_obj_t *s = slider(row, 104, 10, 112, lo, hi, *target, c, nullptr, nullptr);
  lv_obj_t *v = textR(row, &cp12, CY, 222, 6, 44);
  lv_label_set_text_fmt(v, "%d%s", *target, unit);
  lv_obj_set_user_data(s, v);
  lv_obj_set_user_data(v, (void *)unit);
  lv_obj_add_event_cb(s, [](lv_event_t *e) {
    lv_obj_t *s = (lv_obj_t *)lv_event_get_target(e), *v = (lv_obj_t *)lv_obj_get_user_data(s);
    uint8_t *t = (uint8_t *)lv_event_get_user_data(e);
    *t = lv_slider_get_value(s);
    lv_label_set_text_fmt(v, "%d%s", *t, (const char *)lv_obj_get_user_data(v));
    if (t == &Display::settings().backlight) Display::setBacklight(*t);
    markSettings();
  }, LV_EVENT_VALUE_CHANGED, target);
  return row;
}

// ---- Music: the songs on the Raspberry Pi, played on the robot's speaker. The Pi sends its list and what plays, the
// screen only sends wishes back ({"ui":"mus",...}): there is one player, the same one as on the web page.
static const int SONGS = 96, ROWS = 3;
struct SongName { int8_t own; char t[42]; };         // own: 1 = one of his own songs, 0 = a built-in tune, -1 = not here yet
static SongName songs[SONGS];
static int songN = 0, songGot = 0, songRev = -1, songRevNew = -1, songNow = -1, songTop = 0;
static int muState = 0, muPos = 0, muLen = 0, muVol = 0, muFlags = 0;
static uint32_t muAt = 0, muPosAt = 0, muTouched = 0;
static char muTitle[48] = "";
static bool muNew = true;
static lv_obj_t *lblMu, *lblMuTime, *barMu, *eqMu, *btnMuPlay, *btnMuLeds, *sldMu, *lblMuVol, *rowMu[ROWS], *btnMuUp, *btnMuDn, *lblMuNone;
int musicRev() { return songRev; }                  // for the telemetry: the Pi sends the list when this isn't its own number
static bool muFresh() { return muAt && (int32_t)(millis() - muAt) < 4000; }
static bool muBusy(int ms) { return muTouched && (int32_t)(millis() - muTouched) < ms; }       // he is using the tab

void onMusic(char *s) {
  char *e, what = *s++;
  if (what == 'S') {                                // "MU S <0 stopped | 1 plays | 2 pause> <s> <length s> <volume> <1 LEDs | 2 speaker there> <number | -1> <title>"
    int st = strtol(s, &e, 10), pos = strtol(e, &e, 10), len = strtol(e, &e, 10), vol = strtol(e, &e, 10), fl = strtol(e, &e, 10), now = strtol(e, &e, 10);
    while (*e == ' ') e++;
    muNew |= now != songNow || fl != muFlags || st != muState;
    muState = st; muPos = pos; muLen = max(len, 0); muVol = constrain(vol, 0, 100); muFlags = fl; songNow = now;
    muAt = muPosAt = millis() | 1;
    if (strncmp(muTitle, e, sizeof muTitle - 1)) { strlcpy(muTitle, e, sizeof muTitle); Face::onSong(muTitle); }
  } else if (what == 'E') {                         // "MU E <list number> <songs> <i> <1 own | 0 tune> <title>"
    int rev = strtol(s, &e, 10), n = strtol(e, &e, 10), i = strtol(e, &e, 10), own = strtol(e, &e, 10);
    while (*e == ' ') e++;
    if (rev != songRevNew || n != songN) {          // a new list begins
      songRevNew = rev;
      songRev = -1;
      songN = constrain(n, 0, SONGS);
      songGot = 0;
      for (SongName &x : songs) x = {-1, ""};
    }
    if (i < 0 || i >= songN) return;
    if (songs[i].own < 0) songGot++;
    songs[i].own = own == 1;
    strlcpy(songs[i].t, e, sizeof songs[i].t);
    if (songGot == songN) songRev = rev;            // complete
    muNew = true;
  }
}
static void muSend(const char *what, int v = -1) {
  char b[72];
  int k = snprintf(b, sizeof b, "{\"ui\":\"mus\",\"do\":\"%s\"", what);
  if (v >= 0) k += snprintf(b + k, sizeof b - k, ",\"v\":%d,\"r\":%d", v, songRevNew);
  snprintf(b + k, sizeof b - k, "}");
  Comms::event(b);
  muTouched = millis() | 1;
}
static void muPage(int d) {
  int last = songN > 0 ? (songN - 1) / ROWS * ROWS : 0;
  songTop += d * ROWS;
  if (songTop > last) songTop = 0;                  // round and round
  if (songTop < 0) songTop = last;
  muTouched = millis() | 1;
  muNew = true;
}
static void eqCb(lv_event_t *e) {                   // what the song does now, 8 bands
  lv_area_t a, r;
  lv_obj_get_coords((lv_obj_t *)lv_event_get_target(e), &a);
  lv_draw_rect_dsc_t d;
  lv_draw_rect_dsc_init(&d);
  for (int i = 0; i < 8; i++) {
    int h = 2 + (int)(Beat::band(i) * 26);
    d.bg_color = Beat::live() ? lv_color_mix(col(Beat::colour(0)), col(Beat::colour(1)), i * 36) : col(DIM);
    r = {a.x1 + i * 6, a.y2 - h + 1, a.x1 + i * 6 + 3, a.y2};
    lv_draw_rect(lv_event_get_layer(e), &d, &r);
  }
}
static void buildMusic(lv_obj_t *d) {
  lv_obj_t *t = plate(d, 2, 0, 272, 42);
  lblMu = text(t, "", &cp14, TX, 10, 2);
  lv_obj_set_size(lblMu, 204, 18);
  lv_label_set_long_mode(lblMu, LV_LABEL_LONG_DOT);
  lblMuTime = text(t, "", &cp10, MU, 10, 20);
  barMu = hp(t, 10, 34, 204, 4, CY);
  eqMu = box(t, 220, 7, 46, 28, P1);
  lv_obj_add_event_cb(eqMu, eqCb, LV_EVENT_DRAW_MAIN_END, nullptr);
  button(d, LV_SYMBOL_PREV, 2, 45, 60, 30, P3, TX, &cp14, [](lv_event_t *) { muSend("prev"); });
  btnMuPlay = button(d, LV_SYMBOL_PLAY, 66, 45, 80, 30, TEAL, 0xD8FFFA, &cp14, [](lv_event_t *) { muSend("play"); });
  button(d, LV_SYMBOL_NEXT, 150, 45, 60, 30, P3, TX, &cp14, [](lv_event_t *) { muSend("next"); });
  button(d, LV_SYMBOL_STOP, 214, 45, 60, 30, RED, 0xFFFFFF, &cp14, [](lv_event_t *) { muSend("stop"); });
  lv_obj_t *v = plate(d, 2, 78, 176, 25, P1, P3, 6);
  text(v, LV_SYMBOL_VOLUME_MID, &cp14, MU, 8, 3);
  sldMu = slider(v, 32, 8, 98, 0, 100, 0, CY, [](lv_event_t *) { muTouched = millis() | 1; }, nullptr);
  for (lv_event_code_t c : {LV_EVENT_RELEASED, LV_EVENT_PRESS_LOST}) lv_obj_add_event_cb(sldMu, [](lv_event_t *) { muSend("vol", lv_slider_get_value(sldMu)); }, c, nullptr);
  lblMuVol = textR(v, &cp12, CY, 132, 4, 38);
  btnMuLeds = button(d, "LEDs", 182, 78, 92, 25, P3, TX, &cp14, [](lv_event_t *) { muSend("leds", !(muFlags & 1)); });
  for (int i = 0; i < ROWS; i++) {
    rowMu[i] = button(d, "", 2, 106 + i * 25, 230, 23, P1, TX, &cp12, [](lv_event_t *e) {
      int k = songTop + (int)(intptr_t)lv_event_get_user_data(e);
      if (k < songN) { Show::click(); muSend("song", k); }
    }, (void *)(intptr_t)i);
    lv_obj_t *l = lv_obj_get_child(rowMu[i], 0);
    lv_obj_set_size(l, 214, 16);
    lv_label_set_long_mode(l, LV_LABEL_LONG_DOT);
    lv_obj_set_style_text_align(l, LV_TEXT_ALIGN_LEFT, 0);
  }
  btnMuUp = button(d, LV_SYMBOL_UP, 236, 106, 38, 35, P3, TX, &cp14, [](lv_event_t *) { muPage(-1); });
  btnMuDn = button(d, LV_SYMBOL_DOWN, 236, 144, 38, 35, P3, TX, &cp14, [](lv_event_t *) { muPage(1); });
  lblMuNone = text(d, "", &cp12, MU, 8, 112);
  lv_obj_set_width(lblMuNone, 220);
}
static void updateMusic() {
  bool here = muFresh(), list = here && songGot > 0;
  static bool was = false;
  if (was != here) { was = here; muNew = true; }
  static bool eq = true;                            // the small bars: only drawn while something moves
  if (Beat::live() || eq) {
    eq = Beat::live();
    for (int i = 0; i < 8; i++) eq |= Beat::band(i) > .02f;           // the last bars fall down first
    lv_obj_invalidate(eqMu);
  }
  bool spk = muFlags & 2;
  if (!here) put(lblMu, Comms::piAlive() ? "The Pi has an older program" : "Waiting for the Raspberry Pi");
  else if (!spk) put(lblMu, "No speaker found");
  else put(lblMu, muState && *muTitle ? muTitle : "Pick a song");
  int pos = min(muPos + (muState == 1 ? (int)(millis() - muPosAt) / 1000 : 0), muLen);
  if (here && muState) {
    char b[16] = "";
    if (muState == 2) strcpy(b, "pause");
    else if (Beat::live()) snprintf(b, sizeof b, "%d bpm", Beat::bpm());
    putf(lblMuTime, "%d:%02d / %d:%02d   %s", pos / 60, pos % 60, muLen / 60, muLen % 60, b);
  } else put(lblMuTime, here ? "own songs first, then the tunes" : "");
  setHp(barMu, here && muState && muLen ? pos * 100 / muLen : 0, CY);
  if (here && !muBusy(1500) && !lv_slider_is_dragged(sldMu) && lv_slider_get_value(sldMu) != muVol) lv_slider_set_value(sldMu, muVol, LV_ANIM_OFF);
  if (!lv_slider_is_dragged(sldMu)) { if (here) putf(lblMuVol, "%d%%", (int)lv_slider_get_value(sldMu)); else put(lblMuVol, "--"); }
  static int nowWas = -2;
  if (nowWas != songNow) {                          // the list follows the song, but not while he is looking through it
    if (songNow >= 0 && (!muBusy(5000) || nowWas < 0)) { songTop = songNow / ROWS * ROWS; muNew = true; }
    nowWas = songNow;
  }
  hide(lblMuNone, list);
  if (!list) put(lblMuNone, here ? "The list is on its way..." : Comms::piAlive() ? "Run update_pi.bat on the laptop,\nthen the songs show up here."
                                                               : "The songs are on the Raspberry Pi.\nThey show up when it has started.");
  if (!muNew) return;
  muNew = false;
  if (songTop >= songN) songTop = 0;
  put(lv_obj_get_child(btnMuPlay, 0), here && muState == 1 ? LV_SYMBOL_PAUSE : LV_SYMBOL_PLAY);
  bool leds = here && muFlags & 1;
  setBtn(btnMuLeds, leds ? TEAL : P3, leds ? 0xD8FFFA : TX);
  put(lv_obj_get_child(btnMuLeds, 0), leds ? "LEDs on" : "LEDs");
  for (int i = 0; i < ROWS; i++) {
    int k = songTop + i;
    bool there = list && k < songN, on = there && k == songNow && muState;
    hide(rowMu[i], !there);
    if (!there) continue;
    setBtn(rowMu[i], on ? 0x0F3F3C : P1, on ? 0xBFFAF2 : songs[k].own ? TX : MU);
    putf(lv_obj_get_child(rowMu[i], 0), "%s%s", songs[k].own ? LV_SYMBOL_AUDIO "  " : "", songs[k].t);
  }
  hide(btnMuUp, !list || songN <= ROWS);
  hide(btnMuDn, !list || songN <= ROWS);
}

static lv_obj_t *lblWinSong;
static void buildArcade() {
  lv_obj_t *p = pages[P_ARCADE] = newPage();
  buildTabs(p, tArcade, "Slot", "Party", "Jackpot", "Music");
  buildMusic(tArcade.pane[3]);
  // ---- slot machine
  lv_obj_t *a = tArcade.pane[0];
  cab = plate(a, 2, 0, 218, 106, 0x4A101E, AM, 10);
  lv_obj_set_style_bg_grad_color(cab, col(0x1E070D), 0);
  lv_obj_set_style_bg_grad_dir(cab, LV_GRAD_DIR_VER, 0);
  lv_obj_set_style_border_width(cab, 2, 0);
  for (int i = 0; i < BULBS; i++) {
    bulb[i] = box(cab, 14 + i * 15, 6, 6, 6, AM);
    lv_obj_set_style_radius(bulb[i], 3, 0);
  }
  for (int r = 0; r < 3; r++) {
    lv_obj_t *w = box(cab, 14 + r * (REEL_W + 6), 19, REEL_W, REEL_H, 0xC9CED6);
    lv_obj_set_style_bg_grad_color(w, col(0xFFFFFF), 0);
    lv_obj_set_style_bg_grad_dir(w, LV_GRAD_DIR_VER, 0);
    reelWin[r] = w;
    for (int k = 0; k < 2; k++) {
      reelLbl[r][k] = text(w, "", &cp44, TX);
      lv_obj_set_width(reelLbl[r][k], REEL_W);
      lv_obj_set_style_text_align(reelLbl[r][k], LV_TEXT_ALIGN_CENTER, 0);
    }
    drawReel(r, -reelPos[r] * REEL_H);
  }
  lv_obj_t *pay = box(cab, 8, 19 + REEL_H / 2, 200, 2, RED);
  lv_obj_set_style_bg_opa(pay, LV_OPA_70, 0);
  // lever: pull it down
  plate(a, 231, 44, 34, 54, P3, EDGE, 6);
  lever = lv_slider_create(a);
  lv_obj_remove_style_all(lever);
  lv_obj_set_pos(lever, 245, 12);
  lv_obj_set_size(lever, 7, 78);
  lv_obj_set_style_bg_color(lever, col(0xC4C8D0), LV_PART_MAIN);
  lv_obj_set_style_bg_opa(lever, LV_OPA_COVER, LV_PART_MAIN);
  lv_obj_set_style_bg_color(lever, col(RED), LV_PART_KNOB);
  lv_obj_set_style_bg_opa(lever, LV_OPA_COVER, LV_PART_KNOB);
  lv_obj_set_style_radius(lever, LV_RADIUS_CIRCLE, LV_PART_KNOB);
  lv_obj_set_style_border_color(lever, col(0xFF9AAA), LV_PART_KNOB);
  lv_obj_set_style_border_width(lever, 2, LV_PART_KNOB);
  lv_obj_set_style_pad_all(lever, 8, LV_PART_KNOB);
  lv_obj_set_ext_click_area(lever, 16);
  lv_slider_set_range(lever, 0, 100);
  lv_slider_set_value(lever, 100, LV_ANIM_OFF);
  lv_obj_add_event_cb(lever, [](lv_event_t *e) {
    lv_event_code_t c = lv_event_get_code(e);
    if (c != LV_EVENT_RELEASED && c != LV_EVENT_PRESS_LOST) return;
    if (lv_slider_get_value(lever) < 35) spinReels();
    lv_slider_set_value(lever, 100, LV_ANIM_ON);
  }, LV_EVENT_ALL, nullptr);
  lblResult = text(a, "Pull the lever!", &cp18, AM, 2, 107);
  lv_obj_set_width(lblResult, 218);
  lv_obj_set_style_text_align(lblResult, LV_TEXT_ALIGN_CENTER, 0);
  lblSpinInfo = text(a, "", &cp10, MU, 2, 127);
  lv_obj_set_width(lblSpinInfo, 218);
  lv_obj_set_style_text_align(lblSpinInfo, LV_TEXT_ALIGN_CENTER, 0);
  button(a, "SPIN", 2, 141, 180, 36, AM, INK, &cp18, [](lv_event_t *) { spinReels(); });
  button(a, "End party", 186, 141, 88, 36, P3, TX, &cp14, [](lv_event_t *) { Show::stopSpin(); Show::stopParty(); Motors::stop(); });

  // ---- party
  lv_obj_t *b = tArcade.pane[1];
  for (int i = 0; i < Show::MOOD_COUNT; i++) {
    moodBtn[i] = button(b, Show::moodName((Show::Mood)i), 2 + (i % 3) * 91, (i / 3) * 35, 89, 32, P2, MOOD_C[i], &cp14, [](lv_event_t *e) {
      Show::Mood m = (Show::Mood)(intptr_t)lv_event_get_user_data(e);
      if (Show::partyOn() && Show::mood() == m) Show::stopParty();
      else Show::setMood(m);
    }, (void *)(intptr_t)i);
  }
  lv_obj_t *s = button(b, "", 2, 107, 272, 30, P1, CY, &cp14, [](lv_event_t *) { Show::click(); Show::nextSong(); });
  lblSong = lv_obj_get_child(s, 0);
  btnMusic = button(b, "Music", 2, 142, 72, 34, P3, TX, &cp14, [](lv_event_t *) {
    bool on = !Show::music();
    Show::setMusic(on);
    Display::settings().music = on;
    markSettings();
  });
  btnDance = button(b, "Dance", 78, 142, 72, 34, P3, TX, &cp14, [](lv_event_t *) { Show::setDance(!Show::dance()); });
  button(b, LV_SYMBOL_STOP " End party", 154, 142, 120, 34, RED, 0xFFFFFF, &cp14, [](lv_event_t *) { Show::stopParty(); });

  // ---- jackpot settings
  lv_obj_t *c = tArcade.pane[2];
  Display::Settings &S = Display::settings();
  setting(c, 0, "Win chance", 5, 100, &S.winChance, "%", AM);
  setting(c, 33, "360s on a win", 0, 5, &S.spins, "x", AM);
  setting(c, 66, "Spin power", 30, 90, &S.spinPower, "%", RED);
  lv_obj_t *w = button(c, "", 2, 101, 272, 32, P1, CY, &cp14, [](lv_event_t *) {
    Show::click();
    Show::setJackpotSong(Show::jackpotSong() + 1 >= Show::songCount() ? 0 : Show::jackpotSong() + 1);
  });
  lblWinSong = lv_obj_get_child(w, 0);
  text(c, "Three 7s give one 360 extra.\nThe robot spins only when it is armed.", &cp12, MU, 6, 140);
}

static void updateArcade() {
  if (tArcade.cur == 3) { updateMusic(); return; }
  if (tArcade.cur == 0) {
    uint32_t t = millis() / (slotBusy || Show::partyOn() ? 110 : 420);
    for (int i = 0; i < BULBS; i++) lv_obj_set_style_bg_color(bulb[i], col((i + t) % 3 == 0 ? (Show::partyOn() ? 0xFFF3C4 : AM) : 0x5A3410), 0);
    if (Show::spinning()) putf(lblSpinInfo, "360 number %d of %d", Show::spinsDone() + 1, Show::spinsTotal());
    else if (slotResultAt && millis() - slotResultAt > 2500 && !slotBusy && !Show::partyOn() && *lv_label_get_text(lblResult)) {
      slotResultAt = 0;
      lv_label_set_text(lblResult, "Pull the lever!");
      lv_obj_set_style_text_color(lblResult, col(AM), 0);
      lv_label_set_text(lblSpinInfo, "");
    }
    return;
  }
  for (int i = 0; i < Show::MOOD_COUNT; i++) {
    bool on = Show::partyOn() && Show::mood() == i;
    static int8_t was[Show::MOOD_COUNT];
    if (was[i] != on + 1) { was[i] = on + 1; setBtn(moodBtn[i], on ? MOOD_C[i] : P2, on ? DARK : MOOD_C[i]); }
  }
  const char *np = Show::nowPlaying();
  if (Show::song() >= 0) putf(lblSong, LV_SYMBOL_AUDIO "  %s  " LV_SYMBOL_RIGHT, Show::songName(Show::song()));
  else if (Show::partyOn() && *np) putf(lblSong, LV_SYMBOL_AUDIO "  auto: %s  " LV_SYMBOL_RIGHT, np);
  else put(lblSong, LV_SYMBOL_AUDIO "  Song: auto  " LV_SYMBOL_RIGHT);
  putf(lblWinSong, LV_SYMBOL_AUDIO "  Win song: %s  " LV_SYMBOL_RIGHT, Show::songName(Show::jackpotSong()));
  setBtn(btnMusic, Show::music() ? TEAL : P3, Show::music() ? 0xD8FFFA : TX);
  setBtn(btnDance, Show::dance() ? TEAL : P3, Show::dance() ? 0xD8FFFA : TX);
}

// ================================================================ WORKSHOP ==
static lv_obj_t *btnFace, *lblStm, *lblPiV, *lblNets, *ledBtn[Leds::MODE_COUNT], *sledDot[6], *sledTxt[6], *lblBri;
static const char *LED_NAME[Leds::MODE_COUNT] = {"off", "solid", "breathe", "rainbow", "chase", "police", "scanner",
                                                 "confetti", "strobe", "fire", "ocean", "heart", "disco", "sparkle"};
static const uint32_t SWATCH[8] = {0xFF0000, 0xFF5000, 0xFFD000, 0x00FF40, 0x00C8FF, 0x2040FF, 0xC000FF, 0xFFFFFF};

static void buildShop() {
  lv_obj_t *p = pages[P_SHOP] = newPage();
  buildTabs(p, tShop, "Status", "Lights", "Screen");
  lv_obj_t *a = tShop.pane[0];
  lv_obj_t *l = plate(a, 2, 0, 135, 124), *r = plate(a, 139, 0, 135, 124);
  text(l, "STM32", &cp14, TX, 10, 3);
  text(l, "Temperature\nFirmware\nUp\nI2C errors\nI2C repaired\nBad lines\n5 V from", &cp10, MU, 7, 22);
  lblStm = textR(l, &cp10, CY, 62, 22, 66);
  text(r, "Raspberry Pi 5", &cp14, TX, 10, 3);
  text(r, "CPU\nTemperature\nMemory\nFan\nSupply\nYaw\nTrack min", &cp10, MU, 7, 22);
  lblPiV = textR(r, &cp10, CY, 62, 22, 66);
  for (lv_obj_t *o : {lblStm, lblPiV}) lv_obj_set_style_text_line_space(o, 1, 0);
  lv_obj_t *n = plate(a, 2, 127, 186, 50);
  lblNets = text(n, "", &cp10, TX, 8, 4);
  lv_obj_set_size(lblNets, 174, 44);
  lv_label_set_long_mode(lblNets, LV_LABEL_LONG_CLIP);
  button(a, "Zero yaw\nkeep still", 191, 127, 83, 50, P3, TX, &cp12, [](lv_event_t *) { Imu::zero(); say("Yaw is zero"); });

  lv_obj_t *b = tShop.pane[1];
  for (int i = 0; i < Leds::MODE_COUNT; i++)
    ledBtn[i] = button(b, LED_NAME[i], 2 + (i % 5) * 54 + (i % 5 ? 1 : 0), (i / 5) * 25, 53, 23, P2, TX, &cp10, [](lv_event_t *e) {
      Show::click();
      Show::stopParty();
      Leds::setMode((Leds::Mode)(intptr_t)lv_event_get_user_data(e));
    }, (void *)(intptr_t)i);
  for (int i = 0; i < 8; i++)
    button(b, "", 2 + i * 34, 78, 32, 24, SWATCH[i], TX, &cp10, [](lv_event_t *e) {
      uint32_t c = SWATCH[(intptr_t)lv_event_get_user_data(e)];
      Show::stopParty();
      Leds::setColor(c >> 16, c >> 8 & 255, c & 255);
      if (Leds::mode() == Leds::OFF || Leds::mode() == Leds::RAINBOW) Leds::setMode(Leds::SOLID);
    }, (void *)(intptr_t)i);
  text(b, "Brightness", &cp12, TX, 6, 107);
  slider(b, 82, 111, 142, 0, 255, Leds::brightness(), AM, [](lv_event_t *e) { Leds::setBrightness(lv_slider_get_value((lv_obj_t *)lv_event_get_target(e))); }, nullptr);
  lblBri = textR(b, &cp12, CY, 232, 107, 40);
  static const char *SL[6] = {"RUN", "PI", "LINE", "VICT", "ERR", "BAT"};
  for (int i = 0; i < 6; i++) {                            // status LEDs: tap = auto, on, off
    lv_obj_t *t = button(b, SL[i], 2 + i * 38, 130, 36, 47, P2, TX, &cp10, [](lv_event_t *e) {
      uint8_t i = (intptr_t)lv_event_get_user_data(e);
      Show::click();
      if (!Leds::sledManual(i)) Leds::sledSet(i, true);
      else if (Leds::sledBits() >> i & 1) Leds::sledSet(i, false);
      else Leds::sledAuto(i);
    }, (void *)(intptr_t)i);
    lv_obj_align(lv_obj_get_child(t, 0), LV_ALIGN_TOP_MID, 0, 17);
    sledDot[i] = box(t, 13, 5, 10, 10, DARK);
    lv_obj_set_style_radius(sledDot[i], 5, 0);
    sledTxt[i] = text(t, "auto", &cp10, MU);
    lv_obj_align(sledTxt[i], LV_ALIGN_BOTTOM_MID, 0, -3);
  }
  button(b, "Beep", 231, 130, 43, 47, P3, TX, &cp12, [](lv_event_t *) { Leds::beep(2000, 150); });

  lv_obj_t *c = tShop.pane[2];
  Display::Settings &S = Display::settings();
  setting(c, 0, "Brightness", 10, 255, &S.backlight, "", AM);
  button(c, "Turn the screen 180\xC2\xB0", 2, 35, 272, 36, P3, TX, &cp14, [](lv_event_t *) {
    Display::Settings &S = Display::settings();
    S.flip = !S.flip;
    Display::setFlip(S.flip);
    lv_obj_invalidate(lv_screen_active());
    markSettings();
  });
  button(c, "Calibrate the touch", 2, 75, 272, 36, P3, TX, &cp14, [](lv_event_t *) { calRequest = true; });
  btnFace = button(c, "", 2, 115, 178, 34, P3, TX, &cp14, [](lv_event_t *) {       // when the face comes by itself
    static const uint8_t V[] = {2, 6, 12, 24, 60, 255};       // x 5 s
    uint8_t &v = Display::settings().pad[1], k = 0, now = v ? v : 6;
    Show::click();
    while (k < sizeof(V) && V[k] != now) k++;
    v = V[(k + 1) % sizeof(V)];
    markSettings();
  });
  button(c, "Show it", 184, 115, 90, 34, TEAL, 0xD8FFFA, &cp14, [](lv_event_t *) { Show::click(); faceAt = millis() + 250; });
  text(c, "Face: tap it 3 times to get back here", &cp10, MU, 6, 152);
  text(c, "HTFMORT screen 2.7", &cp10, MU, 6, 165);
}

static void updateShop() {
  if (tShop.cur == 0) {
    uint32_t s = millis() / 1000;
    int tc = Comms::chipTemp10();
    putf(lblStm, "%d.%d\xC2\xB0" "C\n" FW_VERSION "\n%lu:%02lu:%02lu\n%lu / %lu\n%lu / %lu\n%lu\n%s", tc / 10, abs(tc % 10),
         (unsigned long)(s / 3600), (unsigned long)(s / 60 % 60), (unsigned long)(s % 60), (unsigned long)Bus::err1, (unsigned long)Bus::err2,
         (unsigned long)Bus::recov1, (unsigned long)Bus::recov2, (unsigned long)Comms::crcErrors(), Power::onBuck() ? "buck" : "USB-C");
    char pi[90] = "--\n--\n--\n--\n--";
    if (piFresh()) {
      char fan[16] = "--";
      if (piFan >= 0) snprintf(fan, sizeof fan, "%d rpm", piFan);
      snprintf(pi, sizeof pi, "%d%%\n%d.%d\xC2\xB0" "C\n%d.%d/%d GB\n%s\n%s", max(piCpu, 0), piT10 / 10, piT10 % 10, piMem / 1024, piMem % 1024 * 10 / 1024,
               (piMemTot + 512) / 1024, fan, piLow < 0 ? "--" : piLow ? "TOO LOW" : "ok");
    }
    char yaw[12] = "no gyro";
    if (Imu::present()) snprintf(yaw, sizeof yaw, "%d\xC2\xB0", (int)lroundf(Imu::yaw()));
    putf(lblPiV, "%s\n%s\n%d%%", pi, yaw, Motors::trackMin());
    char t[200] = "Web page\n";
    if (!netFresh() || !netN) strlcat(t, Comms::piAlive() ? "no network (no WiFi, no cable)" : "waiting for the Pi", sizeof t);
    for (int i = 0; netFresh() && i < netN && i < 2; i++) {
      const NetAddr &a = netAddr[i];
      char l[72];
      snprintf(l, sizeof l, "%s%s:8080  %.14s", i ? "\n" : "", a.ip, !strcmp(a.kind, "eth") ? "cable" : a.name);
      strlcat(t, l, sizeof t);
    }
    put(lblNets, t);
  } else if (tShop.cur == 1) {
    static int was = -1;
    if (was != Leds::mode()) {
      was = Leds::mode();
      for (int i = 0; i < Leds::MODE_COUNT; i++) setBtn(ledBtn[i], i == was ? CY : P2, i == was ? 0x04201D : TX);
    }
    putf(lblBri, "%d", Leds::brightness());
    static const uint32_t ON[6] = {0x54E08A, 0x4FA3FF, 0xFFD21F, 0xFF5F9E, 0xFF4040, 0xFF8A1F};
    for (int i = 0; i < 6; i++) {
      bool on = Leds::sledBits() >> i & 1;
      lv_obj_set_style_bg_color(sledDot[i], col(on ? ON[i] : DARK), 0);
      put(sledTxt[i], Leds::sledManual(i) ? (on ? "on" : "off") : "auto");
    }
  } else {
    uint32_t s = faceIdleMs() / 1000;
    lv_obj_t *l = lv_obj_get_child(btnFace, 0);
    if (!s) put(l, "Face: never by itself");
    else if (s < 60) putf(l, "Face after %lu s", (unsigned long)s);
    else putf(l, "Face after %lu min", (unsigned long)(s / 60));
  }
}

// ============================================================ PAGE SWITCH ==
static void showPage(Page p) {
  static bool first = true;
  if ((page == P_RESCUE || page == P_LINE) && p != page) Comms::event("{\"ui\":\"cam\",\"on\":0}");
  bool change = p != page || first;
  for (int i = 0; i < P_COUNT; i++) {
    hide(pages[i], i != p);
    lv_obj_t *b = railBtn[i], *ic = lv_obj_get_child(b, 0), *l = lv_obj_get_child(b, 1);
    if (i == p) lv_obj_add_state(b, LV_STATE_CHECKED);
    else lv_obj_remove_state(b, LV_STATE_CHECKED);
    lv_obj_set_style_image_recolor(ic, col(i == p ? 0xFFFFFF : MU), 0);
    lv_obj_set_style_image_recolor_opa(ic, LV_OPA_COVER, 0);
    lv_obj_set_style_text_color(l, col(i == p ? 0xFFFFFF : MU), 0);
  }
  page = p;
  if (!change) return;
  jpgReady = false;
  frameId = -1;
  lastFrameAt = 0;
  camKeepAlive = 0;
  if (p == P_ROBOT) drawRobot();                          // the pages share the picture buffer
  if (p == P_LINE) { drawMapRobot(true); lv_obj_invalidate(cvMap); }
  if (p == P_RESCUE && !Face::on()) memset(camBuf, 0, sizeof camBuf);
  evNew = true;
  if (first) { first = false; return; }
  lv_anim_t a;                                            // the page slides in
  lv_anim_init(&a);
  lv_anim_set_var(&a, pages[p]);
  lv_anim_set_values(&a, RAIL_W + 46, RAIL_W);
  lv_anim_set_duration(&a, 170);
  lv_anim_set_path_cb(&a, lv_anim_path_ease_out);
  lv_anim_set_exec_cb(&a, [](void *o, int32_t v) { lv_obj_set_x((lv_obj_t *)o, v); });
  lv_anim_start(&a);
}

// ============================================================ START SCREEN ==
// Ticks off what really answered; closes by itself, or with a tap.
static lv_obj_t *splash = nullptr, *spV[5];
static uint32_t splashAt = 0;
static void buildSplash() {
  splash = box(lv_layer_top(), 0, 0, TFT_W, TFT_H, BG);
  lv_obj_add_flag(splash, LV_OBJ_FLAG_CLICKABLE);
  lv_obj_add_event_cb(splash, [](lv_event_t *) { splashAt = millis() - 60000; }, LV_EVENT_PRESSED, nullptr);
  lv_obj_t *n = box(splash, 60, 42, 220, 36, BG);
  box(n, 0, 2, 8, 30, RED);
  text(n, "HTFMORT", &cp44, TX, 18, -8);
  lv_obj_set_height(n, 42);
  static const char *K[5] = {"Servo driver", "Gyro", "Motor meter", "Servo meter", "Raspberry Pi"};
  for (int i = 0; i < 5; i++) {
    box(splash, 60, 118 + i * 20, 200, 1, P3);
    text(splash, K[i], &cp14, MU, 60, 99 + i * 20);
    spV[i] = textR(splash, &cp14, DIM, 160, 99 + i * 20, 100);
    lv_label_set_text(spV[i], "...");
  }
  lv_anim_t a;
  lv_anim_init(&a);
  lv_anim_set_var(&a, n);
  lv_anim_set_values(&a, -220, 60);
  lv_anim_set_duration(&a, 260);
  lv_anim_set_path_cb(&a, lv_anim_path_overshoot);
  lv_anim_set_exec_cb(&a, [](void *o, int32_t v) { lv_obj_set_x((lv_obj_t *)o, v); });
  lv_anim_start(&a);
  splashAt = millis();
}
static void updateSplash() {
  if (!splash) return;
  uint32_t t = millis() - splashAt;
  bool ok[5] = {Servos::present(), Imu::present(), Power::motor().present, Power::servo().present, Comms::piAlive()};
  for (int i = 0; i < 5; i++) {
    if (t < 300u + i * 180) break;
    if (!ok[i] && i == 4 && t < 2600) { put(spV[i], "starting"); continue; }     // the Pi needs longer to boot
    put(spV[i], ok[i] ? "ready" : i == 4 ? "still starting" : "MISSING");
    lv_obj_set_style_text_color(spV[i], col(ok[i] ? CY : i == 4 ? AM : RED), 0);
  }
  if (t > (ok[4] ? 1900 : 3200)) { lv_obj_delete(splash); splash = nullptr; }
}

// =================================================================== FACE ==
// LVGL keeps running below the face (log, charts, timers), it just doesn't draw.
static void faceShow() {
  faceAt = 0;
  if (Face::on() || calibrating) return;
  if (splash) { lv_obj_delete(splash); splash = nullptr; }
  if (page == P_RESCUE || page == P_LINE) Comms::event("{\"ui\":\"cam\",\"on\":0}");
  lv_refr_now(disp);                                      // nothing half drawn may come after the face
  lv_display_enable_invalidation(disp, false);
  jpgReady = false;
  frameId = -1;
  Stage::lend(camBuf, jpg, sizeof jpg, jwork, sizeof jwork);
  Face::show();
}
static void faceHide() {
  if (!Face::on()) return;
  Face::hide();
  Stage::lend(nullptr, nullptr, 0, nullptr, 0);           // and the page gets its picture back
  if (page == P_ROBOT) drawRobot();
  else if (page == P_LINE) drawMapRobot(true);
  else if (page == P_RESCUE) memset(camBuf, 0, sizeof camBuf);
  faceAt = 0;
  faceBack = false;
  swallow = true;
  touchedAt = millis();
  lv_display_enable_invalidation(disp, true);
  if (page == P_RESCUE || page == P_LINE) { jpgReady = false; lastFrameAt = 0; camKeepAlive = 0; }
  evNew = true;
  lv_obj_invalidate(lv_screen_active());
  lv_obj_invalidate(lv_layer_top());
}
// Older Pi software sends no FC lines: the run state from the VIS lines is better than nothing
static void oldPi() {
  static uint32_t at = 0;
  static bool was = false;
  char st[20], b[30];
  if (Face::piTalks() || millis() - at < 500) return;
  at = millis();
  bool run = runActive(st, sizeof st), l = strstr(visMsg, "left"), r = strstr(visMsg, "right");
  if (!run && !was) return;
  if (!run) strcpy(b, strstr(visMsg, "finished") || strstr(visMsg, "goal") ? "finish" : strstr(visMsg, "lost") ? "lost" : "stop");
  else if (!strncmp(st, "start", 5)) strcpy(b, "start");
  else if (!strcmp(st, "intersection")) sprintf(b, "green %d", l ? -1 : r ? 1 : 2);
  else if (!strcmp(st, "corner")) sprintf(b, "corner %d", l ? -90 : 90);
  else if (!strcmp(st, "obstacle")) sprintf(b, "obstacle %d", l ? -1 : 1);
  else if (!strcmp(st, "gap") || !strcmp(st, "search") || !strcmp(st, "goal") || !strcmp(st, "evac")) strcpy(b, st);
  else strcpy(b, "follow");
  was = run;
  Face::onPi(b, true);
}
static void planFace() {                                  // every 150 ms: is it time for the face?
  oldPi();
  uint32_t now = millis(), idle = faceIdleMs();
  if (Show::wins() != winSeen) {                          // a jackpot from the web page
    winSeen = Show::wins();
    Face::jackpot(false);
    if (idle && !Face::on()) faceAt = now + 1;
  }
  static uint32_t partyAt = 0;                            // dancing: 4 s after the last touch
  static bool partyWas = false;
  bool party = Show::partyOn();
  if (party && !partyWas) partyAt = now;
  partyWas = party;
  static uint32_t songSeen = 0;                           // a song on the speaker: once per song, 6 s after the last touch
  static bool closed = false;                             // closed by hand: stays closed until the music is over
  if (!Beat::live()) { closed = false; songSeen = 0; }
  static bool faceWas = false;
  if (faceWas && !Face::on() && Beat::live()) closed = true;
  faceWas = Face::on();
  if (Face::on()) {
    songSeen = Beat::started();
    if (faceBack && Face::jackpotOver()) { faceBack = false; faceHide(); }        // the reels are waiting
    if (calRequest) faceHide();
    return;
  }
  if (calibrating || splash || !idle) { touchedAt = calibrating || splash ? now : touchedAt; }
  if (!idle) return;
  uint32_t quiet = now - touchedAt;
  if (!faceAt && quiet > idle && !splash && !calibrating && !slotBusy) faceAt = now + 1;
  if (!faceAt && party && !slotBusy && quiet > 4000 && now - partyAt < 9000) faceAt = now + 1;
  if (!faceAt && Beat::live() && !closed && songSeen != Beat::started() && !splash && !calibrating && !slotBusy && quiet > 6000) faceAt = now + 1;
}

// =============================================================== PERIODIC ==
static void periodic(lv_timer_t *) {
  updateSplash();
  updateHud();
  updateRun();
  watch();
  planFace();
  if (!Face::on()) switch (page) {
    case P_ROBOT: updateRobot(); break;
    case P_LINE: updateLine(); break;
    case P_MON: updateMon(); break;
    case P_RESCUE: updateRescue(); break;
    case P_ARCADE: updateArcade(); break;
    case P_SHOP: updateShop(); break;
    default: break;
  }
  // a ball picked up (or not): the Pi's collect state
  static char lastV[24] = "";
  if (strcmp(lastV, visState)) {
    if (*lastV && !strcmp(visState, "done")) { showBanner("Ball collected", visMsg, 0x0C6B62); logEv(OK, "Ball collected"); }
    if (*lastV && !strcmp(visState, "failed")) { showBanner("Not collected", visMsg, 0xB3122F); logEv(AM, "Not collected: %s", visMsg); }
    strcpy(lastV, visState);
  }
  if (toastAt && millis() - toastAt > 1900) { toastAt = 0; hide(toast, true); }
  if (banner && bannerAt && millis() - bannerAt > 1300) { bannerAt = 0; banAnim(62, 2, true); banner = nullptr; }
}

// ============================================================ CALIBRATION ==
static void calibrate() {
  calibrating = true;
  lv_obj_t *ov = box(lv_layer_top(), 0, 0, TFT_W, TFT_H, 0x000000);
  lv_obj_t *msg = text(ov, "Touch the centre of the cross\n(use a stylus or a fingernail)", &cp14, TX);
  lv_obj_set_style_text_align(msg, LV_TEXT_ALIGN_CENTER, 0);
  lv_obj_align(msg, LV_ALIGN_CENTER, 0, 0);
  lv_obj_t *cross = text(ov, LV_SYMBOL_PLUS, &lv_font_montserrat_28, AM);
  // live touch readings: show what the touch chip says, to find a wiring fault
  lv_obj_t *diag = text(ov, "", &cp12, MU);
  lv_obj_align(diag, LV_ALIGN_BOTTOM_MID, 0, -4);
  uint32_t diagAt = 0;
  auto showDiag = [&]() {
    if (millis() - diagAt < 120) return;
    diagAt = millis();
    bool pen, seen;
    int z;
    int16_t ra_, rb_;
    Display::touchProbe(pen, z, ra_, rb_, seen);
    lv_label_set_text_fmt(diag, "pen %s%s   pressure %d%s   x %d   y %d", pen ? "DOWN" : "up",
                          seen ? "" : " (never)", z, z >= TOUCH_Z_MIN ? " PRESSED" : "", ra_, rb_);
  };
  static const int16_t SX[3] = {40, 280, 160}, SY[3] = {40, 120, 200};
  int16_t ra[3], rb[3];
  bool skipped = false;                     // nobody tapped (or the touch is stuck): give up
  bool ok = false;
  for (int attempt = 0; attempt < 3 && !ok && !skipped; attempt++) {
  if (attempt) lv_label_set_text(msg, "Again, please: press the centre\nof the cross and hold it a moment");
  for (int k = 0; k < 3 && !skipped; k++) {
    lv_obj_set_pos(cross, SX[k] - 11, SY[k] - 15);
    int16_t a, b;
    // wait for release, then for a steady press
    uint32_t t0 = millis();
    for (uint32_t t = millis(); millis() - t < 300 || Display::touchRaw(a, b);) {
      if (idleFn) idleFn();
      showDiag();
      lv_timer_handler();
      if (Display::touchRaw(a, b)) t = millis();
      if (millis() - t0 > CAL_TIMEOUT_MS) { skipped = true; break; }
      delay(5);
    }
    long sa = 0, sb = 0;
    int n = 0, miss = 0;
    t0 = millis();
    while (!skipped && n < 8) {
      if (idleFn) idleFn();
      showDiag();
      lv_timer_handler();
      if (Display::touchRaw(a, b)) { sa += a; sb += b; n++; miss = 0; t0 = millis(); }
      else if (++miss >= 4) { sa = sb = 0; n = 0; }    // a few flickers of a light press are fine
      if (millis() - t0 > CAL_TIMEOUT_MS) skipped = true;
      delay(8);
    }
    if (skipped) break;
    ra[k] = sa / n;
    rb[k] = sb / n;
    Leds::beep(2400, 50);
  }
  if (!skipped) ok = Display::setCalibration(SX, SY, ra, rb);
  }
  if (skipped) {
    lv_label_set_text(msg, LV_SYMBOL_WARNING " No touch: calibration skipped\nTools > Screen");
  } else if (ok) {
    Display::saveSettings();
    lv_label_set_text(msg, LV_SYMBOL_OK " Calibrated");
  } else {
    lv_label_set_text(msg, LV_SYMBOL_WARNING " Calibration failed, try again\nfrom Tools > Screen");
  }
  lv_obj_add_flag(cross, LV_OBJ_FLAG_HIDDEN);
  for (uint32_t t = millis(); millis() - t < 900;) { if (idleFn) idleFn(); lv_timer_handler(); delay(5); }
  lv_obj_delete(ov);
  calibrating = false;
}

// ================================================================= PUBLIC ==
void begin(void (*idle)()) {
  idleFn = idle;
  lv_init();
  lv_tick_set_cb(tickCb);
  disp = lv_display_create(TFT_W, TFT_H);
  lv_display_set_flush_cb(disp, flushCb);
  lv_display_set_buffers(disp, dbuf1, dbuf2, sizeof(dbuf1), LV_DISPLAY_RENDER_MODE_PARTIAL);
  indev = lv_indev_create();
  lv_indev_set_type(indev, LV_INDEV_TYPE_POINTER);
  lv_indev_set_read_cb(indev, readCb);

  lv_obj_t *scr = lv_screen_active();
  lv_obj_set_style_bg_color(scr, col(BG), 0);
  lv_obj_set_style_bg_opa(scr, LV_OPA_COVER, 0);
  lv_obj_remove_flag(scr, LV_OBJ_FLAG_SCROLLABLE);
  buildRobot();
  buildLine();
  buildMon();
  buildRescue();
  buildArcade();
  buildShop();
  buildRail(scr);
  buildHud(scr);
  toast = box(lv_layer_top(), RAIL_W + 6, TFT_H - 34, PAGE_W - 12, 28, TEAL);
  lv_obj_remove_flag(toast, LV_OBJ_FLAG_CLICKABLE);
  lv_obj_center(text(toast, "", &cp12, 0xFFFFFF));
  hide(toast, true);
  Show::setMusic(Display::settings().music);
  logEv(MU, "Started");
  showPage(P_ROBOT);
  if (!Display::settings().calOk) calRequest = true;      // first start: calibrate the touch
  else buildSplash();
  periodic(nullptr);
  lv_timer_create(periodic, 150, nullptr);
  lv_timer_create(turnTimer, 130, nullptr);
  lv_timer_create(sampleTimer, 1000, nullptr);
  lv_timer_handler();
}

void requestCalibration() { calRequest = true; }

void onFace(char *s) {                                      // FC FB FS FM FK FV FP FY FZ FI FH FG FX FL FW FA lines from the Pi
  char k = s[1];
  s += 2;
  if (k == 'C') Face::onPi(s);
  else if (k == 'B') Face::onBall(s);
  else if (k == 'S') Face::onBeat(s);
  else if (k == 'M' || k == 'K' || k == 'V') Beat::onLine(k, s);              // the song: dance and colours, beats, loudness
  else if (k == 'P' || k == 'Y' || k == 'Z' || k == 'I' || k == 'J') Stage::onLine(k, s);  // the song show: scenes, lyrics, video
  else if (k == 'H') Face::onHello();
  else if (k == 'G') Face::onGaze(s);
  else if (k == 'X') Face::onShow(s);
  else if (k == 'L') Face::onLight(s);
  else if (k == 'A') Face::onAct(s);
  else if (k == 'W' && !Face::on() && faceIdleMs() && !splash && !calibrating && !slotBusy && millis() - touchedAt > 8000) faceAt = millis() + 1;   // somebody plays with the face on the web page
}
void faceOops(const char *t) { Face::oops(t); }

void loop() {
  uint32_t now = millis();
  if (calRequest) { faceHide(); calRequest = false; calibrate(); touchedAt = millis(); }
  if (faceAt && (int32_t)(now - faceAt) >= 0) faceShow();
  if (Face::on()) {
    static uint32_t touchT = 0;
    jpgReady = false;
    if (now - touchT >= 15) {
      touchT = now;
      int16_t x = 0, y = 0;
      bool d = Display::touched(x, y);
      if (Face::touch(d, x, y)) faceHide();
    }
    Face::loop(dbuf1, sizeof dbuf1);                       // LVGL's drawing memory is free now
  } else if (jpgReady) decodeFrame();
  catchPeaks();
  if (now - lastLv >= (Face::on() ? 25u : 5u)) {
    lastLv = now;
    lv_timer_handler();
  }
  if (settingsDirty && now - settingsChangedAt > 2000) {
    settingsDirty = false;
    Display::saveSettings();
  }
}

}  // namespace Ui
