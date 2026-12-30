#include "lights.h"
#include "beat.h"
#include "config.h"

namespace Lights {

struct Col { float r, g, b; };
static float px[LED_COUNT_MAX][3];             // light, 0..1 and more; cut off at the end
static int N = 1;
static Effect cur = BALL;
static int slotWas = -1, force_ = -1;
static uint32_t songWas = 0, shown_ = 0;
static float hue[4];
static float calm_ = 0, boom_ = 0;             // 0..1: how far the normal effect steps back; how much of the strip's light is the bass hit

static inline float clamp01(float v) { return v < 0 ? 0 : v > 1 ? 1 : v; }
static inline float frac(float v) { return v - floorf(v); }
static inline float smooth(float v) { v = clamp01(v); return v * v * (3 - 2 * v); }
static inline float hit(float v) { v = 1 - clamp01(v); return 1 - v * v * v; }                // fast at first, then it brakes
static inline uint32_t dice(uint32_t a, uint32_t b) {                                          // always the same number for the same a and b
  uint32_t h = a * 0x9E3779B1u ^ (b + 0x7F4A7C15u) * 0x85EBCA6Bu;
  h ^= h >> 15; h *= 0xC2B2AE35u; h ^= h >> 13;
  return h;
}

static Col hsv(float h) {                                                                      // full colours only: LEDs show pale ones badly
  h = frac(h) * 6;
  float x = 1 - fabsf(fmodf(h, 2) - 1);
  Col c = h < 1 ? Col{1, x, 0} : h < 2 ? Col{x, 1, 0} : h < 3 ? Col{0, 1, x} : h < 4 ? Col{0, x, 1} : h < 5 ? Col{x, 0, 1} : Col{1, 0, x};
  c.g *= .8f;                                                                                  // green looks brighter than the others
  return c;
}

static float hueOf(uint32_t v) {
  float r = v >> 16 & 255, g = v >> 8 & 255, b = v & 255, hi = max(r, max(g, b)), lo = min(r, min(g, b)), d = hi - lo;
  if (d < 1) return .55f;
  float h = hi == r ? (g - b) / d : hi == g ? 2 + (b - r) / d : 4 + (r - g) / d;
  return frac(h / 6);
}

// The two colours of the song, a little further apart if they are too similar, and two more in the big gap between them
static void colours() {
  float a = hueOf(Beat::colour(0)), b = hueOf(Beat::colour(1)), d = frac(b - a);
  if (d > .5f) d -= 1;
  if (fabsf(d) < .22f) d = d < 0 ? -.22f : .22f;
  float gap = d > 0 ? d - 1 : d + 1;                                                           // the way around on the other side
  hue[0] = a; hue[1] = a + d; hue[2] = a + gap * .5f; hue[3] = a + gap * .25f;
}

static Col colour(int k) {                                                                     // of beat k: never the same twice in a row
  if (Beat::dance() == Beat::PARTY) return hsv(hue[0] + k * .382f);
  static const uint8_t ORDER[8] = {0, 1, 0, 2, 1, 0, 1, 3};
  return hsv(hue[ORDER[k & 7]]);
}

static inline void add(int i, const Col &c, float k) {
  if (k <= .001f) return;
  px[i][0] += c.r * k; px[i][1] += c.g * k; px[i][2] += c.b * k;
}

static const Col WHITE_ = {1, .8f, .75f};

static void paint(Effect e) {
  const float ph = Beat::phase(), fr = frac(ph), p = powf(Beat::pulse(), .6f) * (1 - calm_), loud = Beat::loud(), en = Beat::energy();
  const int no = (int)floorf(ph), odd = no & 1, bar = no >> 2, inBar = no & 3, sd = Beat::seed();
  const Col c = colour(no), before = colour(no - 1), next = colour(no + 1);
  const float px1 = 1.0f / N;
  for (int i = 0; i < N; i++) {
    const float x = (i + .5f) * px1, m = fabsf(2 * x - 1);                                     // place 0..1; 0 = middle, 1 = both ends
    switch (e) {
      case BALL: {                             // there and back: it hits the end exactly on the beat, and the end lights up
        float at = odd ? 1 - fr : fr, behind = odd ? x - at : at - x, wall = odd ? 1 - x : x, tail = .10f + .20f * loud;
        add(i, before, .02f);
        if (behind >= 0) add(i, c, .16f + 1.1f * expf(-behind / tail));
        if (fabsf(behind) < .02f) add(i, WHITE_, .8f);
        add(i, c, p * 1.3f * expf(-wall * 6));
      } break;
      case TWINS: {                            // two of them: together in the middle, apart to the ends
        float at = odd ? 1 - fr : fr, behind = odd ? m - at : at - m, tail = .16f + .25f * loud;
        const Col &k = (x < .5f) ^ odd ? c : next;
        add(i, k, .025f);
        if (behind >= 0) add(i, k, .10f + 1.1f * expf(-behind / tail));
        if (fabsf(behind) < .03f) add(i, WHITE_, .6f);
        add(i, odd ? WHITE_ : c, p * expf(-(odd ? 1 - m : m) * 6));
      } break;
      case RINGS: {                            // a wave runs out of the middle, the next one comes back in
        for (int j = 0; j < 2; j++) {
          float age = fr + j, r = hit(age * .75f) * 1.15f, d = ((no - j) & 1 ? 1.08f - m : m) - r, w = .08f + .10f * loud;
          add(i, j ? before : c, (d > -w * 3 && d < w ? (d > 0 ? 1 - d / w : 1 + d / (w * 3)) : 0) * (1.3f - age * .85f > 0 ? 1.3f - age * .85f : 0));
        }
        add(i, c, .06f + 1.2f * p * expf(-(odd ? 1 - m : m) * 4));
      } break;
      case PAINT: {                            // the new colour rolls over the old one, once from the left, once from the right
        float w = hit(fr * 1.7f) * 1.04f, y = odd ? 1 - x : x;
        add(i, y < w ? c : before, (y < w ? .28f + .80f * p : .18f) * (.6f + .4f * loud));
        if (fabsf(y - w) < .025f) add(i, WHITE_, .9f * (1 - fr));
      } break;
      case CHESS: {                            // fields that jump: 4 big ones in the first bar, 8 in the second
        int b = (int)(x * (bar & 1 ? 8 : 4));
        bool lit = (b + no) & 1;
        add(i, lit ? c : next, lit ? .22f + .9f * p + .2f * loud : .03f);
      } break;
      case DISCO: {                            // a dance floor: every field gets a new colour on every beat, in slow wild songs twice
        int step = en > .55f && Beat::bpm() < 88 ? (int)floorf(ph * 2) : no * 2, b = i * 12 / N;
        uint32_t d = dice(b + sd, step);
        float q = step & 1 ? .6f * expf(-(frac(ph * 2)) * 3) : p;
        if (d % 6) add(i, colour(no + 1 + d % 6 + (d >> 8) % 3), .18f + .95f * q * (.6f + .4f * (d >> 12 & 255) / 255.0f));
      } break;
      case TOWER: {                            // every beat puts a block on it; on the "one" it falls apart
        float y = bar & 1 ? 1 - x : x, top = (inBar + hit(fr * 2)) / 4;
        int b = min((int)(y * 4), 3);
        if (y < top) add(i, colour(no + 3 - b), b == inBar ? .30f + p : .22f + .55f * p + .2f * loud);
        if (inBar == 3 && y < top && ((int)(i * 40 * px1 + fr * 16) & 3) == 0) add(i, WHITE_, .5f * fr);          // it shivers before the "one"
        if (!inBar && fr < .5f && y > .25f && dice(i, no) % 100 < (.5f - fr) * 160) add(i, colour(no + 2 - b), .9f * (1 - 2 * fr));
      } break;
      case BARS: {                             // eight bands of the real sound, each grows from its own middle
        int b = min((int)(x * 8), 7);
        float in = fabsf(frac(x * 8) - .5f) * 2, v = Beat::band(b);
        add(i, b & 1 ? c : next, in < .12f + v * 1.05f ? .20f + .5f * v + .6f * p : .02f);
      } break;
      case TRAIN: {                            // wagons: every beat pushes them on by one wagon, after a bar they come back
        float s = (inBar + hit(fr * 1.3f)) * .5f, o = bar & 1 ? 2 - s : s, q = frac(x * 4 - o);
        float edge = q < .5f ? smooth(min(q, .5f - q) * 14) : 0;
        add(i, c, edge * (.28f + .85f * p + .25f * loud) + .02f);
        add(i, before, q < .5f ? 0 : .05f);
      } break;
      case RAINBOW: {                          // all colours; every beat pushes them on and opens them from the middle
        float w = (odd ? 1 : -1) * (x - .5f) * (.7f + .5f * p) + (no + hit(fr * 1.4f)) * .19f + hue[0];
        add(i, hsv(w), .15f + .85f * p + .3f * loud * (1 - m));
        float d = m - hit(fr * 1.2f) * 1.1f;
        if (fabsf(d) < .04f) add(i, WHITE_, .8f * (1 - fr));
      } break;
      case FIREWORK: {                         // rockets: three burst on every beat, always somewhere else
        for (int j = 0; j < 3; j++) {
          uint32_t d = dice(no * 3 + j, sd);
          float at = (j + .15f + .7f * (d & 1023) / 1023.0f) / 3, r = .05f + .155f * hit(fr * 1.6f) * (.7f + .3f * loud), q = fabsf(x - at);
          if (q > r) continue;
          bool spark = dice(i, no) % 100 < 100 - fr * 90;                // one after the other goes out
          if (spark) add(i, q > r * .85f && fr < .4f ? WHITE_ : colour(no + j), (.45f + .65f * q / r) * (1 - fr) * 1.4f);
        }
        if (dice(i, (uint32_t)(ph * 4)) % 1000 < 40 * Beat::band(7)) add(i, WHITE_, .5f);     // the hi-hats
        add(i, before, .018f);
      } break;
      case PUMP: {                             // how loud it is, once from the middle, once from both ends
        float y = odd ? 1 - m : m, v = clamp01(.10f + .75f * loud * (.65f + .35f * p) + .15f * p);
        add(i, y < v * .6f ? c : next, y < v ? .28f + .85f * p : .02f);
        if (fabsf(y - v) < .03f) add(i, WHITE_, .5f);
      } break;
      case WAVE: {                             // for the calm parts: a hill of light slides half a strip on every beat, there and back
        float s = smooth(fr), o = odd ? 1 - s : s, d = x - (.22f + .56f * o);
        float k = expf(-d * d * 22);
        add(i, c, k * (.45f + .5f * p + .3f * loud));
        add(i, next, (1 - k) * .07f);
      } break;
      default: {                               // RAVE, the four beats after a break: stripes in all colours race, every beat turns them round
        float q = x * 8 - (odd ? 1 - fr : fr) * 2.2f;
        int b = (int)floorf(q);
        float in = frac(q);
        add(i, (b & 3) == 3 ? WHITE_ : hsv(hue[b & 3] + no * .25f), in < .62f ? ((b & 3) == 3 ? .30f + .55f * p : .40f + .85f * p) : .05f);
      }
    }
  }
}

// ---- the big bass hits
static const float HOLD = .16f, FADE = .20f, JOIN = .50f, APART = .34f;                        // seconds
static Col boomCol(int k) {                                                                    // of the k-th hit: far away from the colours of the beat around it
  static const uint8_t H[4] = {2, 3, 2, 3};
  return Beat::dance() == Beat::PARTY ? hsv(hue[0] + .5f + k * .29f) : hsv(hue[H[k & 3]] + (k & 2 ? .5f : 0));
}
static uint32_t groupAt = 0;                   // the first hit of the group
static int groupNo = 0;                        // counts the hits: each has another colour than the one before

static void boom() {
  uint32_t now = millis();
  float t0 = Beat::hit(0), next = Beat::hitIn();
  static uint32_t last = 0;
  if (t0 < 90 && now - (uint32_t)lroundf(t0 * 1000) - last + 20 > 40) {                        // a new hit
    uint32_t at = now - (uint32_t)lroundf(t0 * 1000);
    if (at - last > JOIN * 1000) groupAt = at;
    last = at;
    groupNo++;
  }
  boom_ = 0;
  // Never more than 3 flashes a second: a beat right before the hit keeps its colour but doesn't flash
  float beat = Beat::sinceBeat();
  calm_ = next < 90 && beat + next < APART ? 1 : 0;
  float dark = next < .12f ? 1 - next / .12f : 0;                                              // the breath before it
  if (t0 < JOIN + 1) {
    bool more = next + t0 < JOIN;                                                              // the light stays on until the next one of the group
    boom_ = more ? 1 : t0 < HOLD ? 1 : expf(-(t0 - HOLD) / FADE);
    if (boom_ < .02f) boom_ = 0;
    if (boom_ > .05f) dark = 0;
  }
  if (boom_ > 0) calm_ = max(calm_, clamp01(boom_ * 1.6f));
  if (dark > 0 || boom_ > 0) {
    float pw = .75f + .25f * Beat::hitPower(0), keep = (1 - .85f * dark) * (1 - boom_), r = hit(t0 / .20f) * 1.15f;
    bool first = Beat::hit(1) - t0 > JOIN;                                                     // nothing of this group lies under the wave
    Col c = boomCol(groupNo), old = boomCol(groupNo - 1);
    float punch = expf((float)(int32_t)(groupAt - now) / 90) * .8f;                     // the first hit of a group is white-hot for a moment
    for (int i = 0; i < N; i++) {
      float m = fabsf(2 * (i + .5f) / N - 1), d = m - r;
      for (int j = 0; j < 3; j++) px[i][j] *= keep;
      if (boom_ <= 0) continue;
      if (d < 0) { add(i, c, boom_ * pw * .72f); add(i, WHITE_, punch * pw); }
      else if (!first) add(i, old, boom_ * pw * .62f);
      if (d < .02f && d > -.22f) add(i, WHITE_, boom_ * pw * .55f * (1 + d / .22f));           // the edge of the wave
    }
  }
}

// What fits to which dance. The song's number says where it starts, so two songs with the same dance differ too.
static const uint8_t SHOW[Beat::DANCES][8] = {
    {BALL, RINGS, TRAIN, PAINT, TWINS, PUMP, CHESS, TOWER},           // bounce
    {CHESS, PAINT, TOWER, RINGS, DISCO, BALL, TRAIN, PUMP},           // headbang
    {TRAIN, BALL, BARS, CHESS, TWINS, PAINT, PUMP, RINGS},            // cool
    {TWINS, BALL, WAVE, FIREWORK, PAINT, RINGS, PUMP, TRAIN},         // sway
    {CHESS, DISCO, TRAIN, TOWER, BARS, BALL, PAINT, RINGS},           // robot
    {FIREWORK, RINGS, TWINS, BALL, PUMP, PAINT, WAVE, TRAIN},         // stars
    {TOWER, CHESS, BALL, PUMP, PAINT, RINGS, TWINS, TRAIN},           // gym
    {TWINS, RINGS, TOWER, PAINT, FIREWORK, TRAIN, BALL, CHESS},       // hands up
    {PUMP, BARS, TWINS, BALL, FIREWORK, PAINT, TRAIN, RINGS},         // singer
    {RAINBOW, DISCO, BALL, TOWER, RINGS, TRAIN, CHESS, FIREWORK}};    // party
static const uint8_t CALM[4] = {WAVE, BALL, TWINS, FIREWORK};

// Fast flashing is dangerous for some people: at most 3 flashes in any second. A flash = brighter by 10 % of full light, and dark again.
// Counted for every quarter and for the whole strip; the fourth one doesn't get that bright. Before a big bass hit one is kept for it.
struct Zone { float lo, hi, step; int8_t dir; uint32_t at[3]; };
static Zone zone[5];
static float dim_ = 1;                          // how far the strip is held back at the moment

static void calmFlashes(uint8_t *rgb) {
  uint32_t now = millis();
  float g = gain() / 255, v[5] = {}, k = 1;
  int cnt[5] = {};
  for (int i = 0; i < N; i++) {
    float l = (.2126f * rgb[i * 3] + .7152f * rgb[i * 3 + 1] + .0722f * rgb[i * 3 + 2]) * g;
    int z = i * 4 / N;
    v[z] += l; cnt[z]++;
    v[4] += l; cnt[4]++;
  }
  int most = Beat::hitIn() < .7f && boom_ < .05f ? 2 : 3;
  for (int z = 0; z < 5; z++) {
    if (!cnt[z]) continue;
    v[z] /= cnt[z];
    if (zone[z].dir <= 0 && v[z] > zone[z].lo + .085f && now - zone[z].at[most - 1] < 1080) k = min(k, (zone[z].lo + .08f) / v[z]);
  }
  if (now - groupAt > 40) k = min(k, dim_ + .05f);        // let go gently, or the limiter flickers itself; a bass hit starts at full light
  dim_ = k;
  if (k < 1) for (int i = 0; i < N * 3; i++) rgb[i] = (uint8_t)(rgb[i] * k);
  for (int z = 0; z < 5; z++) {
    Zone &q = zone[z];
    float l = v[z] * k;
    q.hi = max(q.hi, l); q.lo = min(q.lo, l);
    if (q.dir <= 0 && l > q.lo + .085f) { q.dir = 1; q.hi = q.step = l; q.at[2] = q.at[1]; q.at[1] = q.at[0]; q.at[0] = now; }
    else if (q.dir > 0 && l > q.step + .085f) { q.step = l; q.at[0] = now; }                   // still climbing: the time of the last jump counts
    else if (q.dir >= 0 && l < q.hi - .085f) { q.dir = -1; q.lo = l; }
  }
}

void draw(uint8_t *rgb, uint16_t n) {
  N = constrain((int)n, 1, LED_COUNT_MAX);
  if (Beat::test()) {                                          // sync test: one white flash on every beat, dark between them
    float s = Beat::sinceBeat(), k = s < 0 ? 0 : s < .05f ? 1 : expf(-(s - .05f) * 16);
    memset(rgb, k < .02f ? 0 : (int)(k * 255), N * 3);
    shown_ = (uint32_t)(k * 255) * 0x010101u;
    return;
  }
  colours();
  int no = (int)floorf(Beat::phase()), slot = no >> 3, sd = Beat::seed();
  if (slot != slotWas || songWas != Beat::started()) {         // every 8 beats the next effect
    slotWas = slot;
    songWas = Beat::started();
    cur = (Effect)(Beat::energy() < .33f ? CALM[(slot + sd) & 3] : SHOW[Beat::dance() % Beat::DANCES][(slot + sd) & 7]);
  }
  Effect e = force_ >= 0 ? (Effect)force_ : Beat::drop() || Beat::bassDrop() ? RAVE : cur;
  memset(px, 0, sizeof(px[0]) * N);
  paint(e);
  boom();
  for (int i = 0; i < N; i++)
    for (int j = 0; j < 3; j++) rgb[i * 3 + j] = (uint8_t)(clamp01(px[i][j] * 1.4f) * 255);
  calmFlashes(rgb);
  Col c = boom_ > .4f ? boomCol(groupNo) : colour(no);
  float k = (.35f + .65f * max(Beat::pulse(), boom_)) * sqrtf(gain()) * 255;
  shown_ = (uint32_t)(c.r * k) << 16 | (uint32_t)(c.g * k) << 8 | (uint32_t)(c.b * k);
  if (e != cur && force_ >= 0) cur = e;
}

// The eye sees half as bright only at a quarter of the light, so it is squared.
// At the loudest moments of the song: volume 0 = 18 %, 40 = 42 %, 70 = 68 %, 100 = 100 %. In a quiet moment down to 38 % of that.
float gain() {
  if (Beat::test()) return .7f;                                // (its flash has to be seen at any volume)
  float g = (.42f + .58f * Beat::volume()) * (.62f + .38f * max(Beat::loud(), boom_));
  return g * g;
}

uint32_t shown() { return shown_; }
Effect effect() { return (Beat::drop() || Beat::bassDrop()) && force_ < 0 ? RAVE : cur; }
void force(int e) { force_ = e; }
}  // namespace Lights
