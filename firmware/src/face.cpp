// ============================================================================
//  HTFMORT: the robot's face (320 x 240)
//
//  Three layers:
//   1. BRAIN    what is going on (run decisions from the Pi, motors, gyro, music, touch, idle)
//               -> an expression = target values for eyes, lids, pupils, brows, mouth
//               It has a mood (joy) that remembers for a minute or two what happened, gets tired, talks with
//               its mouth, and reacts to what the camera sees (see.py on the Pi: FG, FX and FL lines).
//   2. SPRINGS  every value moves to its target like on a spring, so nothing ever jumps
//   3. PAINTER  shapes from distance formulas (smooth edges), painted in tiles of 16 x 8 pixels.
//               Only tiles that changed are sent, a few milliseconds per call.
// ============================================================================
#include "beat.h"
#include "face.h"
#include <lvgl.h>
#include "comms.h"
#include "config.h"
#include "display.h"
#include "imu.h"
#include "leds.h"
#include "motors.h"
#include "poses.h"
#include "power.h"
#include "servomap.h"
#include "servos.h"
#include "show.h"
#include "stage.h"
#include "turn.h"
#include "ui_art.h"
#include "ui_config.h"

namespace Face {

// ------------------------------------------------------------------ tools ---
struct Col { float r, g, b; };
static constexpr Col hex(uint32_t c) { return {float(c >> 16 & 255), float(c >> 8 & 255), float(c & 255)}; }
static inline float clamp01(float v) { return v < 0 ? 0 : v > 1 ? 1 : v; }
static inline float clampf(float v, float a, float b) { return v < a ? a : v > b ? b : v; }
static inline float lerp(float a, float b, float t) { return a + (b - a) * t; }
static inline Col mix(const Col &a, const Col &b, float t) { return {lerp(a.r, b.r, t), lerp(a.g, b.g, t), lerp(a.b, b.b, t)}; }
static inline float ease(float t) { t = clamp01(t); return t * t * (3 - 2 * t); }
static uint32_t rnd = 0x9E3779B9;
static uint32_t rand32() { rnd ^= rnd << 13; rnd ^= rnd >> 17; rnd ^= rnd << 5; return rnd; }
static float rf(float a, float b) { return a + (b - a) * (rand32() & 0xFFFF) / 65535.0f; }
static int ri(int a, int b) { return a + rand32() % (b - a + 1); }

// same colours as the menu and the web page
static const Col CYAN = hex(0x3FE6D4), AMBER = hex(0xFFB81F), RED = hex(0xFF2B4E), GREEN = hex(0x54E08A), PINK = hex(0xFF6FA8),
                 GOLD = hex(0xFFD23A), BLUE = hex(0x5AA9FF), VIOLET = hex(0x9D7BFF), ORANGE = hex(0xFF8A3D), WHITE = hex(0xFFFFFF),
                 INK = hex(0x0B0407), BACK = hex(0x0B0407), GREY = hex(0x8A8F98);

// ================================================================= PAINTER ==
static const int TW = 16, TH = 8, TX = TFT_W / TW, TY = TFT_H / TH;      // 20 x 30 tiles
static uint32_t tileSum[TY][TX];          // checksum of what the screen shows
static uint32_t dirty[TY];                // one bit per tile
static float R[TFT_W], G[TFT_W], B[TFT_W];
static float bgX[TFT_W];

static inline void blend(int x, const Col &c, float a) {
  R[x] += (c.r - R[x]) * a;
  G[x] += (c.g - G[x]) * a;
  B[x] += (c.b - B[x]) * a;
}
static inline void add(int x, const Col &c, float a) { R[x] += c.r * a; G[x] += c.g * a; B[x] += c.b * a; }

enum Shape : uint8_t { BOX, HEART, STAR, CROSS, SPIRAL, ARC_UP, ARC_DOWN, SQUEEZE, GLYPH };
struct EyeD {
  float cx, cy, w, h, r, c, s;            // place, size, corner radius, tilt (cos, sin)
  float lt, la, lb, lc;                   // lids: top, slope of the top, bottom, bulge of the bottom
  float px, py, pr;                       // pupil
  float glow, phase, flip;
  Col top, bot;
  Shape shape;
  char glyph, glyph2;
  int x0, y0, x1, y1;
};

// ---- letters: the menu's fonts, read directly
struct Glyph { const uint8_t *bits; int w, h, ox, oy, adv; };
static bool glyphOf(const lv_font_t *f, char ch, char next, Glyph &g) {
  lv_font_glyph_dsc_t d;
  if (!lv_font_get_glyph_dsc(f, &d, (uint8_t)ch, (uint8_t)next)) return false;
  const lv_font_t *rf = d.resolved_font ? d.resolved_font : f;
  const lv_font_fmt_txt_dsc_t *fd = (const lv_font_fmt_txt_dsc_t *)rf->dsc;
  if (rf != f || fd->bpp != 4) { g.bits = nullptr; g.w = g.h = 0; g.adv = d.adv_w; return true; }
  g.bits = fd->glyph_bitmap + fd->glyph_dsc[d.gid.index].bitmap_index;
  g.w = d.box_w;
  g.h = d.box_h;
  g.ox = d.ofs_x;
  g.oy = f->line_height - f->base_line - d.box_h - d.ofs_y;       // top of the glyph in its line
  g.adv = d.adv_w;
  return true;
}
static inline float texel(const Glyph &g, int x, int y) {
  if (x < 0 || y < 0 || x >= g.w || y >= g.h) return 0;
  int i = y * g.w + x;
  uint8_t b = g.bits[i >> 1];
  return (i & 1 ? b & 15 : b >> 4) * (1 / 15.0f);
}
static float sampleGlyph(const Glyph &g, float x, float y) {      // between the pixels: smooth when enlarged
  x -= .5f; y -= .5f;
  int ix = (int)floorf(x), iy = (int)floorf(y);
  float fx = x - ix, fy = y - iy;
  float a = lerp(lerp(texel(g, ix, iy), texel(g, ix + 1, iy), fx), lerp(texel(g, ix, iy + 1), texel(g, ix + 1, iy + 1), fx), fy);
  return clamp01((a - .5f) * 2.4f + .5f);
}

// ---- distance formulas (negative inside)
static inline float len(float x, float y) { return sqrtf(x * x + y * y); }
static inline float capsule(float px, float py, float ax, float ay, float bx, float by, float r) {
  float vx = bx - ax, vy = by - ay, wx = px - ax, wy = py - ay;
  float t = clamp01((wx * vx + wy * vy) / (vx * vx + vy * vy + 1e-6f));
  return len(wx - vx * t, wy - vy * t) - r;
}
static float heart(float x, float y, float s) {                   // y up, s = half height
  x = fabsf(x) / s * .62f;
  y = y / s * .58f + .52f;
  float d;
  if (y + x > 1) d = len(x - .25f, y - .75f) - .3536f;
  else {
    float a = x * x + (y - 1) * (y - 1), m = .5f * max(x + y, 0.0f), b = (x - m) * (x - m) + (y - m) * (y - m);
    d = sqrtf(min(a, b)) * (x > y ? 1 : -1);
  }
  return d * s / .6f;
}
static float star(float x, float y, float r) {                    // y up, five points
  const float k1x = .809017f, k1y = -.587785f;
  x = fabsf(x);
  float d = 2 * max(k1x * x + k1y * y, 0.0f);
  x -= d * k1x; y -= d * k1y;
  d = 2 * max(-k1x * x + k1y * y, 0.0f);
  x += d * k1x; y -= d * k1y;
  x = fabsf(x);
  y -= r;
  float bax = .5f * -k1y, bay = .5f * k1x - 1;
  float h = clampf((x * bax + y * bay) / (bax * bax + bay * bay), 0, r);
  float q = len(x - bax * h, y - bay * h);
  return y * bax - x * bay < 0 ? -q : q;
}
static float arc(float x, float y, float w, float h, float t) {   // like a hill: from (-w, 0) up to (0, -h); t = half thickness
  float Rr = (w * w + h * h) / (2 * h), yc = Rr - h;
  x = fabsf(x);
  float qx = x, qy = -(y - yc);
  if (w * qy > (Rr - h) * qx) return fabsf(len(qx, qy) - Rr) - t;
  return len(x - w, y) - t;
}

static float eyeShape(const EyeD &e, float u, float v) {
  float S = min(e.w, e.h) * .5f;
  switch (e.shape) {
    case HEART: return heart(u, -v, S * 1.02f);
    case STAR: {
      float c = cosf(e.phase * .25f), s = sinf(e.phase * .25f) * e.flip;
      return star(u * c - v * s, -(u * s + v * c), S * 1.12f) - 2;
    }
    case CROSS: {
      float a = fabsf((u + v) * .7071f), b = fabsf((u - v) * .7071f), L = S * .95f, t = S * .2f;
      return min(max(a - L, b - t), max(b - L, a - t)) - 1.5f;
    }
    case SPIRAL: {
      float r = len(u, v), k = r / (S * .36f) - atan2f(v, u * e.flip) * .15915f - e.phase * .55f;
      k -= floorf(k);
      return max((fabsf(k - .5f) - .2f) * S * .36f, r - S);
    }
    case ARC_UP: return arc(u, v - e.h * .16f, e.w * .42f, e.h * .36f, S * .13f + 1);
    case ARC_DOWN: return arc(u, -v - e.h * .12f, e.w * .42f, e.h * .24f, S * .12f + 1);
    case SQUEEZE: return capsule(u * e.flip, fabsf(v), S * .62f, 0, -S * .62f, S * .55f, S * .15f);
    default: return 1000;
  }
}

static float glowR = 13;                  // width of the glow around the eyes (smaller during a run: less to draw)
static void rowEye(const EyeD &e, int y, int x0, int x1) {
  x0 = max(x0, e.x0);
  x1 = min(x1, e.x1);
  float dy = y + .5f - e.cy, hw = e.w * .5f, hh = e.h * .5f, r = min(e.r, min(hw, hh)), nl = 1 / sqrtf(1 + e.la * e.la);
  float G0 = glowR * e.glow + 1, iG = 1 / G0, ih = 1 / e.h;
  Glyph g1, g2;
  float gs = 1;
  if (e.shape == GLYPH) {
    glyphOf(&cp44, e.glyph, 0, g1);
    glyphOf(&cp44, e.glyph2, 0, g2);
    gs = e.h / 44;
  }
  const float iw = 1 / hw, ipr = 1 / max(e.pr, 1.0f), pr1 = e.pr + 1;
  const Col dark = mix(INK, e.bot, .06f), iris = mix(INK, e.top, .55f), dif = {e.bot.r - e.top.r, e.bot.g - e.top.g, e.bot.b - e.top.b};
  for (int x = x0; x <= x1; x++) {
    float dx = x + .5f - e.cx, u = dx * e.c + dy * e.s, v = -dx * e.s + dy * e.c, d, k = clamp01(v * ih + .5f);
    if (e.shape == GLYPH) {                                      // a slot machine reel: two letters rolling by
      float f = e.phase - floorf(e.phase), vv = v + f * e.h * 1.15f;
      const Glyph &g = vv > e.h * .575f ? g2 : g1;
      if (vv > e.h * .575f) vv -= e.h * 1.15f;
      if (!g.bits || fabsf(v) > hh + 6) continue;
      float a = sampleGlyph(g, u / gs + g.w * .5f, vv / gs + g.h * .5f) * clamp01((hh + 6 - fabsf(v)) * .15f);
      if (a > 0) blend(x, mix(e.top, e.bot, k), a);
      continue;
    }
    if (e.shape == BOX) {
      if (fabsf(u) > hw + G0 || fabsf(v) > hh + G0) continue;
      float qx = fabsf(u) - (hw - r), qy = fabsf(v) - (hh - r);
      d = qx > 0 && qy > 0 ? len(qx, qy) - r : max(qx, qy) - r;
      float dl = (-hh + e.lt * e.h + e.la * u - v) * nl, t = u * iw, db = v - (hh - e.lb * e.h - e.lc * e.h * (1 - t * t));
      if (dl > d) d = dl;
      if (db > d) d = db;
    } else d = eyeShape(e, u, v);
    if (d <= -5 && (fabsf(u - e.px) > pr1 || fabsf(v - e.py) > pr1 * 1.1f || e.shape != BOX)) {     // plain inside: most pixels
      R[x] = e.top.r + dif.r * k; G[x] = e.top.g + dif.g * k; B[x] = e.top.b + dif.b * k;
      continue;
    }
    if (d > -.5f && d < G0) { float q = 1 - max(d, 0.0f) * iG; add(x, e.bot, q * q * .5f * e.glow); }
    if (d >= .5f) continue;
    float a = d > -.5f ? .5f - d : 1;
    Col c = mix(e.top, e.bot, k);
    if (d > -5) c = mix(c, e.top, (d + 5) * .1f);                 // bright edge
    if (e.shape == BOX && e.pr > 1) {
      float pu = u - e.px, pv = v - e.py, q = sqrtf(pu * pu + pv * pv * .84f), pd = q - e.pr;
      if (pd < .5f) {
        float pa = pd > -.5f ? .5f - pd : 1, m = q * ipr;
        Col p = mix(dark, iris, m * m * m * .75f + clamp01(pv * ipr) * .22f);
        float h1 = len(pu + e.pr * .34f, pv + e.pr * .42f) - e.pr * .29f, h2 = len(pu - e.pr * .36f, pv - e.pr * .4f) - e.pr * .13f;
        if (h1 < .5f) p = mix(p, WHITE, h1 > -.5f ? .5f - h1 : 1);
        if (h2 < .5f) p = mix(p, WHITE, (h2 > -.5f ? .5f - h2 : 1) * .8f);
        c = mix(c, p, pa);
      }
    }
    blend(x, c, a);
  }
}

struct BrowD { float ax, ay, bx, by, t, a; Col c; int x0, y0, x1, y1; };
static void rowBrow(const BrowD &b, int y, int x0, int x1) {
  for (int x = max(x0, b.x0); x <= min(x1, b.x1); x++) {
    float d = capsule(x + .5f, y + .5f, b.ax, b.ay, b.bx, b.by, b.t);
    if (d < .5f) blend(x, b.c, (d > -.5f ? .5f - d : 1) * b.a);
  }
}

// The mouth: two curves, top lip and bottom lip, one value per column
struct MouthD {
  float cx, W, th, teeth, tongue, grit, stick, ocy, ory;
  bool oval;                                                      // small and open: an O
  Col lip;
  int x0, y0, x1, y1;
  float top[TFT_W], bot[TFT_W], nt[TFT_W], nb[TFT_W];
  int16_t tl[TFT_W], th_[TFT_W], bl[TFT_W], bh[TFT_W];            // highest and lowest point of each lip near this column
};
static MouthD M;
static void rowMouth(int y, int x0, int x1) {
  static const Col IN = hex(0x3A0714), TEETH = hex(0xFFF6EE), TONGUE = hex(0xFF5F7E);
  float yy = y + .5f, th = M.th * .5f;
  if (M.oval) {
    for (int x = max(x0, M.x0); x <= min(x1, M.x1); x++) {
      float dx = x + .5f - M.cx, dy = yy - M.ocy, ux = dx / M.W, uy = dy / M.ory, q = len(ux, uy);
      float g = len(ux / M.W, uy / M.ory), d = q > .01f ? (q - 1) * q / (g + 1e-6f) : -M.ory;
      if (d < 0) blend(x, mix(IN, TONGUE, clamp01((dy - M.ory * .25f) * .3f) * M.tongue), clamp01(.5f - d));
      d = fabsf(d) - th;
      if (d < .5f) blend(x, M.lip, d > -.5f ? .5f - d : 1);
      else if (d < 9 && q > 1) { float k = 1 - d / 9; add(x, M.lip, k * k * .22f); }
    }
    return;
  }
  for (int x = max(x0, M.x0); x <= min(x1, M.x1); x++) {
    float t = M.top[x], b = M.bot[x], xx = x + .5f, over = fabsf(xx - M.cx) - M.W;
    float dt, db;
    if (over > 0) dt = db = len(over, yy - (t + b) * .5f);        // round ends
    else {                                                        // steep at the corners: never longer than the curve itself
      dt = max(fabsf(yy - t) * M.nt[x], max(M.tl[x] - yy, yy - M.th_[x]));
      db = max(fabsf(yy - b) * M.nb[x], max(M.bl[x] - yy, yy - M.bh[x]));
    }
    bool in = over <= 0 && yy > t && yy < b;
    float d = min(dt, db);
    if (in) {
      Col c = IN;
      float gap = b - t;
      if (M.grit > .02f) {                                        // clenched teeth
        float gx = fabsf(fmodf(xx - M.cx + 1000, 11) - 5.5f), gy = fabsf(yy - (t + b) * .5f);
        c = mix(c, mix(TEETH, IN, max(clamp01(gx - 4.4f), clamp01(1.3f - gy))), M.grit);
      } else {
        if (M.tongue > .02f) {
          float q = len((xx - M.cx) / (M.W * .62f), (yy - b - gap * .12f) / (gap * .62f * M.tongue + .1f));
          c = mix(c, mix(TONGUE, IN, clamp01(.3f - fabsf(xx - M.cx) * .25f)), clamp01((1 - q) * gap * .3f));
        }
        if (M.teeth > .02f) c = mix(c, TEETH, clamp01(t + th + gap * .27f * M.teeth - yy + .5f) * clamp01((gap - 6) * .2f));
      }
      blend(x, c, 1);
    }
    d -= th;
    if (M.stick > .05f) {                                          // the tip of the tongue sticks out
      float sx = M.cx + M.W * .35f, sy = b + 1, l = 13 * M.stick, k = capsule(xx, yy, sx, sy - 2, sx, sy + l * .55f, 7.5f);
      if (k < .5f && yy > b) { blend(x, mix(TONGUE, IN, clamp01(.45f - fabsf(xx - sx) * .3f)), k > -.5f ? .5f - k : 1); if (d >= .5f) continue; }
    }
    if (d < .5f) blend(x, M.lip, d > -.5f ? .5f - d : 1);
    else if (d < 9 && !in) { float q = 1 - d / 9; add(x, M.lip, q * q * .22f); }
  }
}

// ---- small things that fly around
enum Kind : uint8_t { K_NONE, K_HEART, K_STAR, K_ZED, K_DROP, K_NOTE, K_SPARK, K_CONF, K_ASK, K_BANG, K_COIN, K_PUFF, K_SQUARE, K_RING, K_FLY,
                      K_BUBBLE, K_STREAK, K_SNOW };
struct Part {
  Kind k;
  float x, y, vx, vy, g, size, grow, rot, vr, age, life, wob, a;
  Col c;
  int x0, y0, x1, y1;
};
static const int PARTS = 30;
static Part P[PARTS], D[PARTS];                                   // moving, and as they are painted in this frame

static void rowPart(const Part &p, int y, int x0, int x1) {
  float dy = y + .5f - p.y, c = cosf(p.rot), s = sinf(p.rot), S = p.size;
  Glyph g;
  bool letter = p.k == K_ZED || p.k == K_ASK || p.k == K_BANG;
  if (letter && (!glyphOf(&cp26, p.k == K_ZED ? 'Z' : p.k == K_ASK ? '?' : '!', 0, g) || !g.bits)) return;
  for (int x = max(x0, p.x0); x <= min(x1, p.x1); x++) {
    float dx = x + .5f - p.x, u = dx * c + dy * s, v = -dx * s + dy * c, d = 10, a;
    Col col = p.c;
    if (letter) {
      float k = 26 / (S * 2.2f);
      a = sampleGlyph(g, u * k + g.w * .5f, v * k + g.h * .5f);
    } else {
      switch (p.k) {
        case K_HEART: d = heart(u, -v, S); break;
        case K_STAR: d = star(u, -v, S) - 1; break;
        case K_DROP: {                                            // round below, pointed above
          float q = v > 0 ? 1 : 1 + v / (S * 1.7f);
          d = v < -S * 1.7f ? 5 : v > 0 ? len(u, v) - S : fabsf(u) - S * clamp01(q);
          if (v > 0 && u < -S * .2f && len(u + S * .4f, v - S * .1f) < S * .28f) col = WHITE;
          break;
        }
        case K_NOTE: {
          float a1 = len(u + S * .5f, (v - S * .75f) * 1.25f) - S * .42f, a2 = capsule(u, v, -S * .12f, S * .7f, -S * .12f, -S * .9f, S * .1f),
                a3 = capsule(u, v, -S * .12f, -S * .85f, S * .6f, -S * .35f, S * .14f);
          d = min(a1, min(a2, a3));
          break;
        }
        case K_SPARK: { float q = sqrtf(fabsf(u) / S) + sqrtf(fabsf(v) / S); d = (q * q - 1) * S * .35f; break; }
        case K_CONF: d = max(fabsf(u) - S, fabsf(v) - S * .55f * fabsf(cosf(p.age * 7 + p.wob))); break;
        case K_COIN: {
          float w = fabsf(cosf(p.age * 6 + p.wob)) * .85f + .15f;
          d = (len(u / w, v) - S) * w;
          if (d < -S * .22f) col = mix(p.c, WHITE, .45f);
          if (fabsf(u) < S * .13f * w + .3f && fabsf(v) < S * .5f) col = hex(0x9A6A00);
          break;
        }
        case K_PUFF: d = len(u, v) - S; col = mix(p.c, WHITE, clamp01(-v / S) * .5f); break;
        case K_SQUARE: {
          float q = max(fabsf(u), fabsf(v)) - S;
          d = q;
          if (q < -3) col = mix(p.c, WHITE, .25f + .2f * clamp01(-v / S));
          break;
        }
        case K_RING: d = fabsf(len(u, v) - S) - 1.6f; break;
        case K_FLY: {
          float f = sinf(p.age * 60) * .5f + .5f, w = min(len(u + 5, (v + 5.5f) * (1 + f)), len(u - 5, (v + 5.5f) * (1 + f))) - 4.6f;
          d = len(u, v * 1.15f) - S;
          if (d > .5f && w < .5f) { d = w; col = hex(0xDFF3FF); }
          else if (v > -S * .2f && fabsf(fmodf(v + S, 4)) < 1.4f) col = INK;
          break;
        }
        case K_BUBBLE: {
          d = len(u, v) - S;
          if (len(u + S * .35f, v + S * .4f) < S * .2f) col = WHITE;
          else col = mix(p.c, WHITE, clamp01(-v / S) * .3f);
          break;
        }
        case K_STREAK: d = capsule(u, v, -S, 0, S, 0, 1.3f); break;
        case K_SNOW: {                                            // six arms, folded onto one
          float an = atan2f(v, u), r = len(u, v);
          an -= roundf(an / 1.0472f) * 1.0472f;
          float a1 = r * cosf(an), a2 = fabsf(r * sinf(an));
          d = min(capsule(a1, a2, 0, 0, S, 0, .8f), capsule(a1, a2, S * .55f, 0, S * .85f, S * .32f, .7f));
          break;
        }
        default: break;
      }
      if (d >= .5f) continue;
      a = d > -.5f ? .5f - d : 1;
      if (p.k == K_BUBBLE) a *= .85f;
    }
    if (a > 0) blend(x, col, a * p.a);
  }
}

// ---- everything else that can be in the picture
struct Blush { float x, y, a; };
struct Chev { float dir, a, phase; };
struct Glasses { float y, x, glint, rot; };
struct Caption { Glyph g[40]; int16_t x[40]; int n, y, x0, x1; float a; Col c; };
struct Lights { bool on; float x[3], y[3]; Col c[3]; };
struct Bars { float a; uint8_t h[20]; Col lo, hi[2]; };
struct Bat { bool on; int pct; bool blink; };
struct Stache { float x, y, a, c, s; };    // a moustache: disguise
// the gym: a barbell seen from the front (y, tilt, plates of 25 kg on the left and on the right, 0..2), two dumbbells
// (heights left and right), two flexed arms (y = how pumped, a = how far they are in the picture, both 0..1), or two arms
// planted on the floor (y = how far down the push-up is, a = as above). h = the bar is in its hands, 0..1
// And the 67: two open hands, palms up (y, a = heights left and right, like the dumbbells)
enum GymK : uint8_t { GY_NONE, GY_BAR, GY_DUMB, GY_ARMS, GY_PUSH, GY_HANDS };
struct Gym { GymK k; float y, a, l, r, h; };

struct Picture {                          // one frame, fixed while its slices are painted
  EyeD eye[2];
  BrowD brow[2];
  Blush blush;
  Chev chev;
  Glasses gl;
  Caption cap;
  Lights li;
  Bars bars;
  Bat bat;
  Stache st;
  Gym gym;
};
static Picture F;
static Gym gym = {GY_NONE, 0, 0, 0, 0, 0};   // what the act wants in this picture

static Col rowTint[TY];                   // each tile row has its own colour: a new mood spreads over the screen like a
static int wave = 99;                     // wave from the eyes up and down, instead of redrawing everything all the time
static Col waveTint = {0, 0, 0};
static const int EYE_ROW = 12;
static void rowBack(int y, int x0, int x1) {
  float fy = (y - 100) * (1 / 165.0f), ky = 1 - fy * fy;
  const Col c = rowTint[y / TH];
  for (int x = x0; x <= x1; x++) {
    float t = ky - bgX[x];
    if (t < 0) t = 0;
    R[x] = BACK.r + c.r * t;
    G[x] = BACK.g + c.g * t;
    B[x] = BACK.b + c.b * t;
  }
  if (!F.li.on) return;
  const float k2 = 1 / (118.0f * 118);
  for (int i = 0; i < 3; i++) {                                   // moving disco lights: soft, so every 8th pixel is
    float dy = y - F.li.y[i], k = 1 - dy * dy * k2;               // calculated and the ones between are blended
    if (k <= 0) continue;
    const Col l = F.li.c[i];
    float d0 = x0 - F.li.x[i], q = max(k - d0 * d0 * k2, 0.0f), v = q * q * .42f;
    for (int x = x0; x <= x1; x += 8) {
      float d1 = x + 8 - F.li.x[i];
      q = max(k - d1 * d1 * k2, 0.0f);
      float n = q * q * .42f, st = (n - v) * .125f;
      if (v + n > 0) for (int j = x; j < x + 8; j++, v += st) { R[j] += l.r * v; G[j] += l.g * v; B[j] += l.b * v; }
      v = n;
    }
  }
}
static void rowBars(int y, int x0, int x1) {
  for (int i = x0 / 16; i <= x1 / 16 && i < 20; i++) {
    int top = TFT_H - F.bars.h[i];
    if (y < top || (y & 3) == 3) continue;
    Col c = mix(F.bars.lo, F.bars.hi[i & 1], clamp01((TFT_H - y) / 60.0f));
    for (int x = max(x0, i * 16 + 2); x <= min(x1, i * 16 + 13); x++) blend(x, c, F.bars.a);
  }
}
static void rowBlush(int y, int x0, int x1) {
  for (int s = -1; s <= 1; s += 2) {
    float cx = 160 + s * F.blush.x, dy = (y + .5f - F.blush.y) / 11;
    if (dy < -1 || dy > 1) continue;
    for (int x = max(x0, (int)cx - 22); x <= min(x1, (int)cx + 22); x++) {
      float dx = (x + .5f - cx) / 21, q = 1 - dx * dx - dy * dy;
      if (q > 0) blend(x, PINK, q * F.blush.a);
    }
  }
}
static const int CH_Y = 186;
static void rowChev(int y, int x0, int x1) {
  if (abs(y - CH_Y) > 20) return;
  for (int side = -1; side <= 1; side += 2) {
    if (F.chev.dir * side <= 0 && fabsf(F.chev.dir) < 1.5f) continue;       // 2 = both sides (turn round)
    int a = side < 0 ? 6 : TFT_W - 84;
    for (int x = max(x0, a); x <= min(x1, a + 78); x++) {
      float u = (side < 0 ? 84 - x : x - (TFT_W - 84)) - 6.0f, v = y + .5f - CH_Y;    // 0 = next to the mouth, grows outwards
      for (int i = 0; i < 3; i++) {
        float d = capsule(u, fabsf(v), 18 + i * 24.0f, 0, 6 + i * 24.0f, 13, 3.6f);
        if (d >= .5f) continue;
        float ph = F.chev.phase - i * .33f, br = .22f + .78f * clamp01(1 - 3 * (ph - floorf(ph)) + .8f);
        blend(x, GREEN, (d > -.5f ? .5f - d : 1) * F.chev.a * clamp01(br));
      }
    }
  }
}
static void rowGlasses(int y, int x0, int x1) {
  const Glasses &g = F.gl;
  float c = cosf(g.rot), s = sinf(g.rot);
  for (int x = x0; x <= x1; x++) {
    float dx = x + .5f - g.x, dy = y + .5f - g.y, u = dx * c + dy * s, v = -dx * s + dy * c;
    float au = fabsf(u) - 62, qx = fabsf(au) - (52 - clamp01((v + 30) / 64) * 11), qy = fabsf(v) - 33, lens = max(qx, qy);
    if (v > 0) lens = max(lens, (qx + qy + 14) * .7071f);         // cut corners below
    float bridge = max(fabsf(u) - 118, fabsf(v + 27) - 6);
    float d = min(lens, bridge);
    if (d >= .5f) continue;
    Col k = hex(0x1C1E26);
    if (lens < -3.5f && v > -20) {
      k = mix(hex(0x07080D), hex(0x333C63), clamp01((v + 20) / 56));
      float q = u - v * .6f - g.glint, w = fabsf(q);
      if (w < 9 || (q > 16 && q < 21)) k = mix(k, WHITE, .75f);
    } else if (v < -30.5f) k = mix(k, WHITE, .35f);                // light on the upper edge
    blend(x, k, d > -.5f ? .5f - d : 1);
  }
}
static void rowCaption(int y, int x0, int x1) {
  const Caption &c = F.cap;
  for (int i = 0; i < c.n; i++) {
    const Glyph &g = c.g[i];
    if (!g.bits) continue;
    int gy = y - c.y - g.oy, gx = c.x[i] + g.ox;
    if (gy < 0 || gy >= g.h || gx > x1 || gx + g.w <= x0) continue;
    for (int k = 0; k < g.w; k++) {
      int x = gx + k;
      if (x < x0 || x > x1) continue;
      float a = texel(g, k, gy);
      if (a > 0) blend(x, c.c, a * c.a);
    }
  }
}
static void rowStache(int y, int x0, int x1) {
  const Stache &m = F.st;
  static const Col HAIR = hex(0xB9783A), LIGHT = hex(0xE0A862);
  for (int x = x0; x <= x1; x++) {
    float dx = x + .5f - m.x, dy = y + .5f - m.y, u = fabsf(dx * m.c + dy * m.s), v = -dx * m.s + dy * m.c;
    float d = min(capsule(u, v, 7, 0, 21, 5, 8), min(capsule(u, v, 21, 5, 36, 1, 5), capsule(u, v, 36, 1, 43, -8, 2.6f)));
    if (d < .5f) blend(x, mix(HAIR, LIGHT, clamp01(.35f - v * .09f + .22f * sinf((u + v * .8f) * 1.15f))), (d > -.5f ? .5f - d : 1) * m.a);
  }
}
// ---- the gym
static const Col STEEL = hex(0xC6CBD4), STEELL = hex(0xF6F9FC), STEELD = hex(0x6F7785), PLATE = hex(0xE0243F), PLATEL = hex(0xFF8093), PLATED = hex(0x8F1228),
                 RUBBER = hex(0x343746), RUBBERL = hex(0x6A7088), LIMB = hex(0xDEDCD8), LIMBL = hex(0xFFFFFF), LIMBD = hex(0x8E8C8A), JOINT = hex(0x2F62D0), JOINTL = hex(0x7FA6FF);
static void rowLimb(int y, int x0, int x1, float ax, float ay, float bx, float by, float r, const Col &c, const Col &l) {       // a round bar, light from above left
  float yy = y + .5f;
  if (yy < min(ay, by) - r - 1 || yy > max(ay, by) + r + 1) return;
  int a = max(x0, (int)(min(ax, bx) - r - 1)), b = min(x1, (int)(max(ax, bx) + r + 1));
  float vx = bx - ax, vy = by - ay, n = 1 / (vx * vx + vy * vy + 1e-6f), ir = 1 / r;
  for (int x = a; x <= b; x++) {
    float wx = x + .5f - ax, wy = yy - ay, t = clamp01((wx * vx + wy * vy) * n), dx = wx - vx * t, dy = wy - vy * t, d = len(dx, dy) - r;
    if (d >= .5f) continue;
    float s = (dx * .55f + dy * .8f) * ir;                         // -1 = lit side, +1 = shadow
    blend(x, s < 0 ? mix(c, l, -s * .9f) : mix(c, INK, s * s * .55f), d > -.5f ? .5f - d : 1);
  }
}
static void rowSlab(int y, int x0, int x1, float cx, float cy, float hw, float hh, float r, const Col &l, const Col &c, const Col &d) {       // rounded box, light on its left edge
  float v = fabsf(y + .5f - cy) - hh + r;
  if (v > r + 1) return;
  int a = max(x0, (int)(cx - hw - 1)), b = min(x1, (int)(cx + hw + 1));
  for (int x = a; x <= b; x++) {
    float u = x + .5f - cx, q = fabsf(u) - hw + r, k = (q > 0 && v > 0 ? len(q, v) : max(q, v)) - r;
    if (k >= .5f) continue;
    float s = u / hw;
    blend(x, k > -1.6f ? mix(d, INK, .35f) : s < -.35f ? mix(c, l, clamp01((-s - .35f) * 2.2f)) : mix(c, d, clamp01((s + .1f) * .9f)), k > -.5f ? .5f - k : 1);
  }
}
static const float BAR_L = 153;                                   // half length of the bar
static inline float plateU(float n, int i) { float p = clamp01(n - i); return 113 + i * 18 + (1 - ease(p)) * 80; }       // plate i slides on from the outside
static void rowGym(int y, int x0, int x1) {
  const Gym &g = F.gym;
  if (g.k == GY_BAR) {
    float k = g.a / 130;
    rowLimb(y, x0, x1, 160 - BAR_L, g.y - k * BAR_L, 160 + BAR_L, g.y + k * BAR_L, 3.6f, STEEL, STEELL);
    for (int s = -1; s <= 1; s += 2) {
      float n = s < 0 ? g.l : g.r;
      rowSlab(y, x0, x1, 160 + s * 101.0f, g.y + s * k * 101, 2.6f, 8, 1.5f, STEELL, STEEL, STEELD);
      for (int i = 0; i < 2; i++) if (n > i + .01f) { float u = plateU(n, i); rowSlab(y, x0, x1, 160 + s * u, g.y + s * k * u, 7.5f, 51, 4, PLATEL, PLATE, PLATED); }
      if (n > .99f) { float u = 113 + 18 * (floorf(n + .01f) - 1) + 12; rowSlab(y, x0, x1, 160 + s * u, g.y + s * k * u, 3, 10, 1.5f, STEELL, STEEL, STEELD); }
      if (g.h > .01f) {                   // its hands, close to the plates
        float hx = 160 + s * 86.0f, hy = g.y + s * k * 86 + (1 - ease(g.h)) * (262 - g.y);
        rowLimb(y, x0, x1, 160 + s * 122.0f, max(262.0f, hy + 20), hx + s * 3, hy + 21, 7.5f, LIMB, LIMBL);
        rowLimb(y, x0, x1, hx + s * 2, hy + 17, hx + s * 2, hy + 16, 9, JOINT, JOINTL);
        for (int f = -1; f <= 1; f += 2) rowLimb(y, x0, x1, hx + f * 6.0f, hy + 10, hx + f * 4.0f, hy - 7, 3, LIMB, LIMBL);
      }
    }
  } else if (g.k == GY_DUMB) {
    for (int s = -1; s <= 1; s += 2) {
      float x = 160 + s * 130.0f, yy = s < 0 ? g.y : g.a;
      if (s < 0 ? x0 > 70 : x1 < 250) continue;
      rowLimb(y, x0, x1, x + s * 4, yy + 14, x + s * 16, 262, 8, LIMB, LIMBL);
      rowLimb(y, x0, x1, x + s * 2, yy + 15, x + s * 3, yy + 17, 9, JOINT, JOINTL);
      rowLimb(y, x0, x1, x - 17, yy, x + 17, yy, 3.4f, STEEL, STEELL);
      for (int h = -1; h <= 1; h += 2) rowSlab(y, x0, x1, x + h * 21.0f, yy, 7, 19, 3, RUBBERL, RUBBER, INK);
      for (int h = -1; h <= 1; h += 2) rowLimb(y, x0, x1, x + h * 6.0f, yy + 9, x + h * 4.0f, yy - 6, 2.8f, LIMB, LIMBL);      // the fingers
    }
  } else if (g.k == GY_HANDS) {
    for (int s = -1; s <= 1; s += 2) {
      float x = 160 + s * 128.0f, yy = s < 0 ? g.y : g.a;
      if (s < 0 ? x0 > 70 : x1 < 250) continue;
      rowLimb(y, x0, x1, x + s * 4, yy + 20, x + s * 16, 270, 8, LIMB, LIMBL);
      rowLimb(y, x0, x1, x + s * 2, yy + 17, x + s * 3, yy + 19, 9, JOINT, JOINTL);
      rowLimb(y, x0, x1, x + s * 13, yy + 3, x + s * 21, yy - 9, 3.4f, LIMB, LIMBL);                                           // the thumb, outside
      for (int f = 0; f < 3; f++) rowLimb(y, x0, x1, x - s * (f * 7 - 4.0f), yy + 3, x - s * (f * 9 - 2.0f), yy - 13 + f * 3, 3.2f, LIMB, LIMBL);      // the fingers
      rowLimb(y, x0, x1, x - 11, yy + 6, x + 11, yy + 6, 6.5f, LIMB, LIMBL);                                                   // the palm
    }
  } else if (g.k == GY_ARMS) {
    float dy = (1 - ease(g.a)) * 130, p = g.y;
    for (int s = -1; s <= 1; s += 2) {
      if (s < 0 ? x0 > 104 : x1 < 216) continue;
      auto X = [&](float x) { return s < 0 ? x : 320 - x; };
      rowLimb(y, x0, x1, X(84), 260 + dy, X(27), 216 + dy, 9.5f, LIMB, LIMBL);
      rowLimb(y, x0, x1, X(56), 231 + dy - p * 7, X(49), 226 + dy - p * 7, 11 + p * 10, LIMB, LIMBL);                          // the biceps
      rowLimb(y, x0, x1, X(27), 216 + dy, X(40), 150 + dy + p * 4, 8, LIMB, LIMBL);
      rowLimb(y, x0, x1, X(26), 217 + dy, X(27), 216 + dy, 10, JOINT, JOINTL);
      rowLimb(y, x0, x1, X(40), 149 + dy + p * 4, X(41), 146 + dy + p * 4, 9, JOINT, JOINTL);
      rowLimb(y, x0, x1, X(37), 140 + dy + p * 4, X(34), 124 + dy + p * 4, 3.6f, LIMB, LIMBL); rowLimb(y, x0, x1, X(34), 124 + dy + p * 4, X(42), 114 + dy + p * 4, 3.4f, LIMB, LIMBL);      // the gripper
      rowLimb(y, x0, x1, X(47), 140 + dy + p * 4, X(53), 126 + dy + p * 4, 3.6f, LIMB, LIMBL); rowLimb(y, x0, x1, X(53), 126 + dy + p * 4, X(48), 114 + dy + p * 4, 3.4f, LIMB, LIMBL);
    }
  }
}
static void rowPush(int y, int x0, int x1) {                      // two arms on the floor, the face goes down between them
  const Gym &g = F.gym;
  float dy = (1 - ease(g.a)) * 130, sx = 52, sy = 126 + g.y * 82, hx = 34, hy = 226, L = 53;
  float vx = sx - hx, vy = sy - hy, n = len(vx, vy), o = sqrtf(max(0.0f, L * L - n * n * .25f)), ex = (hx + sx) * .5f + vy / n * o, ey = (hy + sy) * .5f - vx / n * o;
  for (int s = -1; s <= 1; s += 2) {
    if (s < 0 ? x0 > 72 : x1 < 248) continue;
    auto X = [&](float x) { return s < 0 ? x : 320 - x; };
    rowLimb(y, x0, x1, X(sx), sy + dy, X(ex), ey + dy, 9.5f, LIMB, LIMBL);
    rowLimb(y, x0, x1, X(ex), ey + dy, X(hx), hy + dy - 6, 8, LIMB, LIMBL);
    rowLimb(y, x0, x1, X(ex), ey + dy, X(ex + 1), ey + dy, 10, JOINT, JOINTL);
    rowLimb(y, x0, x1, X(sx), sy + dy, X(sx + 1), sy + dy, 11, JOINT, JOINTL);
    for (int f = -1; f <= 1; f++) rowLimb(y, x0, x1, X(hx + f * 3), hy + dy - 2, X(hx + f * 11), hy + dy + 9, 3.6f, LIMB, LIMBL);
  }
}
static void rowBat(int y, int x0, int x1) {                       // small battery, only when it is low
  int yy = y - 8;
  if (yy < 0 || yy > 13) return;
  for (int x = max(x0, 284); x <= min(x1, 312); x++) {
    int xx = x - 284;
    bool edge = xx <= 25 && (yy < 2 || yy > 11 || xx < 2 || xx > 23), tip = xx > 25 && yy >= 4 && yy <= 9;
    bool fill = xx >= 4 && xx <= 4 + F.bat.pct * 18 / 100 && yy >= 4 && yy <= 9;
    if (edge || tip) blend(x, mix(BACK, RED, .8f), 1);
    else if (fill && F.bat.blink) blend(x, RED, 1);
  }
}

// ---- what is where: boxes of the last picture and of this one
enum { I_BACK, I_EYE0, I_EYE1, I_BROW0, I_BROW1, I_MOUTH, I_BLUSH, I_CHEV, I_GLASS, I_CAP, I_BARS, I_BAT, I_STACHE, I_GYM0, I_GYM1, I_GYM2, I_GYM3, I_GYM4, I_PART, I_COUNT = I_PART + PARTS };
struct Box { int16_t x0, y0, x1, y1; uint32_t key; };
static Box now_[I_COUNT], old[I_COUNT];
static uint32_t frameN = 0;

static uint32_t sum(const void *p, size_t n, uint32_t h = 2166136261u) {
  const uint8_t *b = (const uint8_t *)p;
  while (n--) h = (h ^ *b++) * 16777619u;
  return h;
}
static uint32_t q(uint32_t h, float v, float step) { int32_t k = (int32_t)lroundf(v / step); return sum(&k, 4, h); }
static void mark(const Box &b) {
  if (!b.key) return;
  int x0 = max(b.x0 / TW, 0), x1 = min(b.x1 / TW, TX - 1), y0 = max(b.y0 / TH, 0), y1 = min(b.y1 / TH, TY - 1);
  if (b.x1 < 0 || b.y1 < 0 || x0 > x1 || y0 > y1) return;
  uint32_t m = ((1u << (x1 - x0 + 1)) - 1) << x0;
  for (int y = y0; y <= y1; y++) dirty[y] |= m;
}
static void setBox(int i, float x0, float y0, float x1, float y1, uint32_t key) {
  Box &b = now_[i];
  b.x0 = (int)clampf(floorf(x0), -30, 400);
  b.y0 = (int)clampf(floorf(y0), -30, 400);
  b.x1 = (int)clampf(ceilf(x1), -30, 400);
  b.y1 = (int)clampf(ceilf(y1), -30, 400);
  b.key = key ? key : 1;
}

// one line of the picture, x0..x1
static bool onStage = false;               // a scene of the song show instead of the face (stage.cpp)
static void paintRow(int y, int x0, int x1) {
  auto hit = [&](int i) { const Box &b = now_[i]; return b.key && y >= b.y0 && y <= b.y1 && x0 <= b.x1 && x1 >= b.x0; };
  if (onStage) { Stage::row(y, x0, x1, R, G, B); if (hit(I_BAT)) rowBat(y, x0, x1); return; }
  rowBack(y, x0, x1);
  if (hit(I_BARS)) rowBars(y, x0, x1);
  if (hit(I_CHEV)) rowChev(y, x0, x1);
  if (hit(I_BLUSH)) rowBlush(y, x0, x1);
  for (int i = 0; i < 2; i++) if (hit(I_EYE0 + i)) rowEye(F.eye[i], y, x0, x1);
  for (int i = 0; i < 2; i++) if (hit(I_BROW0 + i)) rowBrow(F.brow[i], y, x0, x1);
  if (hit(I_MOUTH)) rowMouth(y, x0, x1);
  if (hit(I_STACHE)) rowStache(y, max(x0, (int)now_[I_STACHE].x0), min(x1, (int)now_[I_STACHE].x1));
  if (hit(I_GLASS)) rowGlasses(y, max(x0, (int)now_[I_GLASS].x0), min(x1, (int)now_[I_GLASS].x1));
  if (F.gym.k == GY_PUSH ? hit(I_GYM0) || hit(I_GYM1) : false) rowPush(y, x0, x1);
  else if (hit(I_GYM0) || hit(I_GYM1) || hit(I_GYM2) || hit(I_GYM3) || hit(I_GYM4)) rowGym(y, x0, x1);
  if (hit(I_BAT)) rowBat(y, x0, x1);
  for (int i = 0; i < PARTS; i++) if (hit(I_PART + i)) rowPart(D[i], y, x0, x1);
  if (hit(I_CAP)) rowCaption(y, x0, x1);
  if (Stage::words()) Stage::textRow(y, x0, x1, R, G, B);
}

static const uint8_t BAYER[4][4] = {{0, 8, 2, 10}, {12, 4, 14, 6}, {3, 11, 1, 9}, {15, 7, 13, 5}};
static inline int q8(float v, int step, int d) {                   // to 5 / 6 bits, with a fine pattern instead of colour steps
  int i = (int)v + (d * step >> 4);
  return i < 0 ? 0 : i > 255 ? 255 : i;
}

static int cutY = TY, cutX = 0;                                   // where the painting is
static void push(int ty, int a, int b, uint8_t *buf, int stride, int first) {      // tiles a..b of the painted strip
  int w = (b - a + 1) * TW;
  uint8_t *d = buf;
  for (int r = 0; r < TH; r++, d += w * 2) memmove(d, buf + r * stride + (a - first) * TW * 2, w * 2);
  Display::pushRect(a * TW, ty * TH, a * TW + w - 1, ty * TH + TH - 1, buf, w * TH * 2);
}
static int maxTiles = TX;                 // width of one strip
static bool slice(uint8_t *buf) {                                 // the next run of dirty tiles; false = picture finished
  while (cutY < TY) {
    uint32_t m = dirty[cutY] >> cutX << cutX;
    if (!m) { cutY++; cutX = 0; continue; }
    int a = __builtin_ctz(m), b = a;
    while (b + 1 < TX && (m >> (b + 1) & 1 || (b + 2 < TX && m >> (b + 2) & 1)) && b - a + 1 < maxTiles) b++;    // small gaps are painted too
    cutX = b + 1;
    int stride = (b - a + 1) * TW * 2, x0 = a * TW, x1 = b * TW + TW - 1;
    for (int r = 0; r < TH; r++) {
      int y = cutY * TH + r;
      paintRow(y, x0, x1);
      uint8_t *d = buf + r * stride;
      const uint8_t *by = BAYER[y & 3];
      for (int x = x0; x <= x1; x++) {
        int k = by[x & 3], c = (q8(R[x], 8, k) & 0xF8) << 8 | (q8(G[x], 4, k) & 0xFC) << 3 | q8(B[x], 8, k) >> 3;
        *d++ = c >> 8;
        *d++ = c;
      }
    }
    // send only the tiles that look different from what the screen shows
    uint32_t ch = 0;
    for (int t = a; t <= b; t++) {
      uint32_t h = 2166136261u;
      for (int r = 0; r < TH; r++) {
        const uint32_t *w = (const uint32_t *)(buf + r * stride + (t - a) * TW * 2);
        for (int i = 0; i < TW / 2; i++) h = (h ^ w[i]) * 16777619u, h ^= h >> 15;
      }
      if (h != tileSum[cutY][t]) { tileSum[cutY][t] = h; ch |= 1u << t; }
    }
    while (ch) {
      int s = __builtin_ctz(ch), e = s;
      while (e + 1 < TX && ch >> (e + 1) & 1) e++;
      // push() moves the pixels to the front of the buffer: only possible for the last piece, or when it is all of it
      uint32_t rest = e + 1 < 32 ? ch >> (e + 1) << (e + 1) : 0;
      if (rest) e = 31 - __builtin_clz(ch);                       // more pieces: send everything up to the last one
      push(cutY, s, e, buf, stride, a);
      ch = 0;
    }
    return true;
  }
  return false;
}

// ================================================================= SPRINGS ==
// Every value of the face: goal, current value, speed
enum V { EW0, EW1, EH0, EH1, LT0, LT1, LA0, LA1, LB0, LB1, LC, PX, PY, PS, CROSSE, BY0, BY1, BA0, BA1, BV, FX, FY, ROT, MW, MK, MO, MT, MX, TEETH, TONGUE,
         GRIT, STICK, WAVE, CHEEK, GLOW, CR, CG, CB, TR, TG, TB, SHADES, CHEVA, BARSA, GAP,
         EX, EY0, EY1, MA, STACHE, VN };      // distance of the eyes, height of each eye, mouth there at all, moustache
static float goal[VN], cur[VN], vel[VN], stiff[VN], damp[VN];

static void feel(int v, float hz, float bounce) {                 // how fast it moves, how much it overshoots (0 = not at all)
  float w = hz * 6.2832f;
  stiff[v] = w * w;
  damp[v] = 2 * w * (1 - bounce);
}
static void setupSprings() {
  for (int i = 0; i < VN; i++) feel(i, 2.6f, .3f);
  for (int i : {LT0, LT1, LA0, LA1, LB0, LB1, LC}) feel(i, 4.2f, .15f);
  for (int i : {PX, PY}) feel(i, 5.5f, .22f);
  for (int i : {FX, FY, ROT}) feel(i, 2.2f, .38f);
  for (int i : {MO}) feel(i, 4.6f, .3f);
  for (int i : {CR, CG, CB, TR, TG, TB, GLOW, CHEEK, CHEVA, BARSA, BV, GRIT, TEETH, TONGUE}) feel(i, 1.7f, 0);
  feel(SHADES, 1.7f, .35f);
  for (int i : {EX, MA}) feel(i, 2.4f, .12f);
  for (int i : {EY0, EY1}) feel(i, 3.4f, .1f);
  feel(STACHE, 2.4f, .3f);
}
static void moveSprings(float dt) {
  int n = dt > .02f ? 3 : 2;
  dt /= n;
  for (int k = 0; k < n; k++)
    for (int i = 0; i < VN; i++) {
      vel[i] += ((goal[i] - cur[i]) * stiff[i] - vel[i] * damp[i]) * dt;
      cur[i] += vel[i] * dt;
    }
}

// ============================================================= EXPRESSIONS ==
struct Look {
  float w, h, lt, la, lb, lc, ps;         // eyes: size, lids, pupil size
  float by, ba, bv;                       // brows: height, slope, visible
  float mw, mk, mo, teeth, tongue, grit;  // mouth: half width, curve (+ = smile), open
  Shape shape;
  const Col *c;
};
// slope: + = angry (inner side low), - = sad
static const Look
    CALM      = {74, 86, .05f, 0, 0, 0, 1, 0, 0, 0, 24, 8, 0, 0, 0, 0, BOX, &CYAN},
    HAPPY     = {78, 84, 0, 0, .14f, .16f, 1.08f, -4, -.08f, 0, 38, 20, 7, .5f, .6f, 0, BOX, &CYAN},
    LAUGH     = {82, 82, 0, 0, 0, 0, 1, -6, -.1f, 0, 42, 12, 36, 1, 1, 0, ARC_UP, &CYAN},
    CONTENT   = {78, 80, 0, 0, 0, 0, 1, -4, -.1f, 0, 26, 14, 0, 0, 0, 0, ARC_UP, &PINK},
    LOVE      = {84, 84, 0, 0, 0, 0, 1, -4, 0, 0, 32, 18, 12, .4f, .9f, 0, HEART, &PINK},
    STARS     = {92, 92, 0, 0, 0, 0, 1, -6, 0, 0, 42, 14, 28, 1, .8f, 0, STAR, &GOLD},
    FOCUS     = {76, 82, .16f, .10f, .08f, .02f, .92f, 4, .16f, 1, 17, 3, 0, 0, 0, 0, BOX, &CYAN},
    BRAVE     = {78, 80, .24f, .22f, .08f, 0, .95f, 6, .28f, 1, 28, 12, 0, 0, 0, 0, BOX, &AMBER},
    ANGRY     = {80, 80, .30f, .34f, .10f, 0, .72f, 10, .42f, 1, 32, -8, 19, 0, 0, 1, BOX, &RED},
    SAD       = {74, 82, .18f, -.26f, 0, 0, 1.12f, 0, -.32f, 1, 22, -14, 0, 0, 0, 0, BOX, &BLUE},
    WORRIED   = {76, 90, .08f, -.18f, 0, 0, .74f, -4, -.30f, 1, 24, -4, 0, 0, 0, 0, BOX, &AMBER},
    SURPRISED = {82, 100, 0, 0, 0, 0, .66f, -12, -.05f, 1, 13, 0, 26, 0, .5f, 0, BOX, &CYAN},
    SCARED    = {84, 106, 0, -.08f, 0, 0, .38f, -14, -.3f, 1, 28, -8, 11, 0, 0, 1, BOX, &VIOLET},
    DIZZYL    = {86, 86, 0, 0, 0, 0, 1, -4, -.1f, 0, 26, 0, 12, 0, 1, 0, SPIRAL, &VIOLET},
    SLEEPY    = {74, 82, .46f, 0, .06f, 0, .95f, 4, -.08f, 0, 14, 2, 0, 0, 0, 0, BOX, &VIOLET},
    ASLEEP    = {76, 70, 0, 0, 0, 0, 1, 4, 0, 0, 8, 0, 8, 0, 0, 0, ARC_DOWN, &VIOLET},
    BORED     = {74, 82, .40f, 0, .02f, 0, .95f, 2, 0, 1, 20, -2, 0, 0, 0, 0, BOX, &CYAN},
    SMUG      = {78, 80, .34f, .04f, .10f, .06f, 1, 0, .06f, 1, 24, 12, 0, 0, 0, 0, BOX, &CYAN},
    CURIOUS   = {76, 90, .02f, 0, 0, 0, 1.05f, -8, 0, 1, 12, 2, 5, 0, 0, 0, BOX, &CYAN},
    EFFORT    = {78, 74, .20f, .18f, .20f, .06f, .8f, 10, .34f, 1, 32, -4, 14, 0, 0, 1, BOX, &ORANGE},
    WHEE      = {82, 96, 0, 0, .04f, .06f, 1.05f, -10, -.1f, 1, 34, 8, 38, 1, 1, 0, BOX, &CYAN},
    MONEY     = {78, 96, 0, 0, 0, 0, 1, -6, 0, 0, 44, 14, 32, 1, 1, 0, GLYPH, &GOLD},
    DEAD      = {84, 84, 0, 0, 0, 0, 1, 0, 0, 0, 26, -6, 0, 0, 0, 0, CROSS, &RED},
    OUCH      = {82, 80, 0, 0, 0, 0, 1, 4, .1f, 0, 24, -8, 10, 0, 0, 1, SQUEEZE, &ORANGE},
    GREENL    = {82, 96, 0, 0, .04f, .08f, 1.1f, -10, -.05f, 1, 26, 14, 16, .8f, .6f, 0, BOX, &GREEN},
    GLAD      = {76, 85, .02f, 0, .09f, .12f, 1.06f, -2, -.05f, 0, 32, 17, 0, 0, 0, 0, BOX, &CYAN},
    DOWN      = {74, 80, .22f, -.16f, 0, 0, 1.06f, 1, -.22f, 1, 19, -7, 0, 0, 0, 0, BOX, &BLUE};

// their names for the Pi ("FX happy ...") and their numbers for the web page (telemetry "fc", app.js FACE_LOOKS)
static const struct { const char *n; const Look *l; } LOOKS[] = {
    {"calm", &CALM}, {"happy", &HAPPY}, {"laugh", &LAUGH}, {"content", &CONTENT}, {"love", &LOVE}, {"stars", &STARS}, {"focus", &FOCUS}, {"brave", &BRAVE},
    {"angry", &ANGRY}, {"sad", &SAD}, {"worried", &WORRIED}, {"surprised", &SURPRISED}, {"scared", &SCARED}, {"dizzy", &DIZZYL}, {"sleepy", &SLEEPY},
    {"asleep", &ASLEEP}, {"bored", &BORED}, {"smug", &SMUG}, {"curious", &CURIOUS}, {"effort", &EFFORT}, {"whee", &WHEE}, {"money", &MONEY}, {"dead", &DEAD},
    {"ouch", &OUCH}, {"green", &GREENL}, {"glad", &GLAD}, {"down", &DOWN}};
static const int LOOK_N = sizeof LOOKS / sizeof *LOOKS;
static int worn = 0;

static Shape shNow = BOX, shWant = BOX;
static float shPhase = 0, blinkT = -1, nextBlink = 2;
static char gl1 = '$', gl2 = '$', glE[2] = {0, 0};                          // letters in the eyes: rolling by, or one per eye
static uint32_t t0 = 0;                   // when the face came up
static float T = 0, dT = 0;               // seconds since then, seconds since the last frame
static float Tp = 0;                      // T of the last frame: "t > 2 && was <= 2" is true exactly once
static float clock_() { return (millis() - t0) / 1000.0f; }                    // T, also between two frames

static void wear(const Look &l) {
  goal[EW0] = goal[EW1] = l.w; goal[EH0] = goal[EH1] = l.h;
  goal[LT0] = goal[LT1] = l.lt; goal[LA0] = goal[LA1] = l.la;
  goal[LB0] = goal[LB1] = l.lb; goal[LC] = l.lc; goal[PS] = l.ps;
  goal[BY0] = goal[BY1] = l.by; goal[BA0] = goal[BA1] = l.ba; goal[BV] = l.bv;
  goal[MW] = l.mw; goal[MK] = l.mk; goal[MO] = l.mo;
  goal[TEETH] = l.teeth; goal[TONGUE] = l.tongue; goal[GRIT] = l.grit;
  goal[CR] = l.c->r; goal[CG] = l.c->g; goal[CB] = l.c->b;
  goal[STICK] = goal[MT] = goal[MX] = goal[WAVE] = goal[CHEEK] = goal[CROSSE] = goal[ROT] = goal[FX] = goal[FY] = goal[PX] = goal[PY] = goal[GAP] = 0;
  goal[GLOW] = goal[MA] = 1;
  goal[EX] = 62;
  goal[EY0] = goal[EY1] = 0;
  shWant = l.shape;
  glE[0] = glE[1] = 0;
  for (int i = 0; i < LOOK_N; i++) if (LOOKS[i].l == &l) worn = i;
}
static void paintIn(const Col &c) { goal[CR] = c.r; goal[CG] = c.g; goal[CB] = c.b; }
static void lookAt(float x, float y) { goal[PX] = clampf(x, -1, 1); goal[PY] = clampf(y, -1, 1); goal[FX] += x * 9; goal[FY] += y * 6; }
static void blink() { if (blinkT < 0) blinkT = 0; }
static void kick(int v, float speed) { vel[v] += speed; }

// ------------------------------------------------------------- particles ---
static Part *spawn(Kind k, float x, float y, float vx, float vy, float size, float life, const Col &c) {
  Part *p = &P[0];
  for (Part &t : P) { if (t.k == K_NONE) { p = &t; break; } if (t.age / t.life > p->age / p->life) p = &t; }
  *p = {k, x, y, vx, vy, 0, size, 0, 0, 0, 0, life, rf(0, 6), 1, c, 0, 0, 0, 0};
  return p;
}
static int count(Kind k) { int n = 0; for (Part &p : P) n += p.k == k; return n; }
static void gone(Kind k) { for (Part &p : P) if (p.k == k) p.k = K_NONE; }
static bool every(float s) { return floorf(T / s) != floorf(Tp / s); }
static void hearts(int n) { while (n--) spawn(K_HEART, rf(40, 280), rf(170, 235), rf(-12, 12), rf(-75, -40), rf(7, 13), rf(1.4f, 2.4f), PINK)->grow = 1; }
static void confetti(int n) {
  static const Col *C[] = {&AMBER, &RED, &CYAN, &PINK, &GREEN, &VIOLET, &WHITE};
  while (n--) { Part *p = spawn(K_CONF, rf(0, 320), rf(-30, -6), rf(-20, 20), rf(50, 110), rf(4, 7), 3.2f, *C[ri(0, 6)]); p->g = 40; p->vr = rf(-4, 4); }
}
static void sparks(float x, float y, int n, const Col &c, float v = 120) {
  while (n--) { float a = rf(0, 6.28f), s = rf(.4f, 1) * v; Part *p = spawn(K_SPARK, x, y, cosf(a) * s, sinf(a) * s, rf(7, 13), rf(.5f, .9f), c); p->grow = -9; p->vr = rf(-3, 3); }
}
static void sweat() { spawn(K_DROP, rf(0, 1) < .5f ? rf(18, 34) : rf(286, 302), rf(36, 60), rf(-3, 3), 26, rf(5, 7), 1.5f, hex(0x7FD4FF))->g = 90; }
static void moveParts(float dt) {
  for (Part &p : P) {
    if (p.k == K_NONE) continue;
    p.age += dt;
    p.vy += p.g * dt;
    p.x += p.vx * dt;
    p.y += p.vy * dt;
    if (p.k == K_HEART || p.k == K_NOTE || p.k == K_ZED) p.x += sinf(p.age * 4 + p.wob) * 16 * dt;
    if (p.k == K_NOTE || p.k == K_ZED) p.rot = sinf(p.age * 3 + p.wob) * .25f;
    p.rot += p.vr * dt;
    p.size = max(p.size + p.grow * dt, .5f);
    p.a = clamp01((p.life - p.age) * 3) * (p.k == K_RING ? .8f : 1);
    if (p.age > p.life || p.y > 262 || p.x < -30 || p.x > 350) p.k = K_NONE;
  }
}

// --------------------------------------------------------------- caption ---
static char capText[40] = "";
static float capAt = -100, capLen = 0;
static bool quietNow = false;             // during a run it doesn't talk
static bool gymTalk = false;              // it is training: the Pi gives every line a voice
static void tell(const char *t) {         // the Pi gives it a voice (loudspeaker): what it says and in which mood
  char b[84];
  int k = snprintf(b, sizeof b, "{\"say\":\"");
  for (; *t && k < (int)sizeof b - 20; t++) b[k++] = *t == '"' || *t == '\\' ? '\'' : (uint8_t)*t < 32 || (uint8_t)*t > 126 ? ' ' : *t;
  snprintf(b + k, sizeof b - k, "\",\"m\":%d%s}", worn, gymTalk ? ",\"g\":1" : "");
  Comms::event(b);
}
static void say(const char *t, float s = 2.2f, bool quiet = false) {
  if (!strcmp(capText, t) && T - capAt <= capLen) { capLen = max(capLen, T - capAt + s); return; }    // the same again: stays, isn't typed again
  strlcpy(capText, t, sizeof capText);
  capAt = T;
  capLen = s;
  if (!quiet && !quietNow) tell(capText);
}
static float talkOpen() {                 // how far the mouth is open while it talks, -1 = it doesn't
  float t = T - capAt;
  int n = strlen(capText), i = (int)(t * 15);                     // about 15 letters a second
  if (!n || i >= n || t > capLen) return -1;
  char c = capText[i];
  if (!isalnum((uint8_t)c)) return 1;                             // a pause between the words
  return strchr("mbpMBP", c) ? 0 : strchr("oOuUwW", c) ? 9 + 5 * fabsf(sinf(t * 15)) : 6 + 13 * fabsf(sinf(t * 16.5f));
}
static void sayf(float s, const char *f, ...) {
  char b[40];
  va_list v;
  va_start(v, f);
  vsnprintf(b, sizeof b, f, v);
  va_end(v);
  say(b, s);
}
static void hush() { if (T - capAt < capLen - .3f) capLen = T - capAt + .3f; }

// =================================================================== BRAIN ==
static bool active = false;
static uint32_t lastMs = 0, frameMs = 0;

// what the Pi says about the run
enum Word : uint8_t { W_IDLE, W_START, W_FOLLOW, W_NEAR, W_UP, W_DOWN, W_GREEN, W_CORNER, W_GAP, W_SEARCH, W_BACK, W_OBST, W_AROUND, W_STUCK, W_GOAL, W_FINISH, W_LOST, W_STOP,
                      W_ERROR, W_EVAC, W_VICTIM, W_AIM, W_APPROACH, W_GRAB, W_GOT, W_MISSED, W_CARRY, W_DROP, W_EXIT, W_COUNT };
static const char *WORD[W_COUNT] = {"idle", "start", "follow", "near", "up", "down", "green", "corner", "gap", "search", "back", "obstacle", "around", "stuck", "goal", "finish",
                                    "lost", "stop", "error", "evac", "victim", "aim", "approach", "grab", "got", "missed", "carry", "drop", "exit"};
static Word word = W_IDLE, wordBefore = W_IDLE;
static int wa = 0, wb = 0;                // its numbers: side / angle / seconds
static float wordT = -100;                // when it started (T)
static bool newWord = false, newReact = false, newAct = false;                // true in the first frame of a word / reaction / act
static uint32_t piAt = 0, wordMs = 0;
static int greens = 0;
static bool running() { return word >= W_START && word <= W_GOAL ? true : word == W_EVAC || word == W_VICTIM || word == W_CARRY || word == W_DROP || word == W_EXIT; }
static bool ended() { return word >= W_FINISH && word <= W_ERROR; }
static bool picking() { return word >= W_AIM && word <= W_MISSED; }

// a short reaction that covers everything else
enum React : uint8_t { R_NONE, R_POKE, R_POKE_EYE, R_TICKLE, R_PET, R_GRUMPY, R_FURIOUS, R_BUMP, R_SHAKEN, R_LIFTED, R_OOPS, R_ARM, R_DISARM, R_HELLO, R_PHEW, R_WAKE, R_FOUND,
                       R_JACK, R_DIZZY, R_SHOW };
static React react = R_NONE;
static float reactT = 0, reactEnd = 0;
static int reactA = 0;
static bool freshReact = false, freshWord = false, freshAct = false;

// Its mood: -1 = miserable ... +1 = over the moon. Things that happen push it, a minute or two later it is back to normal.
static float joy = 0;
static void feelGood(float d) { joy = clampf(joy + d, -1, 1); }
static void doReact(React r, float s, int a = 0) {
  react = r; reactT = clock_(); reactEnd = reactT + s; reactA = a; freshReact = true;
  switch (r) {
    case R_PET: feelGood(.12f); break;
    case R_TICKLE: case R_HELLO: case R_FOUND: feelGood(.15f); break;
    case R_POKE_EYE: case R_BUMP: case R_LIFTED: feelGood(-.08f); break;
    case R_GRUMPY: feelGood(-.25f); break;
    case R_FURIOUS: feelGood(-.7f); break;
    case R_JACK: feelGood(.8f); break;
    case R_OOPS: feelGood(-.3f); break;
    default: break;
  }
}

// things that happen while nothing happens
enum Act : uint8_t { A_NONE, A_LOOK, A_WINK, A_YAWN, A_SNEEZE, A_FLY, A_BUBBLE, A_SHADES, A_PEEK, A_SLOTS, A_WHISTLE, A_HICCUP, A_THINK, A_LOVE, A_STRETCH, A_BALL,
                     A_PONG, A_SCAN, A_STACHE, A_SHEEP, A_LIFTOFF, A_READ, A_LASER, A_HUM, A_SNOW, A_BENCH, A_CURLS, A_PUSHUP, A_FLEX, A_SIXSEVEN, A_COUNT };
static Act act = A_NONE;
static uint8_t lastActs[9];                // not again too soon
static float actT = 0, actNext = 3, idleT = 0, sleptT = 0;      // sleptT: idleT when it fell asleep
static bool asleep = false;
static int blNow = -1;                    // brightness of the screen now
static float gazeX = 0, gazeY = 0, gazeNext = 0;

static float pokeT = -100, petX = 0, petY = 0, petSum = 0;
static int pokes = 0;
static int ballX = -1, ballCm = -1;
static uint32_t ballMs = 0;
static int bpm = 0;
static uint32_t beatMs0 = 0, songMs = 0;
static uint32_t jackMs = 0;
static bool jackMega = false, jackOver = false, jackSpun = false, jackParty = false;
static float flyX = 160, flyY = 60;
static uint32_t noteWas = 0;
static float sing = 0, beatPulse = 0;

static bool oldSong() { return bpm > 0 && millis() - songMs < 6000; }      // FS lines: a Pi without beats.py
static bool song() { return Beat::live() || oldSong(); }

// what the camera sees (see.py on the Pi): something moves or somebody is there, and how bright it is
static float seeX = 0, seeY = 0, seeS = 0, noticeT = -100;
static uint32_t seeMs = 0, lightMs = 0;
static int light = 50;                    // 0 = pitch dark, 100 = bright
static bool snowing = false, noBlink = false;
static bool sees() { return seeMs && millis() - seeMs < 900; }
void onGaze(char *s) {                    // "FG <x 0..100 | -1> [y] [how much 0..100]"
  char *e;
  int x = strtol(s, &e, 10), y = strtol(e, &e, 10), k = strtol(e, nullptr, 10);
  if (x < 0) { seeMs = 0; return; }
  if (!sees()) noticeT = clock_();
  seeX = clampf((x - 50) / 42.0f, -1, 1);
  seeY = clampf((y - 50) / 50.0f, -1, 1);
  seeS = clamp01(k / 100.0f);
  seeMs = millis() | 1;
}
void onLight(char *s) {                   // "FL <0..100> [1 = winter]"
  char *e;
  light = constrain((int)strtol(s, &e, 10), 0, 100);
  snowing = strtol(e, nullptr, 10) == 1;
  lightMs = millis() | 1;
}
// a reaction played by the Pi: "FX <look> <ms> <effects | -> [#rrggbb] [text]"
static const Look *showLook = &CALM;
static char showFx[16] = "", showEyes[3] = "", showText[40] = "";
static bool showTint = false;
static Col showCol = {0, 0, 0};

void onHello() { if (active && !running() && react == R_NONE) doReact(R_HELLO, 2.6f); }
void onBall(char *s) {
  char *e;
  int x = strtol(s, &e, 10);
  ballX = x < 0 ? -1 : min(x, 100);
  ballCm = e == s ? -1 : strtol(e, nullptr, 10);
  ballMs = millis();
}
void onBeat(char *s) {
  char *e;
  int b = constrain((int)strtol(s, &e, 10), 0, 300);
  uint32_t at = millis() + constrain((int)strtol(e, nullptr, 10), 0, 5000);       // the next beat
  if (b && b == bpm && oldSong()) {          // the same song goes on (a line comes every second): keep counting, correct the rest
    float len_ = 60000.0f / b;
    at -= (int32_t)lroundf(roundf((int32_t)(at - beatMs0) / len_) * len_);
  }
  bpm = b;
  beatMs0 = at;
  songMs = millis();
}
bool piTalks() { return piAt && millis() - piAt < 4000; }

void onPi(char *s, bool guess) {
  char w[12];
  int k = 0;
  while (*s == ' ') s++;
  while (*s && *s != ' ' && k < 11) w[k++] = *s++;
  w[k] = 0;
  char *e;
  int a = strtol(s, &e, 10), b = strtol(e, nullptr, 10);
  if (!guess) piAt = millis();
  for (int i = 0; i < W_COUNT; i++) {
    if (strcmp(w, WORD[i])) continue;
    if (word == i && wa == a) { wordMs = millis(); return; }      // repeated to be sure it arrived
    wordBefore = word;
    word = (Word)i;
    wa = a; wb = b;
    wordT = clock_();
    freshWord = true;
    wordMs = millis();
    if (word == W_START) greens = 0;
    if (word == W_GREEN) greens++;
    if (word == W_FINISH) joy = 1;
    if (word == W_LOST || word == W_ERROR) joy = -.9f;
    if (word == W_GOT) feelGood(.5f);
    if (word == W_MISSED) feelGood(-.4f);
    if (active && (running() || picking()) && react != R_OOPS && react != R_POKE) react = R_NONE;
    if (word == W_FOLLOW && (wordBefore == W_SEARCH || wordBefore == W_BACK)) doReact(R_FOUND, 1.2f);
    if (word == W_FOLLOW && (wordBefore == W_AROUND || wordBefore == W_STUCK || wordBefore == W_UP)) doReact(R_PHEW, 1.4f);
    return;
  }
}

void jackpot(bool mega) {
  jackMs = millis() | 1;
  jackMega = mega;
  jackOver = jackSpun = jackParty = false;
  if (active) doReact(R_JACK, 1.8f);
}
bool jackpotOver() { return jackOver; }
void oops(const char *t) {
  if (!active) return;
  doReact(R_OOPS, 4);
  say(t, 4);
}

void onShow(char *s) {
  if (!active || running() || picking() || Show::partyOn() || Show::spinning() || react == R_OOPS || react == R_JACK || react == R_DIZZY || react == R_PET || react == R_TICKLE) return;
  char *w[4] = {nullptr};
  for (int i = 0; i < 3; i++) {                                   // look, ms, effects
    while (*s == ' ') s++;
    if (!*s) break;
    w[i] = s;
    while (*s && *s != ' ') s++;
    if (*s) *s++ = 0;
  }
  if (!w[1]) return;
  const Look *l = nullptr;
  for (const auto &k : LOOKS) if (!strcmp(k.n, w[0])) l = k.l;
  if (!l) return;
  while (*s == ' ') s++;
  showLook = l;
  showTint = false;
  if (*s == '#' && strlen(s) >= 7) {
    char h[7];
    memcpy(h, s + 1, 6);
    h[6] = 0;
    showCol = hex(strtoul(h, nullptr, 16));
    showTint = true;
    s += 7;
    while (*s == ' ') s++;
  }
  strlcpy(showText, s, sizeof showText);
  showEyes[0] = 0;
  char *q = w[2] ? strchr(w[2], '=') : nullptr;                   // "=HI": letters instead of eyes
  if (q) { *q++ = 0; strlcpy(showEyes, q, sizeof showEyes); }
  strlcpy(showFx, w[2] && *w[2] != '-' ? w[2] : "", sizeof showFx);
  asleep = false;
  idleT = clock_();
  if (act != A_NONE) { for (Part &p : P) if (p.k == K_FLY || p.k == K_BUBBLE || p.k == K_SNOW) p.k = K_NONE; act = A_NONE; }
  actNext = clock_() + 6;
  doReact(R_SHOW, clampf(atoi(w[1]) / 1000.0f, .3f, 12));
  if (l == &LOVE || l == &LAUGH || l == &STARS || l == &HAPPY) feelGood(.08f);
}

// ----------------------------------------------------------- the reactions ---
static bool fx(char c) { return strchr(showFx, c) != nullptr; }
static void showFace(float t, bool first) {
  wear(*showLook);
  if (showTint) paintIn(showCol);
  if (showEyes[0]) { shWant = GLYPH; glE[0] = showEyes[0]; glE[1] = showEyes[1] ? showEyes[1] : showEyes[0]; goal[EW0] = goal[EW1] = 78; goal[EH0] = goal[EH1] = 96; }
  float left = reactEnd - T;
  if (fx('l') && sees()) lookAt(seeX, seeY);
  if (fx('x')) { goal[CROSSE] = 1; goal[PY] = .5f; }
  if (fx('n')) goal[FY] += fabsf(sinf(t * 6.5f)) * 11 * clamp01(left);                    // nods
  if (fx('k')) { goal[FX] += sinf(t * 9) * 15 * clamp01(left); goal[ROT] += sinf(t * 9) * .04f; }   // shakes its head
  if (fx('i')) goal[ROT] += (reactA ? -.13f : .13f) * clamp01(t * 3);                    // head to one side
  if (fx('j') && first) kick(FY, -430);
  if (fx('t')) goal[FX] += sinf(t * 47) * 3;
  if (fx('u')) goal[CHEEK] = .9f;
  if (fx('e')) { goal[EH0] += 14; goal[EH1] += 14; goal[PS] *= .8f; }
  if (fx('g')) goal[STICK] = 1;
  if (fx('r')) goal[WAVE] = 1;
  if (fx('v')) noBlink = true;
  if (fx('d')) goal[SHADES] = left > .7f ? 1 : 0;
  if (fx('a')) goal[STACHE] = left > .5f ? 1 : 0;
  if (fx('p')) goal[FY] += sinf(T * 24) * 1.2f;
  if (fx('f')) {                                                  // flinches: pulls its head back
    float k = expf(-t * 2.4f);
    for (int i : {EW0, EW1, EH0, EH1}) goal[i] *= 1 - .34f * k;
    goal[EX] = 62 - 14 * k;
    goal[FY] -= 16 * k;
    goal[MW] *= 1 - .3f * k;
  }
  if (fx('o') && t > .35f && t < 1) { goal[LT1] = .52f; goal[LB1] = .42f; goal[CHEEK] = .5f; }
  if (fx('w') && every(.4f)) sweat();
  if (fx('h') && every(.32f)) hearts(1);
  if (fx('z') && every(1.2f)) spawn(K_ZED, 226, 74, 14, -24, 6, 3, VIOLET)->grow = 5;
  if (fx('m') && every(.45f)) spawn(K_NOTE, ri(0, 1) ? rf(24, 60) : rf(260, 296), 180, rf(-10, 10), -50, rf(9, 12), 2, ri(0, 1) ? CYAN : AMBER);
  if (fx('q') && (first || every(1.1f))) spawn(K_ASK, rf(250, 286), 52, rf(-6, 10), -20, 12, 1.4f, AMBER);
  if (!first) return;
  if (fx('b')) spawn(K_BANG, 288, 62, 0, -8, 15, 1.3f, RED);
  if (fx('s')) sparks(160, 60, 9, GOLD, 170);
  if (fx('c')) confetti(14);
  if (*showText) say(showText, clampf(left, .8f, 10), true);
}

static bool reacting() {                  // true = it decides the face now
  if (freshReact) { newReact = true; freshReact = false; }
  if (react == R_NONE) return false;
  if (T > reactEnd) { react = R_NONE; return false; }
  float t = T - reactT;
  bool first = newReact;
  switch (react) {
    case R_POKE:
      wear(t < .25f ? SURPRISED : CURIOUS);
      lookAt((petX - 160) / 120, (petY - 110) / 90);
      break;
    case R_POKE_EYE:                      // poked in one eye: that one shuts
      wear(WORRIED);
      goal[reactA ? LT1 : LT0] = .5f; goal[reactA ? LB1 : LB0] = .4f;
      goal[reactA ? EH1 : EH0] = 60;
      goal[MK] = -10; goal[ROT] = reactA ? .05f : -.05f; goal[FX] = reactA ? -12 : 12;
      if (first) say(ri(0, 1) ? "Ow! My eye!" : "Hey, that's my eye", 1.6f);
      break;
    case R_TICKLE:
      wear(LAUGH);
      goal[FX] = sinf(t * 26) * 5; goal[CHEEK] = .8f; goal[MO] = 30 + sinf(t * 30) * 8;
      if (first) say("Hihihi", 1.2f);
      break;
    case R_PET:                           // stroked: purrs
      wear(CONTENT);
      goal[CHEEK] = .9f; goal[ROT] = clampf((petX - 160) / 900, -.12f, .12f);
      goal[FY] = sinf(T * 24) * 1.2f + 3; goal[FX] = (petX - 160) * .08f;
      if (every(.45f)) hearts(1);
      if (first || every(1)) Comms::event("{\"snd\":\"purr\"}");              // the Pi has a loudspeaker
      break;
    case R_GRUMPY:
      wear(BORED);
      goal[LA0] = goal[LA1] = .2f; goal[BA0] = goal[BA1] = .3f; goal[MK] = -8;
      lookAt(sinf(t * 2) > 0 ? .5f : -.5f, 0);
      if (first) say(ri(0, 1) ? "Are you done?" : "I'm not a button", 2);
      break;
    case R_FURIOUS:
      wear(ANGRY);
      goal[FX] = sinf(t * 47) * 3;
      if (every(.3f)) spawn(K_PUFF, ri(0, 1) ? rf(24, 40) : rf(280, 296), 60, rf(-14, 14), -50, 6, .9f, hex(0x9A8F98))->grow = 9;
      if (first) say("STOP. POKING. ME.", 2.4f);
      break;
    case R_BUMP:
      wear(OUCH);
      goal[FY] = 6 * expf(-t * 5) * sinf(t * 40); goal[FX] = 8 * expf(-t * 4) * sinf(t * 35);
      if (first) { sparks(160, 60, 6, GOLD); say(ri(0, 2) ? "Ouch!" : "Who put that there?", 1.3f); }
      break;
    case R_SHAKEN:
      wear(DIZZYL);
      goal[WAVE] = 1; goal[ROT] = sinf(t * 5) * .10f; goal[FX] = sinf(t * 3.3f) * 10;
      if (every(.5f)) spawn(K_STAR, 160 + cosf(T * 5) * 70, 30, cosf(T * 5) * 30, 6, 8, .9f, GOLD)->vr = 5;
      if (first) say("Everything is spinning", 2.2f);
      break;
    case R_LIFTED:
      wear(SCARED);
      goal[FX] = sinf(t * 50) * 2.4f;
      lookAt(clampf(Imu::roll() / 40, -1, 1), .7f);
      if (first) say(ri(0, 1) ? "Whoa! Put me down!" : "I can see my house!", 2.2f);
      break;
    case R_OOPS:
      wear(DEAD);
      goal[FX] = t < .5f ? sinf(t * 70) * 7 : 0;
      goal[ROT] = .05f;
      if (every(.35f) && t < 3) spawn(K_PUFF, rf(110, 210), 40, rf(-10, 10), -40, 7, 1.2f, hex(0x6A6570))->grow = 11;
      break;
    case R_ARM:                           // power on: the eyes light up
      wear(BRAVE);
      if (t < .25f) { goal[EH0] = goal[EH1] = 6; paintIn(WHITE); }
      if (t > .25f && Tp - reactT <= .25f) { sparks(98, 96, 5, AMBER, 150); sparks(222, 96, 5, AMBER, 150); }
      if (first) say("Power! I'm armed", 1.8f);
      break;
    case R_DISARM:
      wear(CALM);
      goal[LT0] = goal[LT1] = .3f; goal[MK] = 6; goal[FY] = 5;
      if (first) say("Relaxing", 1.3f);
      break;
    case R_HELLO:
      wear(t < 1.4f ? HAPPY : LAUGH);
      goal[ROT] = sinf(t * 7) * .06f; goal[CHEEK] = .6f;
      if (first) say("Oh, hi! Nice of you to look in", 2.4f);
      break;
    case R_PHEW:
      wear(CONTENT); paintIn(CYAN);
      goal[MO] = 9; goal[MW] = 11; goal[MK] = 0; goal[FY] = 4;
      if (first) { spawn(K_PUFF, 180, 190, 40, -8, 5, .9f, hex(0xBFD8E8))->grow = 10; say("Phew", 1.1f); }
      break;
    case R_WAKE:
      wear(t < .35f ? SURPRISED : reactA ? CURIOUS : CALM);
      if (reactA) { goal[LT0] = goal[LT1] = .34f * clamp01(2.2f - t); lookAt(seeX, seeY); }
      if (first) { blink(); if (reactA) say(ri(0, 1) ? "Hm? Who's there?" : "I wasn't sleeping!", 2.2f); }
      break;
    case R_FOUND:
      wear(HAPPY);
      goal[MO] = 18; goal[FY] = -8;
      if (first) { sparks(160, 40, 6, CYAN, 130); say("Found it!", 1.4f); }
      break;
    case R_JACK:                          // the reels stop: seven, seven, big grin
      wear(MONEY);
      gl1 = gl2 = jackMega ? '7' : '$';
      shPhase = 0;
      goal[EH0] = goal[EH1] = 96 + 12 * sinf(t * 9); goal[FY] = -fabsf(sinf(t * 7)) * 12; goal[CHEEK] = .6f;
      if (first) { say(jackMega ? "MEGA JACKPOT!!" : "JACKPOT!", 3); confetti(14); }
      if (every(.09f)) { Part *p = spawn(K_COIN, rf(20, 300), -10, rf(-20, 20), rf(40, 90), rf(8, 12), 2.6f, GOLD); p->g = 160; }
      break;
    case R_DIZZY:                         // after the 360s
      if (t < 2.6f) {
        wear(DIZZYL);
        goal[WAVE] = 1; goal[ROT] = sinf(t * 4) * .13f * (1 - t / 4); goal[FX] = sinf(t * 2.7f) * 14;
        if (every(.45f)) spawn(K_STAR, 160 + cosf(T * 5) * 80, 26, cosf(T * 5) * 30, 5, 8, .9f, GOLD)->vr = 5;
        if (first) say("Again! Again!", 2.4f);
      } else {
        wear(LAUGH);
        goal[CHEEK] = .7f; goal[FY] = -fabsf(sinf(t * 8)) * 6;
      }
      break;
    case R_SHOW: showFace(t, first); break;
    default: return false;
  }
  return true;
}

// ----------------------------------------------------------------- the run ---
static void steerLook(float k = 1) {      // eyes and head go where the robot goes
  float l = Motors::outputPct(MOTOR_LEFT_CH), r = Motors::outputPct(MOTOR_RIGHT_CH), turn = clampf((l - r) / 90, -1, 1), fwd = (l + r) / 2;
  goal[PX] = clampf(goal[PX] + turn * k, -1, 1);
  goal[FX] += turn * 13 * k;
  goal[ROT] += turn * .07f * k;
  goal[MX] += turn * 10 * k;
  if (fwd < -12) { goal[LA0] = goal[LA1] = -.12f; goal[PY] = .5f; }          // backwards: careful
  if (fwd > 62) {                                                           // fast: eyes narrow, wind
    goal[LT0] += .07f; goal[LT1] += .07f; goal[LB0] += .06f; goal[LB1] += .06f;
    if (every(.16f)) spawn(K_STREAK, ri(0, 1) ? rf(6, 40) : rf(280, 314), -4, 0, rf(330, 430), rf(7, 13), .8f, mix(BACK, CYAN, .45f))->rot = 1.5708f;
  }
}
static void chevrons(float dir) { goal[CHEVA] = 1; F.chev.dir = dir; }
static void square(float side) {                                  // the green square it saw, next to that eye
  if (newWord) {
    gone(K_SQUARE);
    Part *p = spawn(K_SQUARE, 160 + side * 138, 182, 0, 0, 2, 1.7f, GREEN);
    p->grow = 60;
  }
  for (Part &p : P) if (p.k == K_SQUARE) { if (p.size > 13) { p.size = 13; p.grow = 0; } p.rot = sinf(p.age * 9) * .12f; }
}

static void runFace() {
  float t = T - wordT;
  bool first = newWord;
  if (word == W_FOLLOW || word == W_NEAR) {
    // gets more confident while it goes well
    wear(t < 5 ? FOCUS : t < 14 ? BRAVE : SMUG);
    if (t > 14) { paintIn(CYAN); goal[LT1] = .16f; goal[BY1] = -8; }
    goal[SHADES] = t > 22 && word == W_FOLLOW ? 1 : 0;            // very well: sunglasses
    if (t > 22 && t < 25) say("Too easy", 2);
    steerLook();
    if (word == W_NEAR) {                                         // a green square is coming: a look at it
      goal[PX] = clampf(goal[PX] + wa * .8f, -1, 1); goal[PY] = -.3f;
      goal[wa < 0 ? BY0 : BY1] = -12; goal[EH0] = goal[EH1] = 92;
      paintIn(mix(CYAN, GREEN, .6f));
      if (first) say("Hm, green...", 1.2f);
    }
    return;
  }
  switch (word) {
    case W_START:
      if (t < .5f) { wear(CALM); goal[EH0] = goal[EH1] = 8; goal[EW0] = goal[EW1] = 88; paintIn(WHITE); }
      else {
        wear(BRAVE);
        goal[FY] = -fabsf(sinf(t * 6)) * 5; goal[MO] = 10; goal[TEETH] = 1;
        if (Tp - wordT < .5f) { say("Let's go!", 2); sparks(98, 96, 6, AMBER, 170); sparks(222, 96, 6, AMBER, 170); }
      }
      break;
    case W_UP:
      wear(EFFORT);
      goal[FY] = 6 + sinf(T * 38) * 1.5f; goal[ROT] = .04f * sinf(T * 6);
      if (every(.5f)) sweat();
      if (newWord) say("Uphill... push!", 2);
      steerLook(.5f);
      break;
    case W_DOWN:
      wear(WHEE);
      goal[FY] = -8 + sinf(T * 11) * 5; goal[ROT] = sinf(T * 6) * .06f;
      if (newWord) say("Wheeee!", 2);
      steerLook(.5f);
      break;
    case W_GREEN:
      if (wa == 2) {                                              // dead end: shock, then round it goes
        wear(t < .9f ? SURPRISED : DIZZYL);
        paintIn(GREEN);
        if (first) { say("Double green! Turn round", 2.6f); sparks(160, 96, 8, GREEN, 170); }
        square(-1);
        if (first) { Part *p = spawn(K_SQUARE, 298, 182, 0, 0, 2, 1.7f, GREEN); p->grow = 60; }
        goal[ROT] = t > .9f ? sinf(t * 5) * .1f : 0;
        chevrons(2);
      } else {
        wear(GREENL);
        square(wa);
        lookAt(wa * .95f, .05f);
        goal[ROT] = wa * .10f; goal[FX] = wa * 16;
        goal[wa < 0 ? BY0 : BY1] = -16; goal[wa < 0 ? EH0 : EH1] = 104;
        if (t > .9f) { goal[MO] = 0; goal[MK] = 14; }
        chevrons(wa);
        if (first) { say(wa < 0 ? "Green! Going left" : "Green! Going right", 2.2f); sparks(wa < 0 ? 98 : 222, 96, 7, GREEN, 150); }
      }
      break;
    case W_CORNER: {
      float s = wa < 0 ? -1 : 1;
      wear(BRAVE);
      lookAt(s * .9f, .1f);
      goal[ROT] = s * .11f; goal[FX] = s * 15; goal[LT0] = goal[LT1] = .18f;
      chevrons(s);
      if (first) sayf(1.9f, "Corner: %s %d\xB0", wa < 0 ? "left" : "right", abs(wa));
      break;
    }
    case W_GAP:
      wear(CURIOUS);
      goal[LT0] = .26f; goal[EH1] = 100; goal[PY] = -.25f; goal[MW] = 9; goal[MO] = 8;
      goal[FY] = -4;
      if (first) say("No line? Straight on...", 1.8f);
      break;
    case W_SEARCH:
    case W_BACK: {
      wear(WORRIED);
      float a = sinf(t * 2.6f);
      lookAt(a * .95f, .35f - .5f * fabsf(cosf(t * 1.3f)));
      goal[WAVE] = .7f;
      if (every(.9f)) { Part *p = spawn(K_ASK, 160 + a * 120, 44, rf(-8, 8), -22, 12, 1.4f, AMBER); p->rot = a * .3f; }
      if (first) say(word == W_BACK ? "Back a bit..." : "Where is the line?", 2.6f);
      steerLook(.4f);
      break;
    }
    case W_OBST:
      if (t < .9f) {
        wear(SURPRISED);
        paintIn(RED);
        if (first) { say("Obstacle!", .9f); Part *p = spawn(K_BANG, 160, 46, 0, 0, 5, 1, RED); p->grow = 60; }
        for (Part &p : P) if (p.k == K_BANG && p.size > 20) { p.size = 20; p.grow = 0; }
        break;
      }
      // fall through: sneak round it
    case W_AROUND: {
      wear(SMUG);
      paintIn(AMBER);
      float s = wa < 0 ? -1 : 1;
      goal[LT0] = goal[LT1] = .42f; goal[LB0] = goal[LB1] = .14f;
      goal[PX] = (word == W_AROUND ? -s : s) * .7f;
      goal[FY] = 6 + sinf(T * 5) * 3; goal[MW] = 14; goal[MK] = 0;
      if (word == W_AROUND) { if (first) say("Back to the line", 1.8f); }
      else if (t < 3) say(s < 0 ? "Sneaking round, left" : "Sneaking round, right", 2);
      steerLook(.6f);
      break;
    }
    case W_STUCK:
      wear(EFFORT);
      goal[FX] = sinf(T * 44) * 2.5f; goal[CHEEK] = .9f;
      if (every(.4f)) sweat();
      if (first) say("Stuck! Pushing harder", 2.4f);
      break;
    case W_GOAL:
      wear(t < .4f ? SURPRISED : STARS);
      goal[FY] = -fabsf(sinf(t * 7)) * 10;
      if (first) { say("RED = GOAL!", 3); confetti(16); }
      if (every(.35f)) confetti(3);
      break;
    case W_EVAC:
    case W_VICTIM: {
      wear(CURIOUS);
      paintIn(word == W_VICTIM ? PINK : CYAN);
      float a = sinf(t * 1.9f);
      lookAt(a, .2f);
      goal[a < 0 ? EH0 : EH1] = 102;
      if (first) say(word == W_EVAC ? "The rescue zone. Careful" : wa ? "Looking for the black ball" : "Looking for a silver ball", 2.6f);
      steerLook(.4f);
      break;
    }
    case W_CARRY:
      wear(HAPPY);
      goal[CHEEK] = .7f; goal[FY] = sinf(T * 6) * 3;
      if (first) say("Hold on, little one", 2.2f);
      steerLook(.7f);
      break;
    case W_DROP:
      wear(LOVE);
      goal[FY] = 6;
      if (first) { say("Safe!", 2.4f); hearts(6); }
      break;
    case W_EXIT:
      wear(FOCUS);
      lookAt(sinf(t * 1.7f) * .8f, -.2f);
      if (first) say("And now... the exit", 2);
      steerLook(.4f);
      break;
    default: wear(FOCUS); break;
  }
}

static void endFace() {                   // how the run went
  float t = T - wordT;
  bool first = newWord;
  switch (word) {
    case W_FINISH:
      if (t < 5) { wear(STARS); goal[FY] = -fabsf(sinf(t * 6)) * 11; if (every(.3f)) confetti(3); }
      else { wear(SMUG); goal[SHADES] = 1; goal[MK] = 16; }
      static int best = 0;                // best time since it was switched on
      static bool pr;
      if (first) {
        pr = wa > 0 && best && wa < best;
        if (wa > 0 && (!best || wa < best)) best = wa;
        if (pr) sayf(6, "%d s! New PR!", wa); else if (wa > 0) sayf(6, "Done in %d s!", wa); else say("Done!", 5);
        confetti(14);
      }
      if (pr && t > 1.2f && t < 7.6f) gym = {GY_ARMS, .5f + .45f * sinf(t * 5), t < 7 ? ease((t - 1.2f) / .6f) : 1 - ease((t - 7) / .6f), 0, 0, 0};
      break;
    case W_LOST:
      wear(SAD);
      goal[PY] = .5f; goal[FY] = 6;
      if (every(1.1f)) { spawn(K_DROP, ri(0, 1) ? 84 : 236, 140, 0, 14, 5, 1.6f, hex(0x7FD4FF))->g = 60; }
      if (first) say("I lost the line. Sorry", 5);
      break;
    case W_ERROR:
      wear(DEAD);
      goal[WAVE] = 1;
      if (first) say("Something went wrong", 5);
      break;
    default:                              // stopped by hand
      wear(t < 1 ? SURPRISED : BORED);
      if (t < 1) goal[MO] = 8;
      else lookAt(.6f, -.2f);
      if (first) say("OK, OK, I stopped", 2.6f);
      break;
  }
}

static void pickFace() {                  // picking up a ball
  float t = T - wordT;
  bool first = newWord;
  switch (word) {
    case W_GRAB: {
      wear(FOCUS);                        // tongue out, very careful
      goal[MW] = 20; goal[MK] = 6; goal[STICK] = 1; goal[MT] = .12f; goal[PY] = .8f;
      goal[LT0] = goal[LT1] = .26f;
      if (first) say("Careful...", 2);
      break;
    }
    case W_GOT:
      wear(t < 2.4f ? STARS : HAPPY);
      goal[FY] = -fabsf(sinf(t * 7)) * 9; goal[CHEEK] = .6f;
      if (first) { say("Got it!", 2.4f); sparks(160, 90, 10, GOLD, 170); }
      break;
    case W_MISSED:
      wear(t < 1.2f ? WORRIED : SAD);
      if (t < 1.2f) lookAt(sinf(t * 9) * .7f, .6f);
      if (first) say("It got away", 2.4f);
      break;
    default:                              // aim, approach: a hunter
      wear(FOCUS);
      paintIn(PINK);
      goal[PS] = 1.25f; goal[LT0] = goal[LT1] = .22f; goal[FY] = 4 + sinf(T * 4) * 2;
      if (ballX >= 0 && millis() - ballMs < 1500) lookAt((ballX - 50) / 45.0f, ballCm > 0 ? clampf(1 - ballCm / 60.0f, -.3f, .8f) : .3f);
      else steerLook();
      if (first) say(word == W_AIM ? "I see you, ball" : "Coming closer...", 2);
      break;
  }
}

// ------------------------------------------------------------------ party ---
static void partyFace() {
  bool spin = Show::spinning(), buzz = Show::partyOn();
  // the buzzer song: the mouth sings every note, the head nods with it
  uint32_t n = Show::noteCount();
  if (buzz && n != noteWas) {
    int hz = Show::noteHz();
    if (hz) { sing = 1; beatPulse = 1; kick(FY, 60); goal[MW] = clampf(38 - hz / 90.0f, 14, 36); }
  }
  noteWas = n;
  float beatS = oldSong() ? 60.0f / bpm : .48f, ph;
  if (oldSong()) { int32_t d = (int32_t)(millis() - beatMs0); ph = max(96.0f, d / 1000.0f / beatS + 96); } else ph = T / beatS;
  float fr = ph - floorf(ph);
  int beat = (int)floorf(ph);
  static int beatWas = 0;
  if (beat != beatWas) { beatWas = beat; if (!buzz) { beatPulse = 1; sing = beat & 1 ? 1 : .5f; } }

  F.li.on = true;
  static const Col *C[] = {&PINK, &CYAN, &AMBER, &VIOLET, &RED, &GREEN};
  Show::Mood m = Show::mood();
  if (frameN % 3 == 0) for (int i = 0; i < 3; i++) {                   // every third picture: a whole screen is a lot to send
    F.li.x[i] = 160 + sinf(T * (.9f + i * .23f) + i * 2.1f) * 150;
    F.li.y[i] = 120 + cosf(T * (.7f + i * .19f) + i * 1.3f) * 100;
    F.li.c[i] = buzz && m == Show::FIRE ? (i ? ORANGE : RED) : buzz && m == Show::OCEAN ? (i ? BLUE : CYAN) : buzz && m == Show::LOVE ? (i ? PINK : RED)
              : buzz && m == Show::POLICE ? (i == 1 ? (fmodf(T, .5f) < .25f ? RED : BACK) : (fmodf(T, .5f) < .25f ? BACK : BLUE)) : *C[(i + (beat >> 3)) % 6];
  }
  goal[BARSA] = .85f;

  if (spin) {                             // the 360s: eyes roll, cheeks fly
    wear(DIZZYL);
    paintIn(GOLD);
    goal[MW] = 40; goal[MO] = 34; goal[TEETH] = 1; goal[TONGUE] = 1; goal[MK] = 8;
    float g = clampf(Imu::present() ? Imu::gz() / 200 : 0, -1, 1);
    goal[FX] = g * 24; goal[ROT] = g * .2f; goal[MX] = g * 14;
    if (every(.12f)) spawn(K_CONF, 160 - g * 160, rf(20, 200), g * 260, rf(-30, 30), 5, 1.4f, *C[ri(0, 5)])->vr = 8;
    sayf(.6f, "360 number %d of %d", Show::spinsDone() + 1, Show::spinsTotal());
    return;
  }
  int scene = (beat / 16) % 7;            // another move every 16 beats
  float up = fabsf(sinf(ph * 3.1416f));
  switch (buzz && m == Show::LOVE ? 1 : buzz && m == Show::CHILL ? 5 : buzz && m == Show::POLICE ? 6 : scene) {
    case 0:                               // nodding, singing
      wear(HAPPY);
      goal[ROT] = beat & 1 ? .11f : -.11f; goal[FY] = up * -10;
      break;
    case 1:
      wear(LOVE);
      goal[EW0] = goal[EW1] = goal[EH0] = goal[EH1] = 78 + 18 * (1 - fr); goal[ROT] = sinf(ph * 1.57f) * .1f;
      if (every(.5f)) hearts(1);
      break;
    case 2:                               // sunglasses, very cool
      wear(SMUG);
      goal[SHADES] = 1; goal[FX] = beat & 1 ? 16 : -16; goal[ROT] = beat & 1 ? .07f : -.07f; goal[MK] = 14;
      break;
    case 3:                               // the eyes jump up and down in turns
      wear(CALM);
      paintIn(*C[beat % 6]);
      goal[beat & 1 ? EH0 : EH1] = 108; goal[beat & 1 ? EH1 : EH0] = 56;
      goal[GAP] = beat & 1 ? 9 : -9; goal[MK] = 16; goal[MW] = 34;
      break;
    case 4:
      wear(STARS);
      goal[FY] = up * -16; goal[ROT] = sinf(ph * 3.1416f) * .08f;
      break;
    case 6:                               // curls to the beat
      if (buzz && m == Show::POLICE) { wear(BRAVE); goal[PX] = beat & 1 ? .9f : -.9f; goal[LT0] = goal[LT1] = .3f; break; }
      wear(beat & 2 ? SMUG : HAPPY);
      { float a = beat & 1 ? 1 - ease(fr * 1.4f) : ease(fr * 1.4f); gym = {GY_DUMB, lerp(174, 100, a), lerp(174, 100, 1 - a), 0, 0, 0}; goal[ROT] = (a - .5f) * -.2f; goal[FX] = (a - .5f) * -16; }
      goal[FY] = up * -8;
      break;
    case 5:                               // chill: eyes closed, swaying
      wear(CONTENT);
      paintIn(VIOLET);
      goal[ROT] = sinf(ph * 1.57f) * .13f; goal[FX] = sinf(ph * 1.57f) * 14; goal[CHEEK] = .5f;
      break;
    default:
      wear(BRAVE);
      goal[PX] = beat & 1 ? .9f : -.9f; goal[LT0] = goal[LT1] = .3f;
      break;
  }
  if (sing > .02f) { goal[MO] = max(goal[MO], 8 + sing * 24); goal[TEETH] = 1; goal[TONGUE] = .8f; }
  if (every(.42f)) spawn(K_NOTE, ri(0, 1) ? rf(20, 60) : rf(260, 300), 200, rf(-10, 10), -55, rf(9, 13), 2.2f, *C[ri(0, 5)]);
  if (every(6) && Show::partyOn()) say(Show::nowPlaying(), 2.6f);
}

// --------------------------------------------------------- a song on the speaker ---
// The Pi has listened to the song (beats.py): it says which of the ten dances fits, the two colours, and when every beat
// comes. What must sit exactly on the beat goes into onBeat_[], on top of the springs: springs are always a bit late.
// Every 16 beats it dances another variation, quiet parts are danced small, and when the song goes off, so does the face.
static float onBeat_[VN], danceIn = 0;        // danceIn: 0..1, how much of onBeat_[] is in the picture
static bool dancing = false;
static char songName[40] = "";
void onSong(const char *name) {           // a long name gets dots, so that it fits on the screen
  strlcpy(songName, name, sizeof songName);
  Glyph g;
  int w = 0;
  for (int i = 0; songName[i]; i++) {
    w += glyphOf(&cp18, songName[i], songName[i + 1], g) ? g.adv : 6;
    if (w > 285 && i > 3 && strlen(name) > (size_t)i + 2) { strlcpy(songName + i, "...", sizeof songName - i); break; }
  }
}

static float hit(float fr, float k = 5) { return expf(-fr * k); }                      // 1 on the beat, then it fades

// Whatever it dances: on every beat the whole face jumps at you, and a big bass hit really hits it. It ducks just before, then
// eyes and mouth fly open, it shakes, a ring runs outwards. Before a drop (the bass comes back after a break) it holds its breath.
static float bangT = -100;
static void punch(float pop, int side, bool drop, const Col &c0, const Col &c1, float &open) {
  static float was = 99;
  if (drop) noBlink = true;
  float in = Beat::hitIn() - .02f;        // the screen needs a moment until the picture is there
  bool next = in <= 0;
  float t = next ? -in : Beat::hit(0) + .02f, p = next ? Beat::hitNext() : Beat::hitPower(0), gap = next ? Beat::hit(0) : Beat::hit(1) - Beat::hit(0);
  bool bang = t < was && t < .15f, huge = p > .995f, own = shWant == STAR || shWant == HEART || goal[SHADES] > 0;      // (these keep their eyes)
  was = t;
  if (in < 90 && in > 0 && t > .25f) {    // it comes
    bool d = Beat::hitNext() > .995f;
    float k = d ? ease(clamp01(1 - in / .65f)) : clamp01(1 - in / .12f) * .45f;
    for (int i : {EH0, EH1}) onBeat_[i] -= 36 * k;
    onBeat_[EX] -= 9 * k; onBeat_[FY] += 20 * k; onBeat_[MW] -= 14 * k;
    if (d) { onBeat_[FX] += sinf(T * 60) * 3 * k; open *= 1 - k; pop *= 1 - k; }
  }
  float b = t < .9f ? expf(-t * (huge ? 3.4f : 5.5f)) * (.62f + .38f * p) * (huge ? 1.25f : 1) : 0;
  if (b > .03f) {
    pop *= 1 - min(b, 1.0f);              // one jump at a time
    if (!own && t < .4f) { shWant = BOX; goal[LT0] = goal[LT1] = goal[LB0] = goal[LB1] = 0; }                                     // eyes wide open
    if (t < .4f) { shNow = shWant; blinkT = -1; noBlink = true; }                      // at once, not behind closed lids
    for (int i : {EW0, EW1}) onBeat_[i] += 16 * b;
    for (int i : {EH0, EH1}) onBeat_[i] += 20 * b;
    onBeat_[EX] += 13 * b; onBeat_[FY] += 3 * b; onBeat_[MW] += 10 * b; onBeat_[PS] -= .35f * b;
    onBeat_[FX] += sinf(t * 62) * 11 * b; onBeat_[ROT] += side * .09f * b;
    open = max(open, 50 * min(b, 1.0f));
    if (goal[SHADES] > 0) onBeat_[SHADES] -= .30f * b;                                 // the glasses hop
  }
  if (bang && T - bangT > .1f) {
    bangT = T;
    spawn(K_RING, 160, 118, 0, 0, 40, .42f, c1)->grow = 420;
    if (gap > .5f || huge) sparks(160, 118, huge ? 12 : 6, c0, huge ? 230 : 180);
    if (huge) { spawn(K_RING, 160, 118, 0, 0, 14, .55f, WHITE)->grow = 330; confetti(12); }
  }
  for (int i : {EW0, EW1}) onBeat_[i] += 9 * pop;
  for (int i : {EH0, EH1}) onBeat_[i] += 9 * pop;
  onBeat_[EX] += 5 * pop; onBeat_[MW] += 7 * pop; onBeat_[GLOW] += .25f * pop;
  open += 13 * pop;
  // and it lights up. Of hits that follow each other quickly only the first one: never more than 3 flashes a second
  float w = clampf(max(.42f * pop, gap > .34f ? .65f * b : .18f * b), 0, .7f);
  onBeat_[CR] = (255 - cur[CR]) * w; onBeat_[CG] = (255 - cur[CG]) * w; onBeat_[CB] = (255 - cur[CB]) * w;
}

static void songFace() {
  float ph = Beat::phase(.03f), en = Beat::energy(), lv = Beat::level(), size = .45f + .75f * en;
  int n = (int)floorf(ph), sd = Beat::seed(), one = n & 3, side = n & 1 ? 1 : -1, var = (sd + (n >> 4)) % 3;
  float fr = ph - n, up = sinf(fr * 3.1416f), h = hit(fr);
  uint32_t u0 = Beat::colour(0), u1 = Beat::colour(1);
  const Col c0 = hex(u0), c1 = hex(u1), c2 = mix(c0, WHITE, .35f);
  static int nWas = 0;
  bool beat = n != nWas, big = beat && !one;
  nWas = n;
  static uint32_t songWas = 0;
  static float titleT = -100;
  if (songWas != Beat::started()) { songWas = Beat::started(); titleT = T; }
  if (T - titleT < .1f && *songName) say(songName, 4, true);                           // its name, without the voice
  dancing = true;
  memset(onBeat_, 0, sizeof onBeat_);
  if (beat) beatPulse = 1;
  goal[BARSA] = .85f;
  bool drop = Beat::drop() || Beat::bassDrop(), hands = false;
  float slide = ease(clamp01(fr * 1.7f));                                               // gets there early, then waits for the next beat
  float swing = lerp(-side, side, slide);                                               // -1 .. 1 .. -1, one way per beat
  float open = 4 + 34 * lv;                                                             // sings along as loud as the song is

  switch (Beat::dance()) {
    case Beat::BOUNCE:                    // a rubber ball: up between the beats, squashed on them
      wear(en > .72f ? LAUGH : HAPPY);
      onBeat_[FY] = (-30 * up + 9 * h) * size;
      onBeat_[EH0] = onBeat_[EH1] = -26 * h * size;
      onBeat_[EW0] = onBeat_[EW1] = 12 * h * size;
      onBeat_[ROT] = var == 0 ? 0 : swing * .08f * size;
      if (var == 2) onBeat_[FX] = swing * 24 * size;
      break;
    case Beat::HEADBANG:                  // down hard on the beat, slowly up again
      wear(var == 1 ? ANGRY : BRAVE);
      onBeat_[FY] = (34 * hit(fr, 4) - 14) * size;
      onBeat_[ROT] = (var == 2 ? (one & 2 ? .13f : -.13f) : 0) * hit(fr, 3) * size;
      onBeat_[BY0] = onBeat_[BY1] = 8 * h;
      goal[GRIT] = one == 3 ? 0 : goal[GRIT];
      if (big && en > .5f) { sparks(40, 200, 5, c1); sparks(280, 200, 5, c1); }
      break;
    case Beat::COOL:                      // sunglasses, from one shoulder to the other
      wear(SMUG);
      goal[SHADES] = 1; goal[MK] = 14;
      onBeat_[FX] = swing * (var == 1 ? 14 : 26) * size;
      onBeat_[ROT] = swing * (var == 1 ? .12f : .06f) * size;
      onBeat_[FY] = (var == 2 ? 14 * h : -10 * up) * size;
      goal[STICK] = var == 2 && one == 3 ? .8f : 0;
      open *= .6f;
      break;
    case Beat::SWAY: {                    // eyes closed, two beats to the left, two to the right
      float s = sinf(ph * 1.5708f);
      wear(var == 2 ? LOVE : CONTENT);
      onBeat_[ROT] = s * .17f * size; onBeat_[FX] = s * 30 * size; onBeat_[FY] = -8 * cosf(ph * 3.1416f) * size;
      goal[CHEEK] = .7f;
      if (var == 2) onBeat_[EW0] = onBeat_[EW1] = onBeat_[EH0] = onBeat_[EH1] = 14 * h;
      if (beat && !(n & 3)) hearts(var == 2 ? 2 : 1);
      open *= .55f;
    } break;
    case Beat::ROBOT: {                   // jumps from pose to pose and stands still in between
      static const int8_t POSE[8][5] = {{-1, 0, -1, 30, 0}, {1, 0, 1, 0, 30}, {0, -1, 0, 26, 26}, {0, 1, 0, -30, -30}, {-1, -1, 1, 0, 30}, {1, -1, -1, 30, 0}, {-1, 1, 0, -30, 20}, {1, 1, 0, 20, -30}};
      const int8_t *p = POSE[(n * 5 + sd + (n >> 3)) & 7], *o = POSE[((n - 1) * 5 + sd + ((n - 1) >> 3)) & 7];
      float k = clamp01(fr * 9);
      wear(CALM);
      goal[MW] = 26; goal[MK] = 0; goal[GRIT] = var == 1;
      onBeat_[FX] = lerp(o[0], p[0], k) * 24 * size; onBeat_[FY] = lerp(o[1], p[1], k) * 14 * size; onBeat_[ROT] = lerp(o[2], p[2], k) * .10f * size;
      onBeat_[EH0] = lerp(o[3], p[3], k) * size; onBeat_[EH1] = lerp(o[4], p[4], k) * size;
      goal[PX] = p[0] * .7f; goal[PY] = p[1] * .5f;
      noBlink = true;
      open = fr < .5f ? open : 0;         // a mouth like a door
    } break;
    case Beat::STARS:                     // stars in the eyes, growing with every beat; a burst on every first one
      wear(STARS);
      onBeat_[EW0] = onBeat_[EW1] = onBeat_[EH0] = onBeat_[EH1] = 24 * h * size;
      onBeat_[FY] = -14 * up * size;
      onBeat_[ROT] = (var == 1 ? swing * .10f : sinf(ph * .7854f) * .12f) * size;
      if (big) sparks(rf(60, 260), rf(40, 110), en > .6f ? 9 : 5, var == 2 ? c0 : c1, 150);
      break;
    case Beat::GYM: {                     // curls: one arm per beat
      wear(en > .7f ? EFFORT : var == 1 ? BRAVE : SMUG);
      float a = (swing + 1) * .5f;
      gym = {GY_DUMB, lerp(178, 96, a), lerp(178, 96, 1 - a), 0, 0, 0};
      onBeat_[ROT] = swing * -.10f * size; onBeat_[FX] = swing * -14 * size; onBeat_[FY] = -10 * up * size;
      if (big && en > .65f) sweat();
    } break;
    case Beat::HANDS: {                   // both hands up in the air, or in turns
      wear(var == 1 ? LAUGH : HAPPY);
      float a = var == 2 ? slide * (n & 1) + (1 - slide) * !(n & 1) : hit(fr, 3), b = var == 2 ? 1 - a : a;
      gym = {GY_HANDS, lerp(196, 104, a), lerp(196, 104, b), 0, 0, 0};
      onBeat_[FY] = (-22 * h + 6) * size; onBeat_[ROT] = var == 2 ? swing * .10f * size : 0;
      hands = true;
    } break;
    case Beat::SINGER:                    // sings with all it has, eyes on the last row
      wear((n >> 2 & 1) == var % 2 ? CONTENT : HAPPY);                                 // a line with closed eyes, a line with open ones
      goal[MW] = 24 + 10 * lv; goal[MK] = 6;
      onBeat_[ROT] = sinf(ph * .7854f) * .12f * size; onBeat_[FY] = 8 + (-12 * lv - 6 * h) * size; onBeat_[FX] = sinf(ph * .7854f + .6f) * 16 * size;
      goal[BV] = 1; goal[BY0] = goal[BY1] = -2 - 12 * lv; goal[BA0] = goal[BA1] = -.2f;
      open = 6 + 52 * lv;
      if (beat && lv > .3f) spawn(K_NOTE, 160 + rf(-30, 30), 190, side * rf(30, 70), rf(-90, -60), rf(10, 14), 1.8f, n & 1 ? c0 : c1);
      break;
    default: {                            // party: another face every 8 beats, in an order of its own
      static const Look *L[] = {&HAPPY, &STARS, &WHEE, &LOVE, &SMUG, &LAUGH};
      int k = ((n >> 3) * (1 + sd % 5 * 2) + sd) % 6;
      if (k < 0) k += 6;
      wear(*L[k]);
      goal[SHADES] = k == 4;
      onBeat_[FX] = swing * 18 * size; onBeat_[ROT] = swing * (k & 1 ? .12f : -.07f) * size; onBeat_[FY] = -24 * up * size;
      onBeat_[EH0] = side * 14 * size; onBeat_[EH1] = -side * 14 * size;
      if (big && en > .45f) confetti(6);
    }
  }
  // the colours of the song: eyes, bars, lights. Every bar the other one, or only every fourth bar
  bool swap = (sd >> 2) % 2 ? n >> 2 & 1 : n >> 4 & 1;
  paintIn(swap ? c1 : c0);
  if (drop) {                             // the quiet part is over!
    if (Beat::dance() != Beat::COOL) wear(WHEE);
    paintIn(c2);
    onBeat_[EW0] = onBeat_[EW1] = onBeat_[EH0] = onBeat_[EH1] = 20 * h;
    open = max(open, 26.0f);
    if (big) { confetti(14); sparks(160, 110, 12, c1, 200); }
  } else if (en < .30f && Beat::dance() != Beat::ROBOT) {        // a quiet part: listens with half closed eyes
    goal[LT0] = goal[LT1] = max(goal[LT0], .26f);
  }
  punch(hit(fr, 5.5f) * (one ? .85f : 1.2f) * (.5f + .5f * en) * (Beat::dance() == Beat::ROBOT ? .6f : 1), side, drop, c0, c1, open);
  if (Stage::sing() >= 0) {               // a show with lyrics: the mouth sings the words, and makes room for them
    open = open * .25f + 30 * Stage::sing();
    goal[FY] += 16;
    goal[BARSA] = 0;
  }
  goal[MO] = max(goal[MO] * .3f, open);
  if (open > 9) { goal[TEETH] = max(goal[TEETH], .8f); goal[TONGUE] = .8f; }
  bool lights = en > .55f && (Beat::dance() == Beat::PARTY || Beat::dance() == Beat::STARS || Beat::dance() == Beat::HEADBANG || (drop && T - bangT > .5f));      // (not in the first moment: that has to be quick)
  F.li.on = lights;
  if (lights && frameN % 4 == 0) for (int i = 0; i < 3; i++) {   // every fourth picture: a whole screen is a lot to send
    F.li.x[i] = 160 + sinf(ph * .39f + i * 2.1f) * 150;
    F.li.y[i] = 120 + cosf(ph * .31f + i * 1.3f) * 100;
    F.li.c[i] = i == 1 ? c1 : i ? c2 : c0;
  }
  static float noteT = 0;
  if (noteT > T) noteT = 0;
  if (beat && Beat::dance() != Beat::SINGER && T - noteT > (hands ? 1.6f : .9f) && lv > .12f) {
    noteT = T;
    spawn(K_NOTE, side > 0 ? rf(24, 56) : rf(264, 296), hands || gym.k == GY_DUMB ? 90 : 190, rf(-10, 10), -50 - 30 * en, rf(9, 13), 2, n & 2 ? c0 : c1);
  }
}

// ------------------------------------------------------------------- idle ---
static void startAct(Act a) {
  memmove(lastActs + 1, lastActs, sizeof lastActs - 1);
  lastActs[0] = act = a;
  actT = T;
  freshAct = true;
}
static void endAct(float pause) { act = A_NONE; actNext = T + pause; }
static void dropAct(float pause) { gone(K_FLY); gone(K_BUBBLE); gone(K_SNOW); if (act != A_NONE) endAct(pause); }

static void count(int n, float s) { char b[12]; snprintf(b, sizeof b, "%d", n); say(b, s); }
static void clang(float k = 1) {          // iron on iron; the Pi has a loudspeaker for it
  kick(FY, 230 * k);
  Comms::event("{\"snd\":\"clang\"}");
}
static int benchFail = -1;                // (only the simulator sets it)
static Act wantAct = A_NONE;              // the web page asks for it
static uint32_t wantMs = 0;
static bool acting() {
  if (act == A_NONE) return false;
  float t = T - actT, was = Tp - actT;
  bool first = newAct;
  switch (act) {
    case A_LOOK: {                        // who's there?
      wear(CURIOUS);
      float a = t < .9f ? -1 : t < 1.9f ? 1 : t < 2.6f ? .2f : 0;
      lookAt(a, t < 1.9f ? -.1f : -.6f);
      goal[a < 0 ? EH0 : EH1] = 100;
      if (t > 3.2f) endAct(rf(2, 5));
      break;
    }
    case A_WINK:
      wear(SMUG);
      goal[LT0] = goal[LT1] = .06f; goal[MK] = 16; goal[ROT] = .06f;
      if (t > .35f && t < .95f) { goal[LT1] = .52f; goal[LB1] = .42f; goal[CHEEK] = .5f; if (was <= .35f) sparks(262, 70, 4, GOLD, 80); }
      if (t > 1.7f) endAct(rf(2, 5));
      break;
    case A_YAWN: {
      wear(SLEEPY);
      float o = ease(t / .9f) * (1 - ease((t - 1.9f) / .5f));
      goal[MO] = 4 + o * 46; goal[MW] = 14 + o * 8; goal[TONGUE] = o; goal[FY] = -o * 12; goal[LT0] = goal[LT1] = .44f + o * .16f; goal[LB0] = goal[LB1] = o * .3f;
      if (first) say("Uaaah", 2.2f);
      if (t > 2.3f && was <= 2.3f) spawn(K_DROP, 262, 118, 4, 10, 4, 1.3f, hex(0x7FD4FF))->g = 50;
      if (t > 3) endAct(rf(3, 6));
      break;
    }
    case A_SNEEZE:
      if (t < 1.9f) {                     // aah... aaah...
        float k = floorf(t / .62f) + 1;
        wear(WORRIED); paintIn(CYAN);
        goal[LT0] = goal[LT1] = .16f * k; goal[LB0] = goal[LB1] = .06f * k; goal[FY] = -7 * k; goal[MO] = 7 * k; goal[MW] = 13; goal[MK] = 0;
        if (first) say("Ah... aah...", 1.8f);
      } else if (t < 2.5f) {
        wear(OUCH);
        if (was < 1.9f) {
          say("...TCHOO!", 1.6f);
          kick(FY, 500);
          for (int i = 0; i < 9; i++) spawn(K_DROP, 160 + rf(-14, 14), 184, rf(-150, 150), rf(-60, 40), rf(3, 5), .8f, hex(0x9FE8FF))->g = 260;
        }
        goal[FY] = 14; goal[MO] = 26;
      } else { wear(CALM); goal[LT0] = goal[LT1] = .2f; goal[CHEEK] = .7f; lookAt(.3f, .3f); if (was < 2.5f) say("Excuse me", 1.8f); }
      if (t > 4.4f) endAct(rf(3, 7));
      break;
    case A_FLY: {                         // a fly... until it lands on the nose
      static float ex, ey;
      if (first) { Part *p = spawn(K_FLY, -8, 60, 0, 0, 5, 60, hex(0x9A7BFF)); (void)p; }
      if (t < 5.2f) {
        flyX = 160 + sinf(t * 1.7f - 1.6f) * 142 + sinf(t * 7.3f) * 9;
        flyY = 78 + sinf(t * 2.9f) * 52 + cosf(t * 8.1f) * 7;
        ex = flyX; ey = flyY;
        wear(CURIOUS);
        lookAt((flyX - 160) / 130, (flyY - 96) / 80);
      } else if (t < 7.4f) {              // sits on the nose: cross-eyed
        float k = ease((t - 5.2f) / .5f);
        flyX = lerp(ex, 160, k); flyY = lerp(ey, 134, k);
        wear(WORRIED); paintIn(CYAN);
        goal[CROSSE] = k; goal[PY] = .55f * k; goal[MW] = 10; goal[MO] = 3;
      } else if (t < 8.1f) {              // snap!
        wear(ANGRY); paintIn(CYAN); goal[GRIT] = 1; goal[MO] = t < 7.6f ? 40 : 10; goal[FY] = t < 7.6f ? -16 : 4; goal[CROSSE] = 1; goal[PY] = .5f;
        if (was < 7.6f && t >= 7.6f) { gone(K_FLY); sparks(160, 150, 5, WHITE, 110); say("Gulp", 1.8f); }
      } else { wear(CONTENT); paintIn(CYAN); goal[STICK] = 1; }
      for (Part &p : P) if (p.k == K_FLY) { p.x = flyX; p.y = flyY; p.age = fmodf(p.age, 10); }
      if (t > 9.8f) { gone(K_FLY); endAct(rf(4, 8)); }
      break;
    }
    case A_BUBBLE: {                      // chewing gum
      float s = t < 1.2f ? 0 : 5 + ease((t - 1.2f) / 2.6f) * 37;
      if (t < 1.2f) { wear(CALM); goal[MW] = 18 + 7 * sinf(t * 14); goal[MO] = 4 + 4 * sinf(t * 14); }
      else if (t < 4.2f) {
        wear(CURIOUS);
        goal[MW] = 7; goal[MO] = 5; goal[PY] = .7f; goal[CROSSE] = .5f; goal[CHEEK] = .7f;
        if (!count(K_BUBBLE)) spawn(K_BUBBLE, 160, 184, 0, 0, 5, 30, PINK);
        for (Part &p : P) if (p.k == K_BUBBLE) { p.size = s + sinf(T * 9); p.x = 160 + cur[FX]; p.y = 184 + s * .35f; }
      } else if (t < 4.2f + dT * 2) {
        gone(K_BUBBLE);
        sparks(160, 196, 9, PINK, 220);
        blink(); kick(FY, -300);
        say("Pop!", 1.4f);
      } else wear(t < 5 ? SURPRISED : LAUGH);
      if (t > 6.3f) endAct(rf(3, 7));
      break;
    }
    case A_SHADES:
      wear(SMUG);
      goal[SHADES] = t < 5 ? 1 : 0; goal[MK] = 15; goal[MT] = .12f;
      goal[ROT] = t > 1.2f && t < 5 ? sinf(t * 3) * .05f : 0;
      if (t > 1 && was <= 1) say("Deal with it", 2.4f);
      if (t > 5.8f) endAct(rf(4, 8));
      break;
    case A_PEEK: {                        // hides below the screen
      wear(t < 3.6f ? CURIOUS : LAUGH);
      goal[FY] = t < .5f ? 230 : t < 1.6f ? 230 : t < 3.4f ? 118 : t < 3.6f ? 160 : -6;
      if (t > 1.6f && t < 3.4f) lookAt(sinf((t - 1.6f) * 4), -.4f), goal[FY] = 118;
      if (t > 3.6f && was <= 3.6f) { say("Boo!", 1.6f); kick(FY, -500); }
      if (t > 5.2f) endAct(rf(4, 8));
      break;
    }
    case A_SLOTS: {                       // always thinking of the slot machine
      wear(MONEY);
      static const char REEL[] = "7$&%7?";
      goal[MO] = t < 2.6f ? 8 : 30; goal[MW] = t < 2.6f ? 14 : 42; goal[TEETH] = t < 2.6f ? 0 : 1; goal[MK] = t < 2.6f ? 0 : 14;
      if (t < 2.6f) { float v = 9 * (1 - ease(t / 2.6f)) + 1.2f; shPhase += v * dT; int k = (int)shPhase; gl1 = REEL[k % 6]; gl2 = REEL[(k + 1) % 6]; }
      else {
        gl1 = gl2 = '7'; shPhase = 0;
        if (was < 2.6f) { say("One spin? Just one?", 2.6f); sparks(98, 90, 5, GOLD); sparks(222, 90, 5, GOLD); }
      }
      if (t > 5.4f) endAct(rf(5, 9));
      break;
    }
    case A_WHISTLE:
      wear(CALM);
      goal[MW] = 6; goal[MO] = 6 + 3 * sinf(t * 9); goal[MK] = 0; lookAt(sinf(t * 1.4f) * .7f, -.7f); goal[ROT] = sinf(t * 2.8f) * .05f;
      if (every(.55f)) spawn(K_NOTE, 186, 176, rf(18, 40), -46, 10, 1.8f, ri(0, 1) ? CYAN : AMBER);
      if (t > 4.4f) endAct(rf(3, 6));
      break;
    case A_HICCUP:
      wear(fmodf(t, 1.3f) < .25f ? SURPRISED : CALM);
      if (every(1.3f) || first) { kick(FY, -420); kick(MO, 300); say("Hic!", .8f); }
      if (t > 4.2f) endAct(rf(4, 8));
      break;
    case A_THINK: {                       // thinks about something, has an idea
      wear(CURIOUS);
      lookAt(.6f, -.8f); goal[LT0] = .25f; goal[MW] = 11; goal[MO] = 0; goal[MT] = .25f;
      if (t < 2.6f && every(.65f)) { Part *p = spawn(K_PUFF, 252 + (int)(t / .65f) * 14, 62 - (int)(t / .65f) * 13, 0, -4, 3 + (int)(t / .65f) * 1.6f, 2.8f - t, hex(0xBFD8E8)); (void)p; }
      if (t > 2.8f) { wear(HAPPY); goal[FY] = -8; if (was <= 2.8f) { sparks(280, 28, 7, GOLD, 120); static const char *I[] = {"I could follow a line!", "What if... we win?", "Silver balls. Yum.", "I need more LEDs"}; say(I[ri(0, 3)], 2.6f); } }
      if (t > 5.4f) endAct(rf(4, 8));
      break;
    }
    case A_BENCH: {                       // chest day. 120 kg for one rep: Mohamed's record
      static bool fail;
      static float shakeX;
      const float LOW = 4.3f, CHEST = 5.6f, UP = 6, STUCK = 6.8f, PUSH = 9.2f, RACK = 10, TOP = 30, BOT = 187;
      auto at = [&](float s) { return t >= s && was < s; };
      if (first) { fail = benchFail < 0 ? !ri(0, 4) : benchFail; static const char *I[] = {"Chest day!", "Bench press. Finally.", "Is the bench free?"}; say(I[ri(0, 2)], 1.6f); }
      float y = TOP, l = clamp01((t - .95f) / .28f) + clamp01((t - 1.5f) / .28f), r = l, tilt = 0;
      if (t < .5f) y = -70 + (TOP + 70) * t * t * 4;
      if (at(.5f)) clang(.6f);
      if (at(1.23f) || at(1.78f)) { clang(.8f); sparks(48, TOP, 3, WHITE, 90); sparks(272, TOP, 3, WHITE, 90); }
      if (at(1.85f)) say("120 kg. One rep.", 2.3f);
      bool on = t > LOW && t < RACK + (fail ? 4 : 0);                // the bar is in its hands
      if (t < 2.9f) { wear(t < 1.9f ? HAPPY : t < 2.4f ? WORRIED : BRAVE); lookAt(t < .95f ? 0 : t < 1.9f ? (fmodf(t, .5f) < .25f ? -.8f : .8f) : t < 2.4f ? -.8f : .8f, -.8f); }
      else if (t < LOW) {                 // a deep breath
        wear(CONTENT); paintIn(CYAN);
        float o = sinf(clamp01((t - 2.9f) / 1.4f) * 3.1416f);
        goal[MW] = 12; goal[MO] = 5 + o * 16; goal[MK] = 0; goal[FY] = -o * 9; goal[EW0] = goal[EW1] = 78 + o * 8;
      } else if (t < CHEST) {             // down, the eyes follow it
        float k = ease((t - LOW) / (CHEST - LOW));
        y = lerp(TOP, BOT, k);
        wear(k < .5f ? FOCUS : EFFORT); paintIn(mix(CYAN, ORANGE, k));
        goal[PY] = -1 + 1.9f * k; goal[FY] += k * 6;
      } else if (t < UP) { y = BOT + sinf((t - CHEST) * 24) * 2; wear(SCARED); goal[FY] = 10; if (at(CHEST)) kick(FY, 160); }
      else if (t < PUSH || (fail && t < 12.2f)) {
        float hard = clamp01((t - STUCK) / 1.2f);
        y = t < STUCK ? lerp(BOT, 116, ease((t - UP) / (STUCK - UP))) : 116 - hard * 5;
        if (fail && t > 8.6f) y = lerp(111, BOT, ease((t - 8.6f) / .7f));       // no. Down again
        if (at(6.1f)) say("Hnnnnngh!", 1.5f);
        if (at(7.7f)) say(ri(0, 1) ? "Come ON!" : "One more... one...", 1.4f);
        if (!fail || t < 9.3f) {
          wear(EFFORT); paintIn(mix(ORANGE, RED, hard));
          if (every(.05f)) shakeX = rf(-1, 1);
          goal[FX] = shakeX * (2 + hard * 4); goal[PY] = y > 150 ? .8f : .1f; tilt = sinf(t * 9) * 5 * hard + shakeX * 2 * hard; y += shakeX * hard * 1.6f;
          if (every(.22f)) spawn(K_DROP, ri(0, 1) ? rf(40, 70) : rf(250, 280), rf(56, 90), rf(-40, 40), -50, rf(3, 5), .9f, hex(0x8FD8FF))->g = 260;
        } else {                          // it lies there with 120 kg on its mouth
          wear(WORRIED); lookAt(t < 10.1f ? 0 : t < 10.8f ? -.95f : .95f, -.1f);
          if (at(9.35f)) say("Spotter? Anyone?", 2.4f);
          if (t > 11.5f) { tilt = -30 * ease((t - 11.5f) / .3f); l = 2 - 2 * ease((t - 11.7f) / .3f); if (at(11.95f)) clang(1.4f); lookAt(-.9f, .3f); }
        }
      } else if (fail) {                  // the plates slide off, first left, then right
        l = 0; r = 2 - 2 * ease((t - 12.5f) / .3f);
        tilt = t < 12.8f ? 34 * ease((t - 12.2f) / .25f) : 34 * (1 - ease((t - 12.8f) / .25f));
        y = t < 13 ? BOT : lerp(BOT, -80, ease((t - 13) / .4f));
        if (at(12.75f)) clang(1.4f);
        wear(t < 13.3f ? SURPRISED : SMUG);
        lookAt(t < 13 ? .9f : t < 14.2f ? -.8f : .8f, t < 13 ? .3f : -.7f);
        if (t > 13.3f) { goal[MW] = 9; goal[MO] = 6; goal[MK] = 0; }
        if (at(13.5f)) say(ri(0, 1) ? "Nobody saw that." : "That was a drop set.", 2.4f);
        if (t > 16.2f) endAct(rf(5, 9));
      } else if (t < RACK) { float k = ease((t - PUSH) / (RACK - PUSH)); y = lerp(111, TOP - 4, k); wear(WHEE); paintIn(mix(RED, GREEN, k)); goal[PY] = .1f - k * .9f; }
      else {
        y = t < 11.6f ? TOP : lerp(TOP, -80, ease((t - 11.6f) / .5f));
        if (at(RACK)) { clang(1.6f); confetti(16); feelGood(.6f); say("120! ONE REP!", 2.8f); }
        if (t < 13) { wear(STARS); goal[FY] = -fabsf(sinf(t * 6)) * 10; if (every(.35f)) confetti(2); }
        else { wear(SMUG); goal[SHADES] = 1; goal[MK] = 16; if (at(13.1f)) { static const char *I[] = {"Light weight.", "I could do 125. It's rude.", "Next time: two."}; say(I[ri(0, 2)], 2.6f); } }
        if (t > 16.2f) endAct(rf(5, 9));
      }
      if (on && t < RACK) idleT = T;
      gym = {GY_BAR, y, tilt, l, r, clamp01((t - 2.9f) / .5f) * (1 - clamp01((t - (fail ? 13.0f : 11.2f)) / .4f))};
      break;
    }
    case A_CURLS: {                       // left, right, left... the last ones hurt
      static float ph;
      static int n;
      const int N = 11;
      if (first) { ph = 0; n = 0; say("Curls. Ten each.", 1.5f); }
      if (t < 1) { wear(SMUG); gym = {GY_DUMB, lerp(300, 178, ease(t)), lerp(300, 178, ease(t)), 0, 0, 0}; break; }
      if (n < N) {
        ph += dT / (n < 7 ? .58f : .58f + (n - 6) * .27f);
        if (ph >= 1) { ph = 0; n++; if (n < 10) count(n, 1.2f); if (n == 10) say("10... one more!", 1.8f); if (n == N) { say("And done.", 1.6f); feelGood(.3f); } }
      }
      float c = n >= N ? 1 : ease(ph), a = n & 1 ? 1 - c : c;     // a = left one: 0 down, 1 up
      bool hard = n > 6 && n < N;
      if (n >= N) {                       // drops them, then has a look at the result
        static float dropT;
        if (ph == 0) { ph = .001f; dropT = t; }
        float k = clamp01((t - dropT - .5f) / .35f);
        wear(k < 1 ? CONTENT : HAPPY); paintIn(CYAN);
        gym = {GY_DUMB, 100 + k * k * 200, 178 + k * k * 200, 0, 0, 0};
        if (k >= 1) { clang(1.6f); startAct(A_FLEX); }
        break;
      }
      wear(hard ? EFFORT : BRAVE);
      if (hard) { paintIn(mix(ORANGE, RED, (n - 6) / 4.0f)); if (every(.35f)) spawn(K_DROP, ri(0, 1) ? 72 : 248, rf(56, 80), 0, -40, rf(3, 5), .9f, hex(0x8FD8FF))->g = 240; }
      goal[ROT] = (a - .5f) * (hard ? -.2f : -.1f); goal[FX] = (a - .5f) * -12;
      goal[a > .5f ? LT0 : LT1] += .16f; goal[a > .5f ? LB0 : LB1] += .12f;
      lookAt(a > .5f ? -.75f : .75f, .1f);
      gym = {GY_DUMB, lerp(178, 100, a), lerp(178, 100, 1 - a), 0, 0, 0};
      break;
    }
    case A_PUSHUP: {                      // the count starts a little late
      const float REP = 1.02f;
      if (first) say("Ninety-six...", 1.2f);
      if (t < .9f) { wear(BRAVE); gym = {GY_PUSH, 0, clamp01(t / .5f), 0, 0, 0}; break; }
      float u = (t - .9f) / REP;
      int k = (int)u;
      if (k < 4) {
        float f = u - k, d = f < .4f ? ease(f / .4f) : 1 - ease((f - .4f) / (k > 2 ? .6f : .45f));
        wear(k > 1 ? EFFORT : BRAVE);
        if (k > 1) paintIn(k > 2 ? RED : ORANGE);
        goal[FY] = d * 96; goal[PY] = .7f; goal[FX] = k > 2 ? sinf(t * 50) * 3 : 0;
        gym = {GY_PUSH, d, 1, 0, 0, 0};
        if (f >= .4f && (was - .9f) / REP - k < .4f) for (int i = 0; i < 4; i++) spawn(K_PUFF, rf(60, 260), 236, rf(-40, 40), -24, rf(4, 7), .7f, hex(0x9A8F98))->grow = 9;
        if (f >= .95f && (was - .9f) / REP - k < .95f) count(97 + k, 1.1f);
      } else {
        float w = t - .9f - 4 * REP;
        if (w < 1.7f) { wear(DEAD); goal[FY] = 52; if (w < dT * 1.5f) kick(FY, 300); gym = {GY_PUSH, ease(w / .25f), 1 - clamp01((w - 1.2f) / .4f), 0, 0, 0}; }
        else { wear(SMUG); goal[MK] = 16; if (was - .9f - 4 * REP < 1.7f) { say(ri(0, 1) ? "A hundred. I started at 96." : "100. Counting is a skill.", 2.8f); feelGood(.3f); } }
        if (w > 4.6f) endAct(rf(5, 9));
      }
      break;
    }
    case A_FLEX: {                        // checks the pump
      float pump = .45f + .45f * sinf(t * 4.4f) * clamp01(t - .5f);
      gym = {GY_ARMS, clamp01(pump), t < 6 ? ease(t / .7f) : 1 - ease((t - 6) / .6f), 0, 0, 0};
      if (first) say(ri(0, 1) ? "The pump." : "See this?", 1.8f);
      wear(t < 1 ? HAPPY : SMUG);
      if (t < 3.4f) lookAt(t < 1 ? 0 : t < 2.2f ? -.95f : .95f, .75f);
      else goal[SHADES] = 1;
      goal[MK] = 16; goal[FY] -= 6;
      if (t > 3.5f && was <= 3.5f) { static const char *I[] = {"All natural.", "All plastic.", "No rest day.", "Both huge."}; say(I[ri(0, 3)], 2.4f); }
      if (every(.9f)) sparks(ri(0, 1) ? 50 : 270, 204, 3, GOLD, 80);
      if (t > 6.6f) endAct(rf(4, 8));
      break;
    }
    case A_SIXSEVEN: {                    // the 67, like Mort and Vita on the page: two open hands, up and down in turn
      const float GO = .8f, BIG = 3.8f, END = 7.6f, STEP = .38f;   // hands up, the eyes become a 6 and a 7, hands down; seconds per swap
      float n = clampf(t - GO, 0, END - GO) / STEP, a = .5f - .5f * cosf(n * 3.1416f), in = t < END ? ease(t / .6f) : 1 - ease((t - END) / .5f);      // a = left hand: 0 down, 1 up
      bool big = t >= BIG && t < END;
      if (big) { wear(MONEY); paintIn(GOLD); goal[FY] = -fabsf(sinf(n * 3.1416f)) * 7; }
      else { wear(SMUG); goal[MK] = 16; if (t >= END) goal[SHADES] = 1; else lookAt(t < GO ? 0 : a > .5f ? -.7f : .7f, .1f); }
      if (big || shNow == GLYPH) { glE[0] = '6'; glE[1] = '7'; }      // also while the lids close at the end
      if (t >= GO && t < END) { goal[ROT] = (a - .5f) * (big ? .2f : .14f); goal[FX] = (a - .5f) * -12; }
      gym = {GY_HANDS, lerp(290, lerp(182, 118, a), in), lerp(290, lerp(182, 118, 1 - a), in), 0, 0, 0};
      if (t >= GO && was < GO) say("Six...", 1.2f);
      if (t >= 2.1f && was < 2.1f) say("...seven.", 1.4f);
      if (t >= BIG && was < BIG) { say("SIX SEVEN!", 3.4f); feelGood(.2f); }
      if (t >= BIG + .3f && was < BIG + .3f) { sparks(98, 96, 6, GOLD); sparks(222, 96, 6, GOLD); confetti(10); }
      if (t >= END + .7f && was < END + .7f) { static const char *I[] = {"Mort taught me that.", "Vita does it better.", "Nobody knows why."}; say(I[ri(0, 2)], 2.4f); }
      if (t > END + 3.4f) endAct(rf(5, 9));
      break;
    }
    case A_LOVE:
      wear(LOVE);
      goal[EW0] = goal[EW1] = goal[EH0] = goal[EH1] = 80 + 12 * fabsf(sinf(t * 5)); goal[CHEEK] = .8f;
      if (every(.3f)) hearts(1);
      if (t > 2.8f) endAct(rf(4, 8));
      break;
    case A_STRETCH: {
      float k = sinf(clamp01(t / 2.2f) * 3.1416f);
      wear(CONTENT); paintIn(CYAN);
      goal[EW0] = goal[EW1] = 78 + k * 16; goal[GAP] = 0; goal[FY] = -k * 14; goal[MW] = 26 + k * 16; goal[MO] = k * 10; goal[GRIT] = k;
      if (t > 2.6f) endAct(rf(3, 6));
      break;
    }
    case A_BALL: {                        // plays with a little ball: from one side to the other
      if (first) { Part *p = spawn(K_COIN, 20, 40, 95, 0, 11, 7, hex(0xD8DEE8)); p->k = K_BUBBLE; p->g = 420; p->c = hex(0xC8D0DC); }
      float bx = 160, by = 120;
      for (Part &p : P) if (p.k == K_BUBBLE) {
        if (p.y > 212 && p.vy > 0) { p.vy = -p.vy * .92f; p.y = 212; }
        if ((p.x > 306 && p.vx > 0) || (p.x < 14 && p.vx < 0)) p.vx = -p.vx;
        bx = p.x; by = p.y;
      }
      wear(HAPPY);
      lookAt((bx - 160) / 120, (by - 100) / 100);
      if (t > 6.4f) { gone(K_BUBBLE); endAct(rf(4, 8)); }
      break;
    }
    case A_PONG: {                        // the eyes play table tennis against each other
      static float bx, by, vx, vy, err;
      static int pl, pr;
      const float END = 11;
      wear(CALM);
      paintIn(GREEN);
      if (first) { bx = 160; by = 110; vx = 150; vy = 82; pl = pr = 0; err = 0; spawn(K_BUBBLE, bx, by, 0, 0, 7, 30, WHITE); }
      if (t > END) {                      // game over
        gone(K_BUBBLE);
        wear(pl > pr ? SMUG : HAPPY);
        if (was <= END) say(pl == pr ? "A draw. Against myself." : "I won! Against myself.", 2.6f);
        if (t > END + 2.8f) endAct(rf(5, 9));
        break;
      }
      goal[EX] = 139; goal[EW0] = goal[EW1] = 15; goal[EH0] = goal[EH1] = 64; goal[PS] = .2f; goal[MA] = 0; goal[GLOW] = .7f;
      if (t > .9f) {
        float d = min(dT, .05f), y0 = 96 + cur[EY0], y1 = 96 + cur[EY1];
        bx += vx * d; by += vy * d;
        if ((by < 16 && vy < 0) || (by > 206 && vy > 0)) vy = -vy;
        for (int i = 0; i < 2; i++) {     // the bat on the ball's side follows it, not always well enough
          bool mine = i ? vx > 0 : vx < 0;
          goal[EY0 + i] = clampf(mine ? by - 96 + err : (goal[EY0 + i] * .98f), -72, 96);
        }
        if ((bx < 35 && vx < 0) || (bx > 285 && vx > 0)) {
          bool right = vx > 0;
          if (fabsf(by - (right ? y1 : y0)) < 42) {
            vx = -vx * 1.07f; vy = clampf(vy + (by - (right ? y1 : y0)) * 2.4f, -190, 190);
            sparks(bx, by, 3, WHITE, 90); kick(right ? EW1 : EW0, 120);
            err = ri(0, 4) ? rf(-24, 24) : rf(0, 1) < .5f ? -70 : 70;
          } else {
            (right ? pl : pr)++;
            sayf(9, "%d : %d", pl, pr);
            bx = 160; by = 110; vx = right ? -150 : 150; vy = rf(-90, 90); err = 0;
          }
        }
        for (Part &q : P) if (q.k == K_BUBBLE) { q.x = bx; q.y = by; }
      }
      break;
    }
    case A_SCAN: {                        // looks at the world like a machine: with its real values
      wear(CALM);
      paintIn(RED);
      if (t < 3.4f) {
        goal[EH0] = goal[EH1] = 17; goal[EW0] = goal[EW1] = 104; goal[EX] = 60; goal[PX] = sinf(t * 5.4f); goal[MW] = 30; goal[MK] = 0;
        if (first) say("Scanning...", 1.6f);
        break;
      }
      static int what;
      if (was <= 3.4f) {
        what = ri(0, 4);
        long vb = Power::vbatMv(), tc = Comms::chipTemp10();
        if (what == 0 && vb > 3000) sayf(3, vb > 11300 ? "Battery %ld.%ld V. Delicious." : "Battery %ld.%ld V. Feed me.", vb / 1000, vb % 1000 / 100);
        else if (what == 1 && tc > 0) sayf(3, tc > 550 ? "My chip: %ld degrees. Hot!" : "My chip: %ld degrees. Cosy.", tc / 10);
        else say(what == 2 ? "Threats: 0. Dust: a lot." : what == 3 ? "No victims here. Good." : "Everything normal. Suspicious.", 3);
      }
      wear(what == 4 ? SMUG : HAPPY);
      if (t > 6.6f) endAct(rf(4, 8));
      break;
    }
    case A_STACHE:                        // nobody will know who this is
      wear(t < 5.4f ? SMUG : LAUGH);
      goal[STACHE] = t > .4f && t < 5.4f ? 1 : 0; goal[MK] = t < 5.4f ? 4 : 14; goal[MW] = 20;
      goal[MT] = t > 1 && t < 5.4f ? sinf(t * 5) * .06f : 0; goal[LT1] = .1f; goal[BY1] = -9;
      if (t > .9f && was <= .9f) say(ri(0, 1) ? "Bonjour. I'm Marcel." : "The robot? Never seen him.", 2.8f);
      if (t > 5.4f && was <= 5.4f) say("It was me!", 1.6f);
      if (t > 7.2f) endAct(rf(5, 9));
      break;
    case A_SHEEP: {                       // counts silver balls until it nods off
      static int n;
      const float EV = 1.15f;
      if (first) n = 0;
      if (t < 6 * EV) {
        int k = (int)(t / EV);
        float u = t / EV - k, x = -20 + u * 360, y = 52 - fabsf(sinf(u * 6.2832f)) * 30;
        if (!count(K_BUBBLE)) spawn(K_BUBBLE, x, y, 0, 0, 12, 60, hex(0xC8D0DC));
        for (Part &q : P) if (q.k == K_BUBBLE) { q.x = x; q.y = y; }
        wear(k < 2 ? CALM : SLEEPY);
        goal[LT0] = goal[LT1] = .08f + k * .1f;
        lookAt((x - 160) / 150, -.7f);
        if (u > .5f && n <= k) { n = k + 1; sayf(EV * .9f, n == 1 ? "1 ball..." : "%d balls...", n); }
      } else if (t < 6 * EV + 3) {
        gone(K_BUBBLE);
        wear(ASLEEP);
        goal[FY] = 8 + sinf(t * 1.6f) * 5; goal[MO] = 8;
        if (every(1.1f)) spawn(K_ZED, 226, 74, 14, -24, 6, 3, VIOLET)->grow = 5;
      } else {
        wear(t < 6 * EV + 3.7f ? SURPRISED : CURIOUS);
        if (was < 6 * EV + 3) { kick(FY, -380); say("Where was I? One...", 2.2f); }
      }
      if (t > 6 * EV + 5.6f) endAct(rf(5, 9));
      break;
    }
    case A_LIFTOFF: {                     // 3, 2, 1...
      if (t < 3.2f) {
        int k = 3 - (int)(t / 1.07f);
        wear(BRAVE);
        shWant = GLYPH; glE[0] = glE[1] = '0' + k; goal[EW0] = goal[EW1] = 78;
        goal[EH0] = goal[EH1] = 104 - 26 * fmodf(t / 1.07f, 1); goal[FX] = sinf(t * 50) * (1 + t * .9f); goal[MW] = 22; goal[MK] = 0; goal[GRIT] = 1; goal[MO] = 8;
        if (first) say("Ready for take-off", 2.6f);
      } else if (t < 5.4f) {
        wear(WHEE);
        goal[FY] = t < 4.4f ? -300 : 260;
        if (t < 4.4f) { if (every(.05f)) { Part *q = spawn(K_PUFF, 160 + rf(-34, 34), 200, rf(-50, 50), rf(20, 60), rf(6, 10), 1.1f, ri(0, 2) ? hex(0x9A9098) : ORANGE); q->grow = 12; } }
        else { cur[FY] = goal[FY] = 260; vel[FY] = 0; }
      } else {
        wear(t < 7.4f ? DIZZYL : HAPPY);
        goal[ROT] = t < 7.4f ? sinf(t * 5) * .12f : 0;
        if (was < 5.4f) say(ri(0, 1) ? "I could see the Pi from there" : "The ceiling is very hard", 2.8f);
      }
      if (t > 8.8f) endAct(rf(5, 9));
      break;
    }
    case A_READ: {                        // the rule book
      if (t < 5.4f) {
        float u = fmodf(t, 1.35f) / 1.35f;
        wear(FOCUS);
        goal[PX] = u < .85f ? -.8f + u / .85f * 1.6f : -.8f; goal[PY] = .35f + (int)(t / 1.35f) * .12f; goal[LT0] = goal[LT1] = .24f; goal[MW] = 12;
        if (first) say("Reading the rules...", 2);
      } else {
        wear(t < 7 ? SURPRISED : WORRIED);
        if (t > 7) lookAt(0, .5f);
        if (was < 5.4f) { static const char *I[] = {"Wait. Red means STOP?", "8 minutes? I need three.", "No touching me? I like it.", "Speed bumps. Who does that."}; say(I[ri(0, 3)], 2.8f); kick(FY, -260); }
      }
      if (t > 8.6f) endAct(rf(5, 9));
      break;
    }
    case A_LASER: {                       // the red dot
      static float x, y, tx, ty, nt;
      if (first) { x = 60; y = 60; tx = 240; ty = 90; nt = .8f; spawn(K_BUBBLE, x, y, 0, 0, 6, 40, RED); }
      if (t > nt && t < 5.6f) { nt = t + rf(.35f, 1.1f); tx = rf(30, 290); ty = rf(24, 200); }
      float k = 1 - expf(-dT * 9);
      x += (tx - x) * k; y += (ty - y) * k;
      if (t < 5.6f) {
        wear(FOCUS);
        paintIn(CYAN);
        goal[PS] = 1.35f; goal[FY] = 9; goal[MW] = 13; goal[FX] = t > 4.2f ? sinf(t * 22) * 4 : 0;       // wiggles before the jump
        lookAt((x - 160) / 125, (y - 96) / 85);
        for (Part &q : P) if (q.k == K_BUBBLE) { q.x = x; q.y = y; q.size = 6 + sinf(T * 30) * .8f; }
      } else if (t < 6.1f) {
        wear(WHEE);
        goal[FX] = clampf((x - 160) * .4f, -46, 46); goal[FY] = clampf((y - 110) * .4f, -30, 40);
        if (was < 5.6f) { gone(K_BUBBLE); sparks(x, y, 7, RED, 150); }
      } else {
        wear(CURIOUS);
        lookAt(sinf(t * 4) * .8f, .4f);
        if (was < 6.1f) say("Where did it go?", 2);
      }
      if (t > 8.4f) { gone(K_BUBBLE); endAct(rf(4, 8)); }
      break;
    }
    case A_HUM:                           // a little tune, eyes closed
      wear(CONTENT);
      paintIn(CYAN);
      goal[ROT] = sinf(t * 2.9f) * .09f; goal[FX] = sinf(t * 2.9f) * 10; goal[MW] = 9; goal[MO] = 4 + 3 * fabsf(sinf(t * 5.8f)); goal[MK] = 0;
      if (first) say("Hm hm hmmm", 3);
      if (every(.54f)) spawn(K_NOTE, sinf(t * 2.9f) > 0 ? 268 : 52, 170, rf(-8, 8), -48, 10, 2, ri(0, 1) ? CYAN : PINK);
      if (t > 5.4f) endAct(rf(3, 6));
      break;
    case A_SNOW: {                        // winter: it tries to catch a flake
      const float END = 10;
      if (first) say("It's snowing. In here.", 2.6f);
      if (t < END - 2.5f && every(.24f)) { Part *q = spawn(K_SNOW, rf(6, 314), -10, rf(-9, 9), rf(24, 44), rf(6, 10), 9, WHITE); q->vr = rf(-1, 1); }
      Part *near = nullptr;
      for (Part &q : P) if (q.k == K_SNOW) { q.x += sinf(q.age * 2 + q.wob) * 14 * dT; if (q.y > 24 && q.y < 176 && fabsf(q.x - 160) < 90 && (!near || q.y > near->y)) near = &q; }
      if (t < 3.4f || !near) { wear(CURIOUS); lookAt(near ? (near->x - 160) / 130 : sinf(t) * .5f, near ? (near->y - 96) / 85 : -.7f); }
      else {
        wear(HAPPY);
        lookAt((near->x - 160) / 130, (near->y - 96) / 85);
        goal[FX] = clampf((near->x - 160) * .5f, -44, 44); goal[ROT] = goal[FX] * .003f; goal[MO] = 30; goal[MW] = 22; goal[STICK] = 1; goal[TEETH] = 0;
        if (near->y > 164) { near->k = K_NONE; sparks(160 + cur[FX], 190, 3, WHITE, 70); kick(EH0, 90); kick(EH1, 90); }
      }
      if (t > END) { wear(CONTENT); if (was <= END) say("Tastes like Wi-Fi", 2.2f); }
      if (t > END + 2.4f) { gone(K_SNOW); endAct(rf(5, 9)); }
      break;
    }
    default: endAct(4); break;
  }
  return true;
}

static bool armDown(int deg) {            // nearer to the saved position "down" than to "up"?
  return abs(deg - Poses::deg(Poses::ARM_DOWN)) < abs(deg - Poses::deg(Poses::ARM_UP));
}
static void idleFace() {
  static int shoulderWas = -1, clawWas = -1;
  static float armT = -10, clawT = -10;
  int sh = Servos::angle(ServoMap::ch(ServoMap::SHOULDER)), cl = Servos::angle(ServoMap::ch(ServoMap::CLAW_L));
  bool moving = Motors::outputPct(MOTOR_LEFT_CH) || Motors::outputPct(MOTOR_RIGHT_CH), pist = Motors::outputPct(PISTON_CH) != 0;
  if (sh != shoulderWas) { if (shoulderWas >= 0 && sh >= 0) armT = T; shoulderWas = sh; }
  if (cl != clawWas) { if (clawWas >= 0 && cl >= 0) clawT = T; clawWas = cl; }
  bool busy = moving || pist || T - armT < 1.2f || T - clawT < 1.2f;
  bool ball = ballX >= 0 && millis() - ballMs < 900;
  if (busy) { idleT = T; dropAct(3); }
  if (asleep && (busy || idleT > sleptT)) { asleep = false; doReact(R_WAKE, 1.2f); }      // only when something happened since then

  if (busy) {                             // driven from the web page: it looks where it goes
    wear(moving ? FOCUS : CURIOUS);
    if (moving) goal[MK] = 10;
    if (moving) steerLook();
    if (T - armT < 1.2f || pist) { goal[PY] = pist ? -.2f : (armDown(sh) ? .85f : -.85f); goal[EH0] = goal[EH1] = 94; }
    if (T - clawT < 1.2f || (cl >= 0 && T - clawT < 2.5f)) {      // the mouth does what the claw does
      int shut = Poses::deg(Poses::CLAW_L_CLOSED), way = Poses::deg(Poses::CLAW_L_OPEN) - shut;
      float o = way ? clamp01((cl - shut) / float(way)) : 0;
      goal[MO] = 2 + o * 40; goal[MW] = 30; goal[TEETH] = 1; goal[TONGUE] = o; goal[MK] = 4;
    }
    return;
  }
  if (sees() && seeS > .12f && !asleep) idleT = max(idleT, T - 60);       // not alone: stays awake
  if (asleep && sees() && seeS > .45f && T - noticeT > .5f) { asleep = false; idleT = T; doReact(R_WAKE, 2.4f, 1); }
  if (!asleep && T - idleT > 180 && !ball) { asleep = true; sleptT = idleT; }             // three quiet minutes: sleeps
  if (asleep) {
    wear(ASLEEP);
    float br = sinf(T * 1.5f);
    goal[FY] = 8 + br * 5; goal[MO] = 7 + br * 4; goal[GLOW] = .5f;
    if (every(1.5f)) { Part *p = spawn(K_ZED, 226, 74, 14, -24, 6, 3, VIOLET); p->grow = 5; }
    if (every(41)) { say(ri(0, 1) ? "zzz... jackpot..." : "zzz... left... right...", 3); }
    return;
  }
  if (ball && act == A_NONE) {            // the camera sees a ball: the eyes follow it
    wear(HAPPY);
    lookAt((ballX - 50) / 45.0f, ballCm > 0 ? clampf(.9f - ballCm / 50.0f, -.4f, .8f) : .2f);
    goal[PS] = 1.25f; goal[MO] = 4;
    static float said = -100;
    if (T - said > 25) { said = T; say("A ball! A ball!", 2.2f); }
    return;
  }
  // somebody is there: awake, and the eyes go where it moves
  bool see = sees();
  if (see && act != A_NONE && act < A_BENCH && T - noticeT < .3f) dropAct(6);       // (nobody interrupts the gym)
  if (see && T - noticeT < 9) actNext = max(actNext, T + 1);
  if (acting()) return;
  int32_t vb = Power::vbatMv();
  bool low = vb > 3000 && vb < VBAT_LOW_MV;
  float tired = clamp01((T - idleT - 70) / 100);                  // more and more until it falls asleep
  wear(low ? SLEEPY : joy > .42f ? GLAD : joy < -.4f ? DOWN : CALM);
  if (tired > 0 && !low) { goal[LT0] += tired * .34f; goal[LT1] += tired * .30f; goal[FY] = tired * 6; if (tired > .6f) paintIn(mix(CYAN, VIOLET, (tired - .6f) * 1.6f)); }
  if (low) { paintIn(ORANGE); goal[MK] = -6; if (every(20)) sayf(3, "Hungry... %ld.%ld V", (long)(vb / 1000), (long)(vb % 1000 / 100)); }
  if (joy < -.4f && every(26)) say(ri(0, 1) ? "I keep thinking about that line" : "It's fine. I'm fine.", 2.6f);
  static float jx = 0, jy = 0, jNext = 0;                         // eyes are never quite still
  if (T > jNext || jNext > T + 3) { jNext = T + rf(.25f, 1.1f); jx = rf(-.07f, .07f); jy = rf(-.05f, .05f); }
  if (see) {
    float t = T - noticeT;
    if (t < 1) { goal[BV] = 1; goal[BY0] = goal[BY1] = -11; goal[EH0] = goal[EH1] = 96; if (t < dT * 1.5f) blink(); }     // oh, what's that?
    goal[PS] = 1.05f + .25f * seeS;
    lookAt(seeX * .95f + jx, seeY * .8f + jy);
    goal[ROT] = seeX * .05f;
    gazeNext = T + .6f; gazeX = seeX * .6f; gazeY = seeY * .5f;
  } else if (T > gazeNext) {              // small glances around
    bool home = rand32() % 3 == 0;
    gazeX = home ? 0 : rf(-.75f, .75f);
    gazeY = home ? 0 : rf(-.45f, .4f);
    gazeNext = T + rf(.7f, 2.8f);
    if (fabsf(gazeX) > .55f) blink();
  }
  if (!see) { lookAt(gazeX + jx, gazeY + jy); goal[ROT] = gazeX * .035f; }
  float br = sinf(T * (1.7f - tired * .6f));
  goal[FY] += br * 3;                     // breathing
  goal[EH0] += br * 1.4f; goal[EH1] += br * 1.4f;
  goal[MK] = (joy > .42f ? 17 : joy < -.4f ? -6 : 9) + sinf(T * .6f) * 4 - tired * 5;
  if (lightMs && millis() - lightMs < 9000) goal[PS] *= 1.18f - light * .0034f;       // big pupils in the dark
  if (Imu::present()) goal[ROT] -= clampf(Imu::roll(), -20, 20) * .004f;
  if (T > actNext) {
    // what it feels like doing: depends on its mood and on how tired it is
    static const uint8_t BAG[] = {A_LOOK, A_LOOK, A_WINK, A_WINK, A_SNEEZE, A_FLY, A_BUBBLE, A_SHADES, A_PEEK, A_SLOTS, A_SLOTS, A_WHISTLE, A_HICCUP, A_THINK, A_THINK, A_LOVE, A_STRETCH,
                                  A_BALL, A_PONG, A_PONG, A_SCAN, A_SCAN, A_STACHE, A_LIFTOFF, A_READ, A_READ, A_LASER, A_LASER, A_HUM,
                                  A_BENCH, A_BENCH, A_BENCH, A_BENCH, A_BENCH, A_CURLS, A_CURLS, A_CURLS, A_PUSHUP, A_PUSHUP, A_FLEX, A_FLEX, A_SIXSEVEN, A_SIXSEVEN, A_SIXSEVEN},
                         GOOD[] = {A_SHADES, A_PONG, A_LIFTOFF, A_WHISTLE, A_LOVE, A_HUM, A_WINK, A_PEEK, A_BALL, A_SLOTS, A_STACHE, A_LASER, A_BENCH, A_BENCH, A_BENCH, A_CURLS, A_PUSHUP, A_FLEX, A_SIXSEVEN}, TIRED[] = {A_YAWN, A_YAWN, A_SHEEP, A_STRETCH, A_LOOK, A_HUM, A_THINK},
                         BAD[] = {A_LOOK, A_THINK, A_READ, A_SNEEZE, A_YAWN, A_STRETCH, A_HICCUP, A_SCAN, A_SHEEP, A_BUBBLE};
    const uint8_t *b = tired > .35f ? TIRED : joy > .42f ? GOOD : joy < -.4f ? BAD : BAG;
    int n = tired > .35f ? sizeof TIRED : joy > .42f ? sizeof GOOD : joy < -.4f ? sizeof BAD : sizeof BAG, tries = 0;
    Act a;
    do a = snowing && !ri(0, 5) ? A_SNOW : (Act)b[ri(0, n - 1)]; while (memchr(lastActs, a, sizeof lastActs) && ++tries < 20);
    startAct(a);
  }
}

// --------------------------------------------------------------- all of it ---
static bool armedWas = false, armKnown = false;
static void senses() {
  bool armed = Power::relay(1) && Power::relay(2);
  if (armKnown && armed != armedWas && !running() && react != R_OOPS && react != R_JACK) doReact(armed ? R_ARM : R_DISARM, armed ? 1.9f : 1.5f);
  armedWas = armed;
  armKnown = true;
  if (Imu::present()) {
    float ax = Imu::accelG(0), ay = Imu::accelG(1), az = Imu::accelG(2), g = sqrtf(ax * ax + ay * ay + az * az);
    static float slow = 1, shake = 0;
    float j = fabsf(g - slow);
    slow += (g - slow) * .2f;
    shake = shake * .94f + (j > .22f ? j : 0);
    bool drives = Motors::outputPct(MOTOR_LEFT_CH) || Motors::outputPct(MOTOR_RIGHT_CH);
    bool free = react == R_NONE || react == R_POKE || react == R_PET;
    if (drives && j > .85f && free && !Show::spinning()) doReact(R_BUMP, 1.1f);
    if (!drives && !running() && shake > 2.6f && free) { shake = 0; asleep = false; idleT = T; doReact(R_SHAKEN, 2.8f); }
    float tilt = max(fabsf(Imu::roll()), fabsf(Imu::pitch()));
    if (!running() && tilt > 38 && free && T > 1) { asleep = false; idleT = T; doReact(R_LIFTED, 1.6f); }
  }
}

static void think() {
  goal[SHADES] = goal[CHEVA] = goal[BARSA] = goal[STACHE] = 0;
  gym.k = GY_NONE;
  F.li.on = false;
  dancing = false;
  sing *= expf(-dT * 7);
  beatPulse *= expf(-dT * 6);
  joy *= expf(-dT / 70);
  noBlink = false;
  quietNow = running() || picking();
  gymTalk = act >= A_BENCH;
  if (running() && millis() - wordMs > 6000) { word = W_IDLE; wordT = T; }     // the Pi went quiet in the middle of a run
  senses();
  bool party = Show::partyOn() || Show::spinning();
  if (jackMs && millis() - jackMs < 60000) {                      // jackpot: grin, party, dizzy, over
    if (Show::spinning()) jackSpun = true;
    if (party) jackParty = true;
    if (jackSpun && !Show::spinning()) { jackSpun = false; doReact(R_DIZZY, 4.4f); }
    if (jackParty && !party && react == R_NONE) { jackMs = 0; jackOver = true; }
  }
  if (party || song()) idleT = T;
  if ((running() || picking()) && act != A_NONE) { dropAct(4); gymTalk = false; }     // work comes first
  if (wantAct != A_NONE) {
    if (millis() - wantMs > 10000 || running() || picking()) wantAct = A_NONE;
    else if (!party && !song() && react != R_OOPS && !(ended() && T - wordT < 9) && T > .3f) {
      react = R_NONE; asleep = false; idleT = T;
      dropAct(1);
      startAct(wantAct);
      wantAct = A_NONE;
      gymTalk = act >= A_BENCH;
    }
  }

  bool film = Stage::draws() && Stage::scene() == Stage::VIDEO;     // a video comes before the face of the jackpot
  if (film && (react == R_JACK || react == R_DIZZY)) react = R_NONE;
  if (reacting()) {}
  else if (running()) runFace();
  else if (party && !film) partyFace();
  else if (picking() && T - wordT < (word >= W_GOT ? 4 : 60)) pickFace();
  else if (ended() && T - wordT < 9) endFace();
  else if (Beat::live()) songFace();
  else if (song()) partyFace();
  else idleFace();
  if (running() || ended()) idleT = T;

  if (!running() && !picking()) {                                 // talks with its mouth
    float o = talkOpen();
    if (o >= 0 && goal[GRIT] < .3f && goal[STICK] < .3f && goal[WAVE] < .3f && goal[MA] > .5f) { goal[MO] = max(goal[MO] * .4f, o); goal[MW] = min(goal[MW], 30.0f) + (o > 8 ? -3 : 2); goal[TEETH] = max(goal[TEETH], .5f); goal[TONGUE] = max(goal[TONGUE], .5f); }
  }
  if (T - capAt < capLen && F.bars.a < .1f) {                     // a big open mouth would cover the words: head up
    float over = 186 + goal[FY] + goal[MO] * goal[MA] + max(goal[MK], 0.0f) * .45f - 207;
    if (over > 0) goal[FY] -= min(over, 24.0f);
  }
  if (goal[SHADES] > 0 && cur[SHADES] > .7f) { goal[GLOW] = 0; goal[LB0] = goal[LB1] = .3f; }
  goal[TR] = goal[CR] * .13f + 6; goal[TG] = goal[CG] * .09f + 1; goal[TB] = goal[CB] * .12f + 5;
  // the screen itself: very dim while it sleeps, half as bright in a dark room (the camera tells)
  static bool dark = false;
  if (!lightMs || millis() - lightMs > 9000) dark = false;
  else if (light < 9) dark = true;
  else if (light > 15) dark = false;
  int bl = Display::settings().backlight, want = asleep && react == R_NONE ? max(bl / 4, 14) : dark ? max(bl / 2, min(bl, 30)) : bl;
  if (want != blNow) { blNow = want; Display::setBacklight(want); }
}

// ------------------------------------------------ values -> picture, boxes ---
static void layout() {
  // blinking
  if (blinkT >= 0) { blinkT += dT; if (blinkT > .26f) { blinkT = -1; nextBlink = T + (rand32() % 6 ? rf(1.6f, 5) : .16f); } }
  else if (T > nextBlink && shNow == BOX && !asleep && !noBlink) blinkT = 0;
  if (shWant != shNow && blinkT < 0) blinkT = 0;                  // another eye shape: behind closed lids
  float shut = blinkT < 0 ? 0 : blinkT < .08f ? blinkT / .08f : blinkT < .12f ? 1 : 1 - (blinkT - .12f) / .14f;
  shut = ease(shut);
  if (blinkT >= .08f && blinkT < .12f + dT) shNow = shWant;
  if (shNow == SPIRAL || shNow == STAR) shPhase += dT * (shNow == SPIRAL ? 2.4f : 1);

  Col c = {clampf(cur[CR], 0, 255), clampf(cur[CG], 0, 255), clampf(cur[CB], 0, 255)};
  float co = cosf(cur[ROT]), si = sinf(cur[ROT]), fx = cur[FX], fy = cur[FY];
  for (int i = 0; i < I_COUNT; i++) now_[i].key = 0;

  setBox(I_BACK, 0, 0, TFT_W - 1, TFT_H - 1, F.li.on ? sum(&F.li, sizeof F.li) : 1);      // the disco lights: everything
  Col want = {goal[TR], goal[TG], goal[TB]};
  if (fabsf(want.r - waveTint.r) + fabsf(want.g - waveTint.g) + fabsf(want.b - waveTint.b) > 5) { waveTint = want; wave = 0; }
  for (int n = 0; n < 2 && wave <= TY - EYE_ROW; n++, wave++)
    for (int r : {EYE_ROW - 1 - wave, EYE_ROW + wave})
      if (r >= 0 && r < TY) { rowTint[r] = waveTint; dirty[r] = (1u << TX) - 1; }

  // the face is a ball, not a poster: when it looks to one side, the eye on that side goes round the corner and gets
  // narrower. And it stretches when it moves up or down quickly.
  bool work = running() || picking();
  float turn = clampf(cur[PX] * .7f + fx / 60, -1, 1) * clamp01(1.6f - fabsf(cur[EX] - 62) / 30), st = work ? 0 : clampf(fabsf(vel[FY]) / 1500, 0, .15f);
  for (int i = 0; i < 2; i++) {
    float s = i ? 1 : -1;
    EyeD &e = F.eye[i];
    float ox = s * (cur[EX] - 2.5f * fabsf(turn)) + turn * 4, oy = -24 + cur[GAP] * s + cur[EY0 + i];      // place around the turning point (160, 120)
    e.cx = 160 + fx + ox * co - oy * si;
    e.cy = 120 + fy + ox * si + oy * co;
    float w = max(cur[EW0 + i], 8.0f) * (1 - .10f * s * turn) * (1 - st * .5f), h = max(cur[EH0 + i], 5.0f) * (1 - .035f * s * turn) * (1 + st);
    h = lerp(h, 6, shut);
    w *= 1 + shut * .1f;
    e.w = w; e.h = h;
    e.r = min(w, h) * .42f;
    e.c = co; e.s = si;
    e.lt = clampf(cur[LT0 + i], 0, .95f) * (1 - shut); e.la = -s * cur[LA0 + i] * (1 - shut);
    e.lb = clampf(cur[LB0 + i], 0, .9f) * (1 - shut); e.lc = cur[LC] * (1 - shut);
    float pr = min(w, 90.0f) * .29f * clampf(cur[PS], .2f, 1.6f);
    e.pr = min(pr, w * .42f);
    e.px = clampf(cur[PX] * (w * .5f - e.pr * .72f) - s * cur[CROSSE] * w * .2f, -w * .4f, w * .4f);
    e.py = clampf(cur[PY], -1.2f, 1.2f) * (h * .5f - e.pr * .7f) * .85f;
    e.glow = clampf(cur[GLOW], 0, 1.3f);
    e.phase = shPhase; e.flip = -s;
    e.shape = shNow;
    e.glyph = glE[i] ? glE[i] : gl1; e.glyph2 = glE[i] ? glE[i] : gl2;
    if (shNow == GLYPH && glE[i]) e.phase = 0;
    e.top = mix(c, WHITE, .42f); e.bot = mix(c, INK, .10f);
    float m = glowR * e.glow + 3, ex = fabsf(co) * w * .5f + fabsf(si) * h * .5f + m, ey = fabsf(si) * w * .5f + fabsf(co) * h * .5f + m;
    if (shNow == STAR || shNow == HEART || shNow == CROSS) { ex += 6; ey += 6; }
    e.x0 = max((int)(e.cx - ex), 0); e.x1 = min((int)(e.cx + ex), TFT_W - 1); e.y0 = (int)(e.cy - ey); e.y1 = (int)(e.cy + ey);
    uint32_t h1 = 2166136261u;
    for (float v : {e.cx, e.cy, e.w, e.h, e.px, e.py, e.pr}) h1 = q(h1, v, .12f);
    for (float v : {e.lt, e.la, e.lb, e.lc, e.s}) h1 = q(h1, v, .002f);
    for (float v : {c.r, c.g, c.b}) h1 = q(h1, v, 2);
    h1 = q(q(h1, e.glow, .04f), shNow == BOX || shNow == HEART ? 0 : e.phase, .02f) + shNow * 77 + e.glyph * 5 + e.glyph2;
    setBox(I_EYE0 + i, e.x0, e.y0, e.x1, e.y1, h1);

    BrowD &b = F.brow[i];
    b.a = clamp01(cur[BV]);
    float bx = ox, by = oy - max(cur[EH0 + i], 50.0f) * .5f - 13 + cur[BY0 + i] + max(cur[LT0 + i], 0.0f) * 22, hw = 27, sl = s * cur[BA0 + i];
    auto put = [&](float x, float y, float &X, float &Y) { X = 160 + fx + x * co - y * si; Y = 120 + fy + x * si + y * co; };
    put(bx - hw, by + hw * sl * -1, b.ax, b.ay);
    put(bx + hw, by + hw * sl, b.bx, b.by);
    if (s > 0) { put(bx - hw, by + hw * sl, b.ax, b.ay); put(bx + hw, by - hw * sl, b.bx, b.by); }
    else { put(bx - hw, by + hw * sl, b.ax, b.ay); put(bx + hw, by - hw * sl, b.bx, b.by); }
    b.t = 4.6f; b.c = e.top;
    if (b.a > .02f) {
      b.x0 = (int)min(b.ax, b.bx) - 6; b.x1 = (int)max(b.ax, b.bx) + 6; b.y0 = (int)min(b.ay, b.by) - 6; b.y1 = (int)max(b.ay, b.by) + 6;
      uint32_t h2 = 2166136261u;
      for (float v : {b.ax, b.ay, b.bx, b.by}) h2 = q(h2, v, .12f);
      setBox(I_BROW0 + i, b.x0, b.y0, b.x1, b.y1, q(q(h2, b.a, .03f), c.r + c.g * 3 + c.b * 7, 6));
    }
  }

  // mouth
  float there = clamp01(cur[MA]), mw = clampf(cur[MW] * there, 3, 70), mo = max(cur[MO] * there, 0.0f), mk = cur[MK] * there, ox = cur[MX] + turn * 7, oy = 66;
  M.cx = 160 + fx + ox * co - oy * si;
  float my = 120 + fy + ox * si + oy * co, sl = si + cur[MT];
  M.W = mw; M.th = 6.5f; M.lip = mix(c, WHITE, .25f);
  M.teeth = clamp01(cur[TEETH]); M.tongue = clamp01(cur[TONGUE]); M.grit = clamp01(cur[GRIT]); M.stick = clampf(cur[STICK], 0, 1.3f);
  M.x0 = max((int)(M.cx - mw - 13), 0); M.x1 = min((int)(M.cx + mw + 13), TFT_W - 1);
  M.oval = mw < 18 && mo > 3 && M.grit < .3f;
  M.ory = mo * .5f + 1.5f; M.ocy = my + mo * .3f;
  float lo = 1e9f, hi = -1e9f, open = clamp01(mo / 22);
  for (int x = M.x0; x <= M.x1; x++) {
    float t = clampf((x + .5f - M.cx) / mw, -1, 1), e = 1 - t * t, y = my + sl * t * mw - mk * .5f + cur[WAVE] * 4 * sinf(t * 7.5f + T * 6);
    float env = sqrtf(e), a = y + mk * e * (1 - .75f * open) - mo * .18f * env * (1 - open), b = a + mo * env + mk * e * .75f * open * (mk > 0 ? .5f : 1);
    if (b < a) b = a;
    M.top[x] = a; M.bot[x] = b;
    lo = min(lo, a); hi = max(hi, b);
  }
  for (int x = M.x0; x <= M.x1; x++) {
    int l = max(x - 1, M.x0), r = min(x + 1, M.x1);
    float n = r - l ? 1.0f / (r - l) : 1, s1 = (M.top[r] - M.top[l]) * n, s2 = (M.bot[r] - M.bot[l]) * n;
    M.nt[x] = 1 / sqrtf(1 + s1 * s1); M.nb[x] = 1 / sqrtf(1 + s2 * s2);
    l = max(x - 3, M.x0); r = min(x + 3, M.x1);
    float a = M.top[l], b = a, c1 = M.bot[l], d1 = c1;
    for (int k = l + 1; k <= r; k++) { a = min(a, M.top[k]); b = max(b, M.top[k]); c1 = min(c1, M.bot[k]); d1 = max(d1, M.bot[k]); }
    M.tl[x] = (int16_t)floorf(a); M.th_[x] = (int16_t)ceilf(b); M.bl[x] = (int16_t)floorf(c1); M.bh[x] = (int16_t)ceilf(d1);
  }
  if (M.oval) { lo = min(lo, M.ocy - M.ory); hi = max(hi, M.ocy + M.ory); }
  M.y0 = (int)lo - 13; M.y1 = (int)hi + 13 + (int)(M.stick * 6);
  uint32_t h3 = 2166136261u;
  for (float v : {M.cx, my, mw, mo, mk}) h3 = q(h3, v, .12f);
  for (float v : {sl, M.teeth, M.tongue, M.grit, M.stick, cur[WAVE]}) h3 = q(h3, v, .02f);
  if (cur[WAVE] > .03f) h3 = q(h3, T, .01f);
  if (there > .08f) setBox(I_MOUTH, M.x0, M.y0, M.x1, M.y1, q(h3, c.r + c.g * 3 + c.b * 7, 6));
  if (cur[STACHE] > .03f) {
    F.st = {M.cx, my - 19 - (1 - clamp01(cur[STACHE])) * 30, clamp01(cur[STACHE]), cosf(sl), sinf(sl)};
    setBox(I_STACHE, F.st.x - 56, F.st.y - 24, F.st.x + 56, F.st.y + 26, q(q(q(q(7, F.st.x, .2f), F.st.y, .2f), F.st.a, .03f), sl, .004f));
  }

  F.gym = gym;
  if (gym.k == GY_BAR) {
    float y = gym.y + fy * .12f, tl = fabsf(gym.a) * 1.2f;
    F.gym.y = y;
    uint32_t h = q(q(17, y, .1f), gym.a, .1f);
    if (gym.l > .01f) setBox(I_GYM0, 0, y - tl - 53, 62, y + tl + 53, q(h, gym.l, .002f));
    if (gym.r > .01f) setBox(I_GYM1, 258, y - tl - 53, 319, y + tl + 53, q(h, gym.r, .002f));
    setBox(I_GYM2, 0, y - tl - 10, 319, y + tl + 10, h);
    if (gym.h > .01f) {
      float d = (1 - ease(gym.h)) * (262 - y);
      if (y - tl + d - 12 < 239) { setBox(I_GYM3, 28, y - tl + d - 12, 88, 239, q(h, gym.h, .005f)); setBox(I_GYM4, 232, y - tl + d - 12, 292, 239, q(h, gym.h, .005f)); }
    }
  } else if (gym.k == GY_DUMB) {
    setBox(I_GYM0, 0, gym.y - 22, 62, 239, q(23, gym.y, .1f));
    setBox(I_GYM1, 258, gym.a - 22, 319, 239, q(29, gym.a, .1f));
  } else if (gym.k == GY_HANDS) {
    setBox(I_GYM0, 0, gym.y - 18, 62, 239, q(41, gym.y, .1f));
    setBox(I_GYM1, 258, gym.a - 18, 319, 239, q(43, gym.a, .1f));
  } else if (gym.k == GY_PUSH) {
    uint32_t h = q(q(37, gym.y, .002f), gym.a, .002f);
    float top = 112 + gym.y * 30 + (1 - ease(gym.a)) * 130;
    setBox(I_GYM0, 0, top, 68, 239, h);
    setBox(I_GYM1, 252, top, 319, 239, h);
  } else if (gym.k == GY_ARMS) {
    uint32_t h = q(q(31, gym.y, .008f), gym.a, .002f);
    float top = 106 + (1 - ease(gym.a)) * 130;
    setBox(I_GYM0, 12, top, 96, 239, h);
    setBox(I_GYM1, 224, top, 308, 239, h);
  }

  F.blush = {112, 158 + fy, clamp01(cur[CHEEK]) * .6f};
  if (F.blush.a > .02f) setBox(I_BLUSH, 24, F.blush.y - 12, 296, F.blush.y + 12, q(q(1, F.blush.y, .3f), F.blush.a, .02f));
  F.chev.a = clamp01(cur[CHEVA]); F.chev.phase = T * 1.7f;
  if (F.chev.a > .03f) {
    bool l = F.chev.dir < 0 || F.chev.dir > 1.5f, r = F.chev.dir > 0;
    setBox(I_CHEV, l ? 4 : 232, CH_Y - 20, r ? 316 : 88, CH_Y + 20, q(q(3, F.chev.a, .03f), F.chev.phase, .04f));
  }
  if (cur[SHADES] > .02f) {
    F.gl = {lerp(-50, 100, cur[SHADES]) + fy, 160 + fx, fmodf(T * 170, 620) - 200, cur[ROT]};
    setBox(I_GLASS, F.gl.x - 120, F.gl.y - 40, F.gl.x + 120, F.gl.y + 40, q(q(q(q(5, F.gl.y, .2f), F.gl.x, .2f), F.gl.glint, 2), F.gl.rot, .003f));
  }
  F.bars.a = clamp01(cur[BARSA]);
  if (F.bars.a > .03f) {
    if (dancing) {                                                // what the song really does: 8 bands, the low ones in the middle, outside or left
      F.bars.lo = hex(Beat::colour(1)); F.bars.hi[0] = hex(Beat::colour(0)); F.bars.hi[1] = mix(F.bars.hi[0], WHITE, .4f);
      int st = Beat::seed() % 3;
      for (int i = 0; i < 20; i++) {
        float m = fabsf(i - 9.5f) / 9.5f, p = (st == 0 ? m : st == 1 ? 1 - m : i / 19.0f) * 7;
        int k = min((int)p, 6);
        float v = lerp(Beat::band(k), Beat::band(k + 1), p - k), t = 4 + 54 * v * sqrtf(v);
        F.bars.h[i] = (uint8_t)(F.bars.h[i] + (t - F.bars.h[i]) * (t > F.bars.h[i] ? .8f : .35f));
      }
    } else for (int i = 0; i < 20; i++) {
      F.bars.lo = PINK; F.bars.hi[0] = AMBER; F.bars.hi[1] = CYAN;
      float v = .35f + .65f * fabsf(sinf(T * (2.1f + (i * 7 % 5) * .6f) + i * 1.7f)), t = 6 + v * (12 + 40 * beatPulse) * (1 - fabsf(i - 9.5f) * .012f);
      F.bars.h[i] = (uint8_t)(F.bars.h[i] + (t - F.bars.h[i]) * (t > F.bars.h[i] ? .6f : .22f));
    }
    setBox(I_BARS, 0, TFT_H - 62, TFT_W - 1, TFT_H - 1, sum(&F.bars, sizeof F.bars));
  } else memset(F.bars.h, 0, sizeof F.bars.h);

  int32_t vb = Power::vbatMv();
  F.bat.on = vb > 3000 && vb < VBAT_LOW_MV;
  if (F.bat.on) {
    F.bat.pct = constrain((int)((vb - 10200) / 10), 6, 100);
    F.bat.blink = fmodf(T, 1) < .6f;
    setBox(I_BAT, 284, 8, 312, 21, 9 + F.bat.blink + F.bat.pct * 4);
  }

  // caption: typed letter by letter
  Caption &cp = F.cap;
  float ct = T - capAt;
  cp.n = 0;
  if (*capText && ct < capLen) {
    int show = (int)(ct * (work ? 34 : 27)) + 1, n = strlen(capText), w = 0;
    for (int i = 0; i < n && i < 40; i++) {
      Glyph &g = cp.g[i];
      if (!glyphOf(&cp18, capText[i], capText[i + 1], g)) g = {nullptr, 0, 0, 0, 0, 6};
      cp.x[i] = w;
      w += g.adv;
    }
    cp.n = min(show, n);
    int x0 = (TFT_W - w) / 2;
    for (int i = 0; i < n && i < 40; i++) cp.x[i] += x0;
    cp.y = F.bars.a > .1f ? 4 : 218; cp.x0 = x0;                  // above the face while the music bars are up cp.x1 = x0 + w;
    cp.a = clamp01((capLen - ct) * 5);
    cp.c = mix(c, WHITE, .55f);
    setBox(I_CAP, x0 - 2, cp.y - 1, x0 + w + 2, cp.y + 23, q(q(sum(capText, n), cp.n + cp.y * 64, 1), cp.a, .06f) + (uint32_t)(c.r / 6));
  }

  for (int i = 0; i < PARTS; i++) {
    D[i] = P[i];
    Part &p = D[i];
    if (p.k == K_NONE || p.a < .02f) continue;
    float r = p.size * (p.k == K_DROP ? 1.9f : p.k == K_ZED || p.k == K_ASK || p.k == K_BANG ? 1.7f : p.k == K_SQUARE ? 1.5f : p.k == K_SNOW ? 1.1f : 1.35f) + (p.k == K_FLY ? 9 : 3);
    p.x0 = max((int)(p.x - r), 0); p.x1 = min((int)(p.x + r), TFT_W - 1); p.y0 = (int)(p.y - r); p.y1 = (int)(p.y + r);
    uint32_t h = p.k;
    for (float v : {p.x, p.y, p.size}) h = q(h, v, .2f);
    for (float v : {p.rot, p.a}) h = q(h, v, .04f);
    if (p.k == K_CONF || p.k == K_COIN || p.k == K_FLY) h = q(h, p.age, .01f);
    setBox(I_PART + i, p.x0, p.y0, p.x1, p.y1, h);
  }
}

static void nextFrame(uint32_t ms) {
  dT = max((ms - lastMs) / 1000.0f, .001f);
  lastMs = ms;
  Tp = T;
  T = (ms - t0) / 1000.0f;
  newWord = freshWord; newReact = freshReact; newAct = freshAct;
  freshWord = freshReact = freshAct = false;
  think();
  if (dancing && Stage::words()) capLen = 0;                      // the lyrics are there now
  float dt = min(dT, .08f);
  moveSprings(dt);
  moveParts(dt);
  memcpy(old, now_, sizeof old);
  danceIn = clampf(danceIn + (dancing ? dt * 4 : -dt * 4), 0, 1);
  if (danceIn > 0) {                                              // the moves that sit on the beat
    static float keep[VN];
    memcpy(keep, cur, sizeof keep);
    for (int i = 0; i < VN; i++) cur[i] += onBeat_[i] * danceIn;
    layout();
    memcpy(cur, keep, sizeof keep);
  } else layout();
  for (int i = 0; i < I_COUNT; i++)
    if (old[i].key != now_[i].key) { mark(old[i]); mark(now_[i]); }
  bool stage = dancing && Stage::draws();
  if (stage) {
    bool bat = old[I_BAT].key != now_[I_BAT].key;
    Stage::frame(ms, dirty, !onStage);
    if (bat) { mark(old[I_BAT]); mark(now_[I_BAT]); }             // a low battery is shown in every scene
  } else {
    if (onStage) for (uint32_t &d : dirty) d = (1u << TX) - 1;    // the face comes back
    Stage::overFace(ms, dirty, dancing);
  }
  onStage = stage;
  cutY = cutX = 0;
  frameN++;
}

// ================================================================== PUBLIC ==
bool on() { return active; }
uint32_t frames() { return frameN; }

void show() {
  static bool ready = false;
  if (!ready) {
    ready = true;
    setupSprings();
    for (int x = 0; x < TFT_W; x++) { float d = (x - 160) / 215.0f; bgX[x] = d * d; }
  }
  rnd ^= micros() | 1;
  if (!rnd) rnd = 1;
  active = true;
  uint32_t ms = millis();
  // the times of the run words count from t0: move them to the new start
  float shift = (ms - t0) / 1000.0f;
  wordT -= shift;
  if (wordT > -3) { wordT = 0; freshWord = true; }                // it started a moment ago: from the beginning
  t0 = lastMs = ms;
  frameMs = ms - 100;
  T = Tp = 0;
  capAt = -100; capLen = 0;
  react = R_NONE;
  armKnown = false;
  act = A_NONE; actNext = 3.5f; idleT = 0; asleep = false; blNow = Display::settings().backlight; noticeT = -100; quietNow = false;
  gazeNext = 1.2f; nextBlink = 1.5f; blinkT = -1; pokeT = -100; pokes = 0;
  for (Part &p : P) p.k = K_NONE;
  memset(vel, 0, sizeof vel);
  wear(CALM);
  goal[SHADES] = goal[CHEVA] = goal[BARSA] = goal[STACHE] = 0;
  goal[TR] = goal[TG] = goal[TB] = 0;
  memcpy(cur, goal, sizeof cur);
  cur[EH0] = cur[EH1] = 5; cur[EW0] = cur[EW1] = 92;              // starts as two lines of light, then the eyes open
  cur[MW] = 4; cur[MK] = 0;
  shNow = shWant = BOX;
  if (jackMs && ms - jackMs < 8000) doReact(R_JACK, 1.8f);
  memset(now_, 0, sizeof now_);
  memset(tileSum, 0, sizeof tileSum);
  for (uint32_t &d : dirty) d = (1u << TX) - 1;                   // everything is new
  for (Col &t : rowTint) t = {0, 0, 0};
  waveTint = {0, 0, 0};
  wave = 99;
  danceIn = 0;
  onStage = false;
  cutY = TY;
}
void hide() {
  active = false;
  if (blNow != Display::settings().backlight) Display::setBacklight(Display::settings().backlight);
}
// "FA <act>" from the web page: do this now
void onAct(char *s) {
  static const struct { const char *n; Act a; } A[] = {{"bench", A_BENCH}, {"curls", A_CURLS}, {"pushups", A_PUSHUP}, {"flex", A_FLEX}, {"sixseven", A_SIXSEVEN}, {"pong", A_PONG}, {"rocket", A_LIFTOFF}, {"sheep", A_SHEEP}, {"scan", A_SCAN}};
  while (*s == ' ') s++;
  for (const auto &k : A) if (!strcmp(k.n, s)) { wantAct = k.a; wantMs = millis(); }
}
// the gym, for the page ("gy"): 0 = nothing; barbell, dumbbells, arms, push-ups, open hands (67) with their numbers
void gymState(char *b, size_t n) {
  if (!active || gym.k == GY_NONE) { strlcpy(b, "0", n); return; }
  bool arms = gym.k == GY_ARMS || gym.k == GY_PUSH;
  snprintf(b, n, "%d,%d,%d,%d,%d,%d", gym.k, (int)lroundf(gym.y * (arms ? 100 : 1)), (int)lroundf(gym.a * (arms ? 100 : 1)), (int)lroundf(gym.l * 10), (int)lroundf(gym.r * 10), (int)lroundf(gym.h * 100));
}
// Dances to a song: dance, beat (3 decimals of it as a whole number), beats per minute, energy, seed ("dn" for the page)
bool danceState(char *b, size_t n) {
  if (!active || !dancing) return false;
  snprintf(b, n, "%d,%ld,%d,%d,%d", Beat::dance(), lroundf(fmodf(Beat::phase(), 4096) * 1000), Beat::bpm(), (int)lroundf(Beat::energy() * 100), Beat::seed());
  return true;
}
bool atWork() { return (running() || picking()) && millis() - wordMs < 6000; }
// What the screen shows, for the telemetry: on, look, pupils, mouth, sunglasses, colour ("fc" in comms.cpp)
void state(char *b, size_t n) {
  if (!active) { strlcpy(b, "0", n); return; }
  snprintf(b, n, "1,%d,%d,%d,%d,%d,\"%02x%02x%02x\"", worn, (int)lroundf(cur[PX] * 100), (int)lroundf(cur[PY] * 100), (int)lroundf(cur[MO]), goal[SHADES] > 0,
           (int)clampf(goal[CR], 0, 255), (int)clampf(goal[CG], 0, 255), (int)clampf(goal[CB], 0, 255));
}

// Draws for at most ~1.5 ms while the robot works, ~5 ms otherwise, then lets the rest of the program run.
void loop(uint8_t *buf, size_t size) {
  if (!active || size < TFT_W * TH * 2) return;
  bool work = running() || picking() || Turn::active();
  uint32_t us = micros(), budget = work ? 700 : 4000;
  static uint32_t spent = 0;                                      // microseconds of drawing in this picture
  if (cutY >= TY) {                                               // picture finished: time for the next one?
    if (!work && Stage::unpack(budget)) return;                   // first the next picture of the sharp video
    uint32_t ms = millis(), rest = work ? max((unsigned long)45, spent / 550UL) : max(asleep ? 60UL : 30UL, spent / 850UL);
    if (ms - frameMs < rest) return;                              // at most 55 % of the time while it works
    frameMs = ms;
    spent = 0;
    glowR = work ? 9 : 13;
    maxTiles = work ? 10 : TX;
    nextFrame(ms);
  }
  bool more;
  do more = slice(buf); while (more && micros() - us < budget);
  spent += micros() - us;
  if (!more) for (uint32_t &d : dirty) d = 0;
}

// ------------------------------------------------------------------- touch ---
bool touch(bool down, int x, int y) {
  static bool was = false;
  static uint32_t downMs = 0, tapMs = 0, offMs = 0;
  static int lx = 0, ly = 0, taps = 0;                            // short taps in a row
  uint32_t ms = millis();
  if (down) offMs = 0;
  else if (was) {                                                 // a light finger flickers: gone only after 45 ms
    if (!offMs) offMs = ms;
    if (ms - offMs < 45) return false;
  }
  bool out = false;
  if (down && !was) {
    if (asleep) { asleep = false; doReact(R_WAKE, 1.3f); }
    idleT = T;
    if (act != A_NONE) dropAct(rf(3, 6));
    if (!tapMs || ms - tapMs > 650) taps = 0;
    if (taps >= 2) out = true;                                    // the third quick tap: back to the menu
    downMs = ms;
    petX = lx = x; petY = ly = y;
    petSum = 0;
    if (!out) {
      spawn(K_RING, x, y, 0, 0, 6, .5f, WHITE)->grow = 80;
      if (T - pokeT > 9) pokes = 0;
      pokes++;
      pokeT = T;
      bool busy = running();
      if (react != R_OOPS) {
        if (!busy && pokes >= 7) { doReact(R_FURIOUS, 2.6f); pokes = 0; }
        else if (!busy && pokes == 5) doReact(R_GRUMPY, 2.2f);
        else {
          int eye = -1;
          for (int i = 0; i < 2; i++) if (fabsf(x - F.eye[i].cx) < 42 && fabsf(y - F.eye[i].cy) < 48) eye = i;
          if (busy) doReact(R_POKE, .7f);
          else if (eye >= 0) doReact(R_POKE_EYE, 1.3f, eye);
          else if (y > 150 && abs(x - 160) < 70) doReact(R_TICKLE, 1.3f);
          else doReact(R_POKE, 1.1f);
          if (taps == 1) say("One more tap!", 1.7f, true);
          else if (busy || pokes == 1) say("Tap 3 times for the menu", 2.6f, true);
        }
      }
      Show::click();
    }
  } else if (down) {
    petSum += abs(x - lx) + abs(y - ly);
    lx = x; ly = y;
    petX = x; petY = y;
    if (petSum > 60 && ms - downMs > 250 && !running()) {         // stroking
      if (react != R_PET) hush();
      react = R_PET;
      reactEnd = T + .9f;
      pokes = 0;
      idleT = T;
    }
  } else if (was) {
    if (ms - downMs < 450 && petSum < 60) { tapMs = ms; taps++; }
    else tapMs = taps = 0;
  }
  was = down;
  if (out) { tapMs = offMs = 0; taps = 0; was = false; }
  return out;
}

#ifdef FACE_TEST                          // only for the simulator on the computer
void testAct(int a) { react = R_NONE; dropAct(1); if (a) startAct((Act)a); else idleT = T; }
void testFail(int v) { benchFail = v; }
int testNow() { return act; }
bool testRepaint(uint8_t *buf) {           // the whole picture again: must not change a pixel
  if (cutY < TY) return false;
  for (uint32_t &d : dirty) d = (1u << TX) - 1;
  cutY = 0; cutX = 0;
  int m = maxTiles; maxTiles = TX;
  while (slice(buf)) {}
  maxTiles = m;
  for (uint32_t &d : dirty) d = 0;
  return true;
}
void testJoy(float j) { joy = j; }
#endif

}  // namespace Face
