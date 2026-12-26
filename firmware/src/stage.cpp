#include "stage.h"
#include "beat.h"
#include "lights.h"
#include "ui_config.h"
#include "src/libs/tjpgd/tjpgd.h"

namespace Stage {

struct Col { float r, g, b; };
static inline float clampf(float v, float a, float b) { return v < a ? a : v > b ? b : v; }
static inline float clamp01(float v) { return v < 0 ? 0 : v > 1 ? 1 : v; }
static inline float lerp(float a, float b, float t) { return a + (b - a) * t; }
static inline float ease(float t) { t = clamp01(t); return t * t * (3 - 2 * t); }
static inline float frac(float v) { return v - floorf(v); }
static inline Col mix(const Col &a, const Col &b, float t) { return {lerp(a.r, b.r, t), lerp(a.g, b.g, t), lerp(a.b, b.b, t)}; }
static inline Col times(const Col &a, float k) { return {a.r * k, a.g * k, a.b * k}; }
static inline Col hex(uint32_t c) { return {float(c >> 16 & 255), float(c >> 8 & 255), float(c & 255)}; }
static inline uint32_t dice(uint32_t a, uint32_t b) {
  uint32_t h = a * 0x9E3779B1u ^ (b + 0x7F4A7C15u) * 0x85EBCA6Bu;
  h ^= h >> 15; h *= 0xC2B2AE35u; h ^= h >> 13;
  return h;
}
static const Col WHITE = {255, 255, 255}, INK = {11, 4, 7};
static const int TW = 16, TH = 8, TX = TFT_W / TW, TY = TFT_H / TH;

// ============================================================= WHAT THE PI SAYS ==
struct Cue { bool on; int no; uint32_t at; uint8_t scene; int8_t led; uint8_t var; Col a, b; };
static Cue cur, nxt;
static bool on_ = false;
static uint32_t lineMs = 0;

struct Word { int16_t x, y, w, h; uint16_t at; };                 // at: in 10 ms after the card
static const int CARDS = 4, WORDS = 24, CARD_BYTES = 7296, PIECE = 900;
struct Card { int no; bool big; uint32_t at, end; int16_t w, h; uint8_t n; uint16_t bytes, got; Word word[WORDS]; uint8_t px[CARD_BYTES]; };
static Card card[CARDS];                                          // no = -1: free

static const int VW = 64, VH = 48, VBYTES = VW * VH / 2;          // the video: 64 x 48 dots
struct Pic { int no; uint8_t got; uint32_t at; uint8_t px[VBYTES]; };
static Pic pic[4];
static int picNow = -1;

static const int FW = 192, FH = 144, SHOTS = 4, PART = 1080;      // the sharp video
struct Shot { int no; uint32_t at; uint16_t bytes; uint8_t got, parts; float gain; };
static Shot shot[SHOTS];                                          // JPEGs that wait for their moment, no = -1: free
static uint16_t *film = nullptr;
static uint8_t *jpgs = nullptr, *jwork = nullptr;
static uint32_t shotRoom = 0, workRoom = 0;
static int unpacking = -1;                                        // the one that is unpacked now
static bool sharp = false, filmNew = false;
static float filmGain = 1;

static int unbase64(const char *s, uint8_t *out, int room) {      // returns the number of bytes, -1 = damaged
  uint32_t v = 0;
  int bits = 0, n = 0;
  for (; *s && *s != '='; s++) {
    char c = *s;
    int d = c >= 'A' && c <= 'Z' ? c - 'A' : c >= 'a' && c <= 'z' ? c - 'a' + 26 : c >= '0' && c <= '9' ? c - '0' + 52 : c == '+' ? 62 : c == '/' ? 63 : -1;
    if (d < 0) return -1;
    v = v << 6 | d;
    if ((bits += 6) >= 8) { bits -= 8; if (n >= room) return -1; out[n++] = v >> bits; }
  }
  return n;
}

static void over() {
  on_ = cur.on = nxt.on = false;
  for (Card &c : card) c.no = -1;
  for (Pic &p : pic) p.no = -1;
  picNow = -1;
  for (Shot &q : shot) q.no = -1;
  unpacking = -1;
  sharp = false;
  Lights::force(-1);
}

static int num(char *s, char *&e) { return (int)constrain(strtol(s, &e, 10), -9000000L, 9000000L); }      // a damaged line can hold any number

static void onScene(char *s) {
  char *e;
  uint32_t now = millis();
  int no = num(s, e);
  if (no < 0 || e == s) { over(); return; }
  long ms = num(e, e), sc = num(e, e), led = num(e, e);
  uint32_t a = strtoul(e, &e, 16) & 0xFFFFFF, b = strtoul(e, &e, 16) & 0xFFFFFF;
  long var = num(e, e);
  if (sc < 0 || sc >= SCENES || ms > 20000 || ms < -1800000 || led >= Lights::EFFECTS) return;      // a damaged line
  if (!on_) { over(); on_ = true; }
  lineMs = now;
  if (cur.on && cur.no == no) return;
  Cue c = {true, no, now + (uint32_t)ms, (uint8_t)sc, (int8_t)led, (uint8_t)var, hex(a), hex(b)};
  if (ms <= 0) { cur = c; if (nxt.no == no) nxt.on = false; }
  else nxt = c;
}

static void onCard(char *s) {
  char *e;
  uint32_t now = millis();
  int no = num(s, e), big = num(e, e);
  long ms = num(e, e), len = num(e, e);
  int w = num(e, e), h = num(e, e), n = num(e, e), bytes = (w + 3) / 4 * h;
  if (no < 0 || w < 1 || w > TFT_W || h < 1 || h > 120 || bytes > CARD_BYTES || n < 1 || n > WORDS || len < 1 || len > 60000 || ms > 20000 || ms < -60000) return;
  Card *c = nullptr;
  for (Card &k : card) if (k.no == no) c = &k;
  if (!c) for (Card &k : card) if (k.no < 0 || (int32_t)(now - k.end) > 200) { c = &k; break; }      // one that is over
  if (!c) return;
  if (c->no != no) { c->no = no; c->got = 0; }
  c->big = big; c->at = now + ms; c->end = c->at + len; c->w = w; c->h = h; c->bytes = bytes; c->n = 0;
  for (int i = 0; i < n; i++) {
    Word q;
    q.x = num(e, e); q.y = num(e, e); q.w = num(e, e); q.h = num(e, e);
    char *z = e;
    q.at = num(e, e);
    if (z == e || q.x < 0 || q.y < 0 || q.w < 1 || q.h < 1 || q.x + q.w > w || q.y + q.h > h) { c->no = -1; return; }
    c->word[c->n++] = q;
  }
}
static bool whole(const Card &c) { return c.no >= 0 && c.n && c.got == (1u << ((c.bytes + PIECE - 1) / PIECE)) - 1; }

static void onCardData(char *s) {
  char *e;
  int no = num(s, e), from = num(e, e);
  while (*e == ' ') e++;
  for (Card &c : card) {
    if (c.no != no || from < 0 || from % PIECE || from >= c.bytes) continue;
    int want = min((int)PIECE, c.bytes - from);
    if (unbase64(e, c.px + from, want) == want) c.got |= 1u << (from / PIECE);
  }
}

static void onVideo(char *s) {
  char *e;
  uint32_t now = millis();
  int no = num(s, e), part = num(e, e);
  long ms = num(e, e);
  while (*e == ' ') e++;
  if (no < 0 || part < 0 || part > 1 || ms < -2000 || ms > 5000) return;
  Pic *p = nullptr;
  for (Pic &k : pic) if (k.no == no) p = &k;
  if (!p) {                                                       // the oldest one, but never the one on the screen
    for (int i = 0; i < 4; i++) if (i != picNow && (!p || pic[i].no < 0 || (p->no >= 0 && (int32_t)(pic[i].at - p->at) < 0))) p = &pic[i];
    p->no = no;
    p->got = 0;
  }
  p->at = now + ms;
  if (unbase64(e, p->px + part * VBYTES / 2, VBYTES / 2) == VBYTES / 2) p->got |= 1 << part;
  sharp = false;
}

static void onShot(char *s) {
  char *e;
  uint32_t now = millis();
  int no = num(s, e), part = num(e, e), parts = num(e, e);
  long bytes = num(e, e), ms = num(e, e), gain = num(e, e);
  while (*e == ' ') e++;
  if (!film || no < 0 || bytes < 100 || bytes > (long)shotRoom || parts != (bytes + PART - 1) / PART || parts > 8 || part < 0 || part >= parts || ms < -2000 || ms > 5000 || gain < 0 || gain > 400) return;
  int k = -1;
  for (int i = 0; i < SHOTS; i++) if (shot[i].no == no) k = i;
  if (k == unpacking && k >= 0) return;
  if (k < 0) {                                                    // a free one, or the oldest
    for (int i = 0; i < SHOTS; i++) if (i != unpacking && (k < 0 || shot[i].no < 0 || (shot[k].no >= 0 && (int32_t)(shot[i].at - shot[k].at) < 0))) k = i;
    shot[k].no = no;
    shot[k].got = 0;
  }
  Shot &q = shot[k];
  if (q.got && q.bytes != bytes) q.got = 0;                       // a damaged number
  q.at = now + ms; q.bytes = bytes; q.parts = parts; q.gain = gain * .01f;
  int want = min((long)PART, bytes - part * PART);
  if (unbase64(e, jpgs + k * shotRoom + part * PART, want) == want) q.got |= 1 << part;
}

void onLine(char k, char *s) {
  if (k == 'P') onScene(s);
  else if (!on_) return;
  else if (k == 'Y') onCard(s);
  else if (k == 'Z') onCardData(s);
  else if (k == 'I') onVideo(s);
  else if (k == 'J') onShot(s);
}

void update() {
  static bool first = true;
  if (first) { first = false; over(); }
  if (!on_) return;
  uint32_t now = millis();
  if (now - lineMs > 2600 || !Beat::live()) { over(); return; }
  if (nxt.on && (int32_t)(now - nxt.at) >= 0) { cur = nxt; nxt.on = false; }
  Lights::force(cur.on ? cur.led : -1);
}

bool on() { return on_ && cur.on; }
bool draws() { return on() && cur.scene != FACE; }
Scene scene() { return on() ? (Scene)cur.scene : FACE; }
int number() { return on() ? cur.no : -1; }

// ================================================================== THE PICTURE ==
// Everything that a picture needs is written down once at its start: it is painted in pieces, and the lines of the Pi go on arriving.
static float t_, dt_, ph, fr, pulse, en, loud, band[8];
static int no_;
static Col A, B, AL, BL;                                          // the two colours of the scene, and lighter ones
static uint8_t scene_, var_;
static uint32_t touched[TY], before[TY];                          // tiles with something that moves: in this picture, in the last one
static int shownNo = -1;
static uint32_t cutMs = 0, seen[TY], lastMs = 0;                  // the new scene comes tile by tile over the old one

static void touch(float x0, float y0, float x1, float y1) {
  int a = max((int)x0 / TW, 0), b = min((int)x1 / TW, TX - 1), c = max((int)y0 / TH, 0), d = min((int)y1 / TH, TY - 1);
  if (x1 < 0 || y1 < 0 || a > b || c > d) return;
  uint32_t m = ((1u << (b - a + 1)) - 1) << a;
  for (int y = c; y <= d; y++) touched[y] |= m;
}

// ---- the words
struct Shown { const Card *c; float x, y, alpha, scale, tall, wide; int now; float since; Col col; };      // now: the word that is sung (-1: none yet)
static Shown shown[2];
static int shownN = 0;
static float singing = -1;

static void cards(uint32_t ms, bool face) {
  shownN = 0;
  singing = -1;
  for (const Card &c : card) {
    if (!whole(c) || shownN == 2) continue;
    float t = (int32_t)(ms - c.at) / 1000.0f, left = (int32_t)(c.end - ms) / 1000.0f;
    if (t < 0 || left <= 0) continue;
    Shown &s = shown[shownN++];
    s.c = &c;
    s.now = -1;
    for (int i = 0; i < c.n; i++) if (t * 100 >= c.word[i].at) s.now = i;
    s.since = s.now < 0 ? 0 : t - c.word[s.now].at / 100.0f;
    s.scale = c.big ? 1 + .20f * expf(-t * 13) : 1;
    s.alpha = clamp01(t * (c.big ? 14 : 7)) * clamp01(left * (c.big ? 12 : 7));
    s.x = (TFT_W - c.w) * .5f;
    s.y = c.big ? (face ? max(26.0f, c.h * .29f + 3) - c.h * .5f : (TFT_H - c.h) * .5f) : face ? 5 : TFT_H - 9 - c.h;
    if (c.big && face) s.scale *= .55f;                           // above the eyes
    static const float K[3] = {.55f, 1, .55f};
    s.col = c.big ? mix(c.no % 3 == 2 ? B : A, WHITE, K[c.no % 3]) : mix(A, WHITE, .45f);
    singing = max(singing, s.now < 0 ? 0.0f : clamp01(1.15f - s.since * 2.4f));
    touch(s.x - 26, s.y - 16, s.x + c.w + 26, s.y + c.h + 16);
    s.tall = c.big && face ? c.h * .3f : c.h * .5f;
    s.wide = c.big && face ? c.w * .3f : c.w * .5f;
  }
}
float sing() { return singing; }
bool words() { return shownN > 0; }

static inline float texel(const Card &c, int x, int y) {
  if (x < 0 || y < 0 || x >= c.w || y >= c.h) return 0;
  return (c.px[y * ((c.w + 3) >> 2) + (x >> 2)] >> (6 - (x & 3) * 2) & 3) * (1 / 3.0f);
}
static inline float between(const Card &c, float x, float y) {
  x -= .5f; y -= .5f;
  int ix = (int)floorf(x), iy = (int)floorf(y);
  float fx = x - ix, fy = y - iy;
  return lerp(lerp(texel(c, ix, iy), texel(c, ix + 1, iy), fx), lerp(texel(c, ix, iy + 1), texel(c, ix + 1, iy + 1), fx), fy);
}

void textRow(int y, int x0, int x1, float *R, float *G, float *B_) {
  for (int k = 0; k < shownN; k++) {
    const Shown &s = shown[k];
    const Card &c = *s.c;
    float v = y + .5f - s.y, e = s.tall + 14 - fabsf(v - c.h * .5f);
    if (v < -14 || v > c.h + 14) continue;
    // the scene gets darker behind the words, with a soft edge
    float dk = .78f * s.alpha * ease(e * (1 / 14.0f)), mid = s.x + c.w * .5f;
    if (dk > .004f) for (int x = x0; x <= x1; x++) {
      float m = (s.wide + 24 - fabsf(x - mid)) * (1 / 24.0f);
      if (m <= 0) continue;
      float d = 1 - dk * (m < 1 ? m : 1);
      R[x] *= d; G[x] *= d; B_[x] *= d;
    }
    auto put = [&](int x, const Col &q, float a) { R[x] += (q.r - R[x]) * a; G[x] += (q.g - G[x]) * a; B_[x] += (q.b - B_[x]) * a; };
    if (c.big) {
      float k1 = 1 / s.scale, cx = TFT_W * .5f, sy = (v - c.h * .5f) * k1 + c.h * .5f;
      bool still = fabsf(s.scale - 1) < .004f;
      int a = max(x0, (int)(cx - c.w * .5f * s.scale) - 2), b = min(x1, (int)(cx + c.w * .5f * s.scale) + 6);
      for (int x = a; x <= b; x++) {
        float sx = (x + .5f - cx) * k1 + c.w * .5f;
        float dark = texel(c, (int)floorf(sx) - 3, (int)floorf(sy) - 4);                   // its shadow
        if (dark > 0) put(x, INK, dark * .8f * s.alpha);
        float t = still ? texel(c, (int)floorf(sx), (int)floorf(sy)) : between(c, sx, sy);
        if (t > 0) put(x, s.col, t * s.alpha);
      }
      continue;
    }
    for (int i = 0; i < c.n; i++) {
      const Word &w = c.word[i];
      float up = i == s.now ? 4 * expf(-s.since * 7) : 0;                                  // a small jump when it is sung
      int wy = (int)floorf(v + up);
      if (wy < w.y || wy >= w.y + w.h) continue;
      int left = (int)s.x + w.x, a = max(x0, left), b = min(x1, left + w.w - 1);
      Col q = i > s.now ? Col{150, 146, 152} : i == s.now ? mix(s.col, WHITE, .75f * expf(-s.since * 3)) : mix(A, WHITE, .22f);
      for (int x = a; x <= b; x++) {
        float t = texel(c, x - (int)s.x, wy);
        if (t > 0) put(x, q, t * s.alpha);
      }
    }
  }
}

// ---- 1: the video as a wall of light dots
static Col ramp[16];
static const uint8_t RING[25] = {5, 4, 3, 4, 5, 4, 2, 1, 2, 4, 3, 1, 0, 1, 3, 4, 2, 1, 2, 4, 5, 4, 3, 4, 5};
static float dots[16][6];                                         // how much of a pixel is lit: by brightness and distance from the middle of its 5 x 5 field
// the sharp one: a JPEG of 192 x 144 becomes the film, a few blocks at a time, never while the screen is drawn from it
struct Src { const uint8_t *p; uint32_t n, pos; };
static size_t shotIn(JDEC *jd, uint8_t *buf, size_t n) {
  Src *s = (Src *)jd->device;
  if (n > s->n - s->pos) n = s->n - s->pos;
  if (buf) memcpy(buf, s->p + s->pos, n);
  s->pos += n;
  return n;
}
static int shotOut(JDEC *, void *bitmap, JRECT *r) {
  const uint8_t *s = (const uint8_t *)bitmap;                     // B, G, R
  for (int y = r->top; y <= r->bottom && y < FH; y++)
    for (int x = r->left; x <= r->right; x++, s += 3) if (x < FW) film[y * FW + x] = (s[2] & 0xF8) << 8 | (s[1] & 0xFC) << 3 | s[0] >> 3;
  return 1;
}
void lend(uint16_t *pic_, uint8_t *in, uint32_t inBytes, uint8_t *work, uint32_t workBytes) {
  film = pic_; jpgs = in; jwork = work;
  shotRoom = min(inBytes / SHOTS, (uint32_t)60000); workRoom = workBytes;
  unpacking = -1;
  sharp = filmNew = false;
  for (Shot &q : shot) q.no = -1;
}
bool unpack(uint32_t budget) {
  static JDEC jd;
  static Src src;
  static uint16_t mx, my, rst, rsc;
  if (!film || !on_) return false;
  uint32_t ms = millis(), us = micros();
  if (unpacking < 0) {
    int best = -1;
    for (int i = 0; i < SHOTS; i++) {                             // the newest whose time has come; what is older is too late
      Shot &q = shot[i];
      if (q.no < 0 || (int32_t)(ms + 15 - q.at) < 0) continue;
      if (q.got != (1u << q.parts) - 1) { if ((int32_t)(ms - q.at) > 200) q.no = -1; continue; }
      if (best < 0) best = i;
      else if ((int32_t)(q.at - shot[best].at) > 0) { shot[best].no = -1; best = i; }
      else q.no = -1;
    }
    if (best < 0) return false;
    src = {jpgs + best * shotRoom, shot[best].bytes, 0};
    if (jd_prepare(&jd, shotIn, jwork, workRoom, &src) != JDR_OK || jd.width != FW || jd.height != FH) { shot[best].no = -1; return false; }
    jd.scale = 0;
    jd.dcv[0] = jd.dcv[1] = jd.dcv[2] = 0;
    mx = my = rst = rsc = 0;
    unpacking = best;
  }
  do {
    bool ok = true;
    if (jd.nrst && rst++ == jd.nrst) { ok = jd_restart(&jd, rsc++) == JDR_OK; rst = 1; }
    ok = ok && jd_mcu_load(&jd) == JDR_OK && jd_mcu_output(&jd, shotOut, mx, my) == JDR_OK;
    if ((mx += jd.msx * 8) >= FW) { mx = 0; my += jd.msy * 8; }
    if (!ok || my >= FH) {                                        // done, or damaged: the next one is there in 0.1 s
      filmGain = shot[unpacking].gain;
      shot[unpacking].no = -1;
      unpacking = -1;
      if (ok) sharp = filmNew = true;
      return false;
    }
  } while (micros() - us < budget);
  return true;
}
static void rowFilm(int y, int x0, int x1, float *R, float *G, float *B_) {        // 192 x 144 -> 320 x 240, soft
  static float r[FW + 1], g[FW + 1], b[FW + 1];
  const float K = float(FW) / TFT_W;
  float v = clampf((y + .5f) * K - .5f, 0, FH - 1.001f), u = max((x0 + .5f) * K - .5f, 0.0f);
  int v0 = v, a = u, z = min((int)((x1 + .5f) * K + .5f), FW - 1);
  const uint16_t *p = film + v0 * FW, *q = p + FW;
  float f = v - v0, k5 = 255 / 31.0f * filmGain, k6 = 255 / 63.0f * filmGain;
  for (int i = a; i <= z; i++) {
    int c = p[i], d = q[i], r0 = c >> 11, g0 = c >> 5 & 63, b0 = c & 31;
    r[i] = min((r0 + ((d >> 11) - r0) * f) * k5, 255.0f);
    g[i] = min((g0 + ((d >> 5 & 63) - g0) * f) * k6, 255.0f);
    b[i] = min((b0 + ((d & 31) - b0) * f) * k5, 255.0f);
  }
  r[z + 1] = r[z]; g[z + 1] = g[z]; b[z + 1] = b[z];
  for (int x = x0; x <= x1; x++) {
    u = max((x + .5f) * K - .5f, 0.0f);
    int i = u;
    float t = u - i;
    R[x] = r[i] + (r[i + 1] - r[i]) * t; G[x] = g[i] + (g[i + 1] - g[i]) * t; B_[x] = b[i] + (b[i + 1] - b[i]) * t;
  }
}

static void beginVideo() {
  static const float DIST[6] = {0, 1, 1.414f, 2, 2.236f, 2.83f};
  for (int v = 0; v < 16; v++) {
    float k = v / 15.0f, r = var_ % 3 == 1 ? 9 : .35f + 2.45f * sqrtf(k);
    ramp[v] = k < .45f ? mix(times(B, .30f), B, k / .45f) : k < .8f ? mix(B, A, (k - .45f) / .35f) : mix(A, WHITE, (k - .8f) * 3);
    for (int d = 0; d < 6; d++) dots[v][d] = v ? clamp01(r + .5f - DIST[d]) : 0;
    if (var_ % 3 == 1) dots[v][3] = dots[v][4] = dots[v][5] = v ? .35f : 0;                  // squares with thin gaps
  }
  touch(0, 0, TFT_W - 1, TFT_H - 1);
}
static void pickVideo(uint32_t ms) {                              // the newest picture whose time has come
  if (filmNew) { filmNew = false; touch(0, 0, TFT_W - 1, TFT_H - 1); }
  if (sharp) return;
  int best = picNow;
  for (int i = 0; i < 4; i++) {
    const Pic &p = pic[i];
    if (p.no < 0 || p.got != 3 || (int32_t)(ms - p.at) < 0) continue;
    if (best < 0 || (int32_t)(p.at - pic[best].at) > 0) best = i;
  }
  if (best != picNow) { picNow = best; touch(0, 0, TFT_W - 1, TFT_H - 1); }
}
static void rowVideo(int y, int x0, int x1, float *R, float *G, float *B_) {
  if (sharp && film) { rowFilm(y, x0, x1, R, G, B_); return; }
  if (picNow < 0) { for (int x = x0; x <= x1; x++) { R[x] = INK.r; G[x] = INK.g; B_[x] = INK.b; } return; }
  const uint8_t *p = pic[picNow].px + y / 5 * (VW / 2), *ring = RING + y % 5 * 5;
  int cx = x0 / 5, in = x0 % 5;
  const float *d = nullptr;
  const Col *c = nullptr;
  for (int x = x0; x <= x1; x++) {
    if (!d) { int v = cx & 1 ? p[cx >> 1] & 15 : p[cx >> 1] >> 4; d = dots[v]; c = &ramp[v]; }
    float a = d[ring[in]];
    R[x] = INK.r + (c->r - INK.r) * a; G[x] = INK.g + (c->g - INK.g) * a; B_[x] = INK.b + (c->b - INK.b) * a;
    if (++in == 5) { in = 0; cx++; d = nullptr; }
  }
}

// ---- 2: the sun goes down behind mountains that are the sound, and the floor runs towards you, one line a beat
static const int HOR = 140;
static float sunR, ridge[TFT_W], roll;
static void beginSunset() {
  sunR = 56 + 6 * pulse;
  for (int x = 0; x < TFT_W; x++) {
    float m = fabsf(x - 159.5f) / 160, p = (1 - m) * 7;           // the bass outside, the high notes in the middle
    int k = min((int)p, 6);
    float v = lerp(band[k], band[k + 1], p - k), tri = 1 - fabsf(frac(x / 46.0f + .3f) * 2 - 1), fine = 1 - fabsf(frac(x / 17.0f) * 2 - 1);
    ridge[x] = HOR - (5 + (8 + 62 * v) * (.30f + .70f * m) * (.35f + .65f * tri) + 5 * fine * v);
  }
  roll = no_ + ease(fr * 1.3f);
  touch(160 - 108, 96 - 108, 160 + 108, HOR);
  touch(0, HOR - 78, TFT_W - 1, TFT_H - 1);
}
static void rowSunset(int y, int x0, int x1, float *R, float *G, float *B_) {
  if (y < HOR) {
    float t = y / (float)HOR;
    Col c = mix(INK, times(B, .42f), t * t);
    for (int x = x0; x <= x1; x++) { R[x] = c.r; G[x] = c.g; B_[x] = c.b; }
    for (int i = 0; i < 34; i++) {                                // stars
      uint32_t d = dice(i, 77);
      if ((int)(d % 80) == y) { int x = d >> 8 & 511; if (x >= x0 && x <= x1 && x < TFT_W) { float a = 90 + (d >> 20 & 127); R[x] += a; G[x] += a; B_[x] += a; } }
    }
    float dy = y + .5f - 96, gr = sunR + 46, half = sunR * sunR - dy * dy, hw = half > 0 ? sqrtf(half) : -1, k = 1 / (gr * gr);
    bool cut = dy > -8 && fmodf(dy + 8, 11) < 1.5f + (dy + 8) * .085f;
    Col s = mix(mix(A, WHITE, .5f), mix(B, A, .25f), clamp01((dy + sunR) / (2 * sunR)));
    if (dy * dy < gr * gr)
      for (int x = max(x0, 160 - (int)gr); x <= min(x1, 160 + (int)gr); x++) {
        float dx = x + .5f - 160, q = 1 - (dx * dx + dy * dy) * k;
        if (q > 0) { q *= q * .55f; R[x] += A.r * q; G[x] += A.g * q; B_[x] += A.b * q; }
        float in = hw < 0 ? 0 : clamp01(hw - fabsf(dx) + .5f);
        if (in > 0 && !cut) { R[x] += (s.r - R[x]) * in; G[x] += (s.g - G[x]) * in; B_[x] += (s.b - B_[x]) * in; }
      }
    if (y >= HOR - 80) {
      const Col in = mix(INK, B, .13f);
      for (int x = x0; x <= x1; x++) {
        float d = y - ridge[x];
        if (d <= -1) continue;
        float a = clamp01(d + 1), e = clamp01(1 - d * .30f);
        Col q = mix(in, AL, e * e);
        R[x] += (q.r - R[x]) * a; G[x] += (q.g - G[x]) * a; B_[x] += (q.b - B_[x]) * a;
      }
    }
    return;
  }
  float d = y - HOR + 7.0f, z = 88 / d, far = clamp01((y - HOR - 2) / 36.0f), du = 2.9f / d, u = (x0 - 159.5f) * du + .5f;
  float f = frac(z + roll), w = z / d, h = clamp01(1.4f - min(f, 1 - f) / (w * .75f)) * (.25f + .75f * far);      // the lines across
  float th = du * 1.1f, gain = .35f + .65f * far;
  Col base = mix(times(B, .20f), INK, far * .7f), l = mix(BL, A, far);
  for (int x = x0; x <= x1; x++, u += du) {
    float g = frac(u);
    g = clamp01(1.5f - min(g, 1 - g) / th) * gain;
    if (h > g) g = h;
    g *= .55f + .45f * pulse;
    R[x] = base.r + l.r * g; G[x] = base.g + l.g * g; B_[x] = base.b + l.b * g;
  }
  if (y == HOR) for (int x = x0; x <= x1; x++) { R[x] = AL.r; G[x] = AL.g; B_[x] = AL.b; }
}

// ---- 3: a tunnel, on every beat you fly through one ring
static float tc, ts, fly;
static inline float log2_(float v) {                              // quick, exact enough for a picture
  union { float f; uint32_t i; } q = {v};
  float e = (float)(int)((q.i >> 23) - 127);
  q.i = (q.i & 0x7FFFFF) | 0x3F800000;
  return e + (-.33333f * q.f + 2) * q.f - 1.66667f;
}
static void beginTunnel() {
  float a = (no_ + ease(fr * 1.6f)) * (var_ & 4 ? -.13f : .13f);
  tc = cosf(a); ts = sinf(a);
  fly = no_ + ease(fr * 1.25f);
  touch(0, 0, TFT_W - 1, TFT_H - 1);
}
static void rowTunnel(int y, int x0, int x1, float *R, float *G, float *B_) {
  float dy = y + .5f - 120, dx = x0 + .5f - 160, u = dx * tc - dy * ts, v = dx * ts + dy * tc;
  const float power = .55f + .45f * pulse, core = 26 + 30 * loud;
  for (int x = x0; x <= x1; x++, u += tc, v += ts) {
    float a = fabsf(u), b = fabsf(v), n;
    if (var_ % 3 == 0) n = a > b ? a : b;
    else if (var_ % 3 == 1) { n = a * .866f + b * .5f; if (b > n) n = b; }
    else { n = (a + b) * .7071f; if (a > n) n = a; if (b > n) n = b; }
    float z = 2.1f * log2_(n + 5) - fly, k = floorf(z), w = z - k;
    const Col &c = (int)k & 1 ? A : B;
    float q = w * w;                                              // sharp outside, soft towards the inside
    q = q * q * (w > .93f ? (1 - w) * 14 : 1);
    float g = q * power * (n < 100 ? n * .01f : 1);
    R[x] = INK.r + c.r * g; G[x] = INK.g + c.g * g; B_[x] = INK.b + c.b * g;
    if (n < core) { float m = 1 - n / core; m *= m * power; R[x] += AL.r * m; G[x] += AL.g * m; B_[x] += AL.b * m; }
  }
}

// ---- 4: a city at night: the houses grow with the sound, their windows change on the beat
static const int SEA = 198, HOUSES = 15;
static const uint8_t HW_[HOUSES] = {24, 18, 26, 20, 16, 28, 18, 24, 20, 26, 16, 22, 18, 24, 20}, HB[HOUSES] = {52, 78, 40, 96, 64, 46, 110, 70, 50, 88, 60, 102, 44, 72, 56};
static uint8_t houseAt[TFT_W];
static int16_t houseX[HOUSES];
static float roof[HOUSES], beam[2], moonR;
static void beginCity() {
  if (!houseX[1]) for (int i = 0, x = 0; i < HOUSES; i++) { houseX[i] = x; for (int k = 0; k < HW_[i] && x < TFT_W; k++) houseAt[x++] = i; }
  for (int i = 0; i < HOUSES; i++) {
    int k = (i * 5 + var_) % 8;
    roof[i] = SEA - HB[i] * .72f - 58 * band[k];
  }
  beam[0] = .55f * sinf(ph * .7854f); beam[1] = -.55f * sinf(ph * .7854f + .8f);
  moonR = 24 + 4 * pulse;
  touch(0, 0, TFT_W - 1, TFT_H - 1);
}
static void rowSkyline(int y, int x0, int x1, float *R, float *G, float *B_) {
  float t = y / (float)SEA;
  Col c = mix(INK, times(B, .40f), t * t);
  for (int x = x0; x <= x1; x++) { R[x] = c.r; G[x] = c.g; B_[x] = c.b; }
  float my = y + .5f - 52, gr = moonR + 26;
  if (fabsf(my) < gr)
    for (int x = max(x0, 244 - (int)gr); x <= min(x1, 244 + (int)gr); x++) {
      float dx = x + .5f - 244, d2 = dx * dx + my * my, q = 1 - d2 / (gr * gr);
      if (q <= 0) continue;
      R[x] += AL.r * q * q * .4f; G[x] += AL.g * q * q * .4f; B_[x] += AL.b * q * q * .4f;
      float in = clamp01((moonR * moonR - d2) / (2 * moonR) + .5f);
      if (in > 0) { float s = 1 - .16f * (dice((int)(dx + 60) / 9, (int)(my + 60) / 7) % 3 == 0); R[x] += (AL.r * s - R[x]) * in; G[x] += (AL.g * s - G[x]) * in; B_[x] += (AL.b * s - B_[x]) * in; }
    }
  for (int i = 0; i < 2; i++) {                                   // two searchlights, from one side to the other in four beats
    float up = SEA - y, m = (i ? 236 : 84) + beam[i] * up, hw = 3 + up * .11f, k = 1 / hw, g = (.30f + .25f * pulse) * clamp01(1.1f - up / 210);
    for (int x = max(x0, (int)(m - hw)); x <= min(x1, (int)(m + hw) + 1); x++) {
      float q = 1 - fabsf(x + .5f - m) * k;
      if (q > 0) { q *= g; R[x] += A.r * q; G[x] += A.g * q; B_[x] += A.b * q; }
    }
  }
  if (y < SEA - 145) return;
  const Col body = mix(INK, B, .10f);
  for (int x = x0; x <= x1; x++) {
    int i = houseAt[x];
    float d = y - roof[i];
    if (d <= -1) continue;
    float a = clamp01(d + 1);
    int in = x - houseX[i], w = HW_[i], cx = (in - 3) / 6, cy = (SEA - y) / 9;
    Col q = d < 2 ? AL : in == 0 ? times(B, .35f) : body;
    if (d > 6 && in >= 3 && cx * 6 + 6 <= w - 3 && (in - 3) % 6 < 4 && (SEA - y) % 9 >= 3) {
      uint32_t h = dice(i * 64 + cx * 8 + 3, cy);
      if (dice(h, (no_ + h % 4) / 4) % 100 < 34 + 40 * en) q = times(h % 5 ? AL : BL, .40f + .55f * (h >> 9 & 3 ? .5f : pulse));
    }
    R[x] += (q.r - R[x]) * a; G[x] += (q.g - G[x]) * a; B_[x] += (q.b - B_[x]) * a;
  }
}
static void rowCity(int y, int x0, int x1, float *R, float *G, float *B_) {
  if (y < SEA) { rowSkyline(y, x0, x1, R, G, B_); return; }
  int m = SEA - 1 - (int)((y - SEA) * 2.6f);                      // the sea is a mirror
  rowSkyline(m, x0, x1, R, G, B_);
  float k = .34f * (y & 2 ? 1 : .62f);
  for (int x = x0; x <= x1; x++) { R[x] = R[x] * k + B.r * .05f; G[x] = G[x] * k + B.g * .05f; B_[x] = B_[x] * k + B.b * .05f; }
}

// ---- 5: a flight between the stars, past a planet
static const int STARN = 64;
struct Star { float a, r, z; float x0, y0, x1, y1, t, k; };
static Star star[STARN];
static float ringK;
static const float PX = 246, PY = 74, PR = 40;
static void beginStars() {
  float v = (.10f + .55f * en * en + .35f * pulse * loud) * dt_;
  for (int i = 0; i < STARN; i++) {
    Star &s = star[i];
    if (s.z <= .05f || !s.r) { uint32_t d = dice(i, (uint32_t)(t_ * 50) + 1); s.a = (d & 1023) * .0061359f; s.r = 14 + (d >> 10 & 127); s.z = s.r && t_ > 1 ? 1 : .1f + (d >> 18 & 255) / 280.0f; }
    float c = cosf(s.a) * s.r, q = sinf(s.a) * s.r, z1 = s.z + v * 2 + .012f;
    s.z -= v;
    if (s.z < .05f) s.z = .05f;
    s.x1 = 132 + c / s.z; s.y1 = 128 + q / s.z; s.x0 = 132 + c / z1; s.y0 = 128 + q / z1;
    s.t = .75f + (1 - s.z) * 2.0f; s.k = clamp01(1.45f - s.z);
    if (s.x1 < -20 || s.x1 > 340 || s.y1 < -20 || s.y1 > 260) { s.z = 0; s.k = 0; continue; }
    touch(min(s.x0, s.x1) - 3, min(s.y0, s.y1) - 3, max(s.x0, s.x1) + 3, max(s.y0, s.y1) + 3);
  }
  ringK = .45f + .55f * pulse;
  touch(PX - 76, PY - 44, PX + 76, PY + 44);
}
static void rowStars(int y, int x0, int x1, float *R, float *G, float *B_) {
  for (int x = x0; x <= x1; x++) {                                // a soft cloud, it doesn't move
    float dx = x - 70, dy = y - 200, q = 1 - (dx * dx * .5f + dy * dy) * (1 / 26000.0f);
    q = q > 0 ? q * q * .30f : 0;
    R[x] = INK.r * .6f + B.r * q; G[x] = INK.g * .6f + B.g * q; B_[x] = INK.b * .6f + B.b * q;
  }
  for (const Star &s : star) {
    if (s.k <= 0 || y < min(s.y0, s.y1) - 3 || y > max(s.y0, s.y1) + 3 || max(s.x0, s.x1) + 3 < x0 || min(s.x0, s.x1) - 3 > x1) continue;
    float bx = s.x1 - s.x0, by = s.y1 - s.y0, l = 1 / (bx * bx + by * by + .001f);
    const Col c = (&s - star) % 3 ? WHITE : AL;
    for (int x = max(x0, (int)(min(s.x0, s.x1) - 3)); x <= min(x1, (int)(max(s.x0, s.x1) + 3)); x++) {
      float px = x + .5f - s.x0, py = y + .5f - s.y0, h = clamp01((px * bx + py * by) * l), ex = px - bx * h, ey = py - by * h, d = sqrtf(ex * ex + ey * ey);
      float a = clamp01(s.t + .5f - d) * s.k * (.25f + .75f * h);
      if (a > 0) { R[x] += c.r * a; G[x] += c.g * a; B_[x] += c.b * a; }
    }
  }
  float dy = y + .5f - PY;
  if (fabsf(dy) > PR + 2) return;
  for (int x = max(x0, (int)PX - 76); x <= min(x1, (int)PX + 76); x++) {
    float dx = x + .5f - PX, d2 = dx * dx + dy * dy, in = clamp01((PR * PR - d2) / (2 * PR) + .5f);
    if (in > 0) {
      float nz = sqrtf(max(PR * PR - d2, 0.0f)), l = clamp01((-dx * .62f - dy * .55f + nz * .50f) / PR), belt = .86f + .14f * sinf((dy + dx * .22f) * .42f);
      Col c = mix(times(B, .10f), mix(A, WHITE, .25f * l), l * belt);
      R[x] += (c.r - R[x]) * in; G[x] += (c.g - G[x]) * in; B_[x] += (c.b - B_[x]) * in;
    }
    float u = dx * .97f + dy * .24f, v = (-dx * .24f + dy * .97f) * 4.2f, e = sqrtf(u * u + v * v);
    if (e > 52 && e < 74 && !(in > .5f && v < 0)) {               // its ring: in front of it below, behind it above
      float g = clamp01(min(e - 52, 74 - e) * .5f) * (fabsf(e - 65) < 1.6f ? .25f : 1) * ringK;
      R[x] += (AL.r - R[x]) * g * .8f; G[x] += (AL.g - G[x]) * g * .8f; B_[x] += (AL.b - B_[x]) * g * .8f;
    }
  }
}

// ------------------------------------------------------------------ all of it ---
static void look(uint32_t ms) {
  dt_ = min((ms - lastMs) / 1000.0f, .1f);
  lastMs = ms;
  t_ += dt_;
  ph = Beat::phase(.02f); no_ = (int)floorf(ph); fr = ph - no_;
  pulse = Beat::pulse(); en = Beat::energy(); loud = Beat::loud();
  for (int i = 0; i < 8; i++) band[i] = Beat::band(i);
  A = cur.a; B = cur.b; AL = mix(A, WHITE, .45f); BL = mix(B, WHITE, .35f);
  scene_ = cur.scene; var_ = cur.var;
}

void frame(uint32_t ms, uint32_t *dirty, bool fresh) {
  look(ms);
  if (fresh || shownNo != cur.no) { shownNo = cur.no; cutMs = ms; memset(seen, 0, sizeof seen); }
  memset(touched, 0, sizeof touched);
  switch (scene_) {
    case VIDEO: { static uint32_t key = 0; uint32_t k = cur.no * 7 + var_ + (uint32_t)A.r * 3 + (uint32_t)B.g; if (k != key || fresh) { key = k; beginVideo(); } pickVideo(ms); } break;
    case SUNSET: beginSunset(); break;
    case TUNNEL: beginTunnel(); break;
    case CITY: beginCity(); break;
    default: beginStars();
  }
  cards(ms, false);
  // the new scene comes over the old one: from the middle, from one side, in a chequered pattern or like rain, in 0.3 s
  uint32_t age = ms - cutMs, all = (1u << TX) - 1;
  for (int y = 0; y < TY; y++) {
    uint32_t show = all;
    if (age < 330) {
      show = 0;
      for (int x = 0; x < TX; x++) {
        float dx = x - 9.5f, dy = (y - 14.5f) * .5f, d;
        switch ((cur.no + var_) & 3) {
          case 0: d = sqrtf(dx * dx + dy * dy) * (1 / 12.2f); break;
          case 1: d = (x + (y & 3) * .7f) * (1 / 22.0f); break;
          case 2: d = ((x + y / 2) & 1) * .5f + y * (.5f / TY); break;
          default: d = (dice(x, y + cur.no * 31) & 255) * (1 / 256.0f);
        }
        if (age * (1 / 300.0f) > d) show |= 1u << x;
      }
    }
    dirty[y] = ((touched[y] | before[y]) & show) | (show & ~seen[y]);
    seen[y] |= show;
  }
  memcpy(before, touched, sizeof before);
}

void overFace(uint32_t ms, uint32_t *dirty, bool dancing) {
  static bool was = false;
  dancing = dancing && on();
  if (!dancing && !was) { shownN = 0; singing = -1; return; }
  look(ms);
  memset(touched, 0, sizeof touched);
  if (dancing) cards(ms, true); else { shownN = 0; singing = -1; }
  for (int y = 0; y < TY; y++) dirty[y] |= touched[y] | (was ? before[y] : 0);
  memcpy(before, touched, sizeof before);
  was = shownN > 0;
}

void row(int y, int x0, int x1, float *R, float *G, float *B_) {
  switch (scene_) {
    case VIDEO: rowVideo(y, x0, x1, R, G, B_); break;
    case SUNSET: rowSunset(y, x0, x1, R, G, B_); break;
    case TUNNEL: rowTunnel(y, x0, x1, R, G, B_); break;
    case CITY: rowCity(y, x0, x1, R, G, B_); break;
    default: rowStars(y, x0, x1, R, G, B_);
  }
  textRow(y, x0, x1, R, G, B_);
}
}  // namespace Stage
