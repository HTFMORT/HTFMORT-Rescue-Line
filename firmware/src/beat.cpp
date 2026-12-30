#include "beat.h"

namespace Beat {

struct Next { bool on; int no; uint32_t at; float s; };
static Next next_[3];                                 // in this order
static int dance_ = 0, bpm_ = 120, seed_ = 0, no_ = 0;
static uint32_t col_[2] = {0x3FE6D4, 0xFF6FA8}, at_ = 0, styleMs = 0, startMs = 0;
static bool on_ = false, leds_ = false, test_ = false;
static float strong = 0, eGoal = .5f, e_ = .5f, eLow = .5f, band_[8], bandGoal[8], lev = 0, vol_ = .7f, loud_ = 0, top_ = .4f;
static int dropNo = -100;
static uint32_t lastUp = 0;
struct Hit { int no; uint32_t at; float p; };          // the big bass hits, anywhere between the beats
static const int HITS = 4;
static Hit hits_[HITS], coming = {-1, 0, 0};           // the last ones, the newest first; the next one
static int bassNo = -100;

static void noHits() {
  for (Hit &h : hits_) h = {-1, 0, 0};
  coming.no = -1;
  bassNo = -100;
}

static float clamp01(float v) { return v < 0 ? 0 : v > 1 ? 1 : v; }

static void over() {
  on_ = leds_ = test_ = false;
  for (Next &q : next_) q.on = false;
  noHits();
}

static void style(char *s) {
  char *e;
  int d = strtol(s, &e, 10);
  if (d < 0 || e == s) { over(); return; }
  uint32_t a = strtoul(e, &e, 16) & 0xFFFFFF, b = strtoul(e, &e, 16) & 0xFFFFFF;
  int bp = strtol(e, &e, 10), en = strtol(e, &e, 10), l = strtol(e, &e, 10), sd = strtol(e, &e, 10);
  if (bp < 30 || bp > 300) return;                    // a damaged line
  char *q;
  long v = strtol(e, &q, 10);
  vol_ = q == e ? .7f : clamp01(v / 100.0f);          // older Pi files don't send it
  if (!on_ || sd != seed_) {                          // another song
    startMs = millis();
    e_ = eLow = clamp01(en / 100.0f);
    dropNo = -100;
    top_ = .4f;
    noHits();
  }
  dance_ = d % DANCES;
  col_[0] = a; col_[1] = b;
  bpm_ = bp;
  eGoal = clamp01(en / 100.0f);
  leds_ = l == 1 || l == 2;
  test_ = l == 2;
  seed_ = sd;
  on_ = true;
  styleMs = millis();
}

static void beats(char *s) {
  char *e;
  uint32_t now = millis();
  int no = strtol(s, &e, 10);
  if (no < 0 || no > 99999) return;                   // a damaged line
  Next in[2] = {}, due = {};
  for (int i = 0; i < 2; i++) {
    char *q;
    long ms = strtol(e, &q, 10);
    if (q == e) break;
    long st = strtol(q, &e, 10);
    in[i] = {ms >= 0 && ms < 5000, no + i, now + (uint32_t)constrain(ms, 0L, 5000L), clamp01(st / 100.0f)};
  }
  // The line comes a little early or late: the beat before these two may still be on its way. It must not get lost.
  for (const Next &q : next_) if (q.on && q.no == no - 1 && (int32_t)(q.at - now) < 400) due = q;
  if (no == no_ && now - at_ < 200) { in[0] = in[1]; in[1].on = false; }      // this one was just now
  else if (!due.on && no != no_ + 1 && in[0].on) {    // a jump in the song, or its start
    no_ = no - 1;
    at_ = in[0].at - 60000 / bpm_;
    strong = 0;
  }
  int k = 0;
  if (due.on) next_[k++] = due;
  for (const Next &q : in) if (q.on) next_[k++] = q;
  while (k < 3) next_[k++].on = false;
}

static void fire() {                                  // the announced hit is there
  if (millis() - coming.at < 200 || (int32_t)(coming.at - millis()) > 0) {            // not one that got stuck
    for (int i = HITS - 1; i > 0; i--) hits_[i] = hits_[i - 1];
    hits_[0] = coming;
    if (coming.p > .995f) bassNo = (int)lroundf(phase());
  }
  coming.no = -1;
}

// <number> <ms> <power>, again and again until it is there: a lost line does no harm
static void bass(char *s) {
  char *e, *q;
  long no = strtol(s, &e, 10), ms = strtol(e, &q, 10);
  if (e == s || q == e) return;
  long p = strtol(q, &e, 10);
  if (e == q || no < 0 || no > 99999 || ms < 0 || ms > 1000 || p < 1 || p > 100) return;      // a damaged line
  uint32_t at = millis() + ms;
  if (hits_[0].no == no && (int32_t)(at - hits_[0].at) < 1500) return;      // this one was just now
  if (coming.no >= 0 && coming.no != no && (int32_t)(coming.at - millis()) < 100) fire();      // the next one is told a little early
  coming = {(int)no, at, p / 100.0f};
}

void onLine(char k, char *s) {
  if (k == 'M') style(s);
  else if (k == 'K') beats(s);
  else if (k == 'V') {
    while (*s == ' ') s++;
    float sum = 0;
    for (int i = 0; i < 8; i++) {
      char c = s[i];
      int v = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : -1;
      if (v < 0) return;
      bandGoal[i] = v / 15.0f;
      sum += bandGoal[i];
    }
    lev += (sum / 8 - lev) * .6f;
    if (s[8] == ' ') bass(s + 9);
  }
}

void update() {
  uint32_t now = millis();
  if (on_ && now - styleMs > 1200) over();
  if (now - lastUp < 10 && !(next_[0].on && (int32_t)(now - next_[0].at) >= 0)) return;      // (a beat doesn't wait)
  float dt = min((now - lastUp) / 1000.0f, .1f);
  lastUp = now;
  for (int i = 0; i < 8; i++) {
    if (!on_) bandGoal[i] = 0;
    band_[i] += (bandGoal[i] - band_[i]) * min(1.0f, dt * (bandGoal[i] > band_[i] ? 40 : 14));      // up at once, down slowly
  }
  if (!on_) { lev = loud_ = 0; return; }
  top_ = max(lev, top_ - (top_ - .3f) * dt * .02f);   // the loudest moments of the song so far
  float l = clamp01(lev / (top_ * .92f));
  loud_ += (l - loud_) * min(1.0f, dt * (l > loud_ ? 30 : 5));
  e_ += (eGoal - e_) * min(1.0f, dt * 2.5f);
  if (coming.no >= 0 && (int32_t)(now - coming.at) >= 0) fire();
  while (next_[0].on && (int32_t)(now - next_[0].at) >= 0) {
    no_ = next_[0].no;
    at_ = next_[0].at;
    strong = next_[0].s;
    next_[0] = next_[1];
    next_[1] = next_[2];
    next_[2].on = false;
    if (eGoal > eLow + .28f && eGoal > .6f) { dropNo = no_; eLow = eGoal; }      // a quiet part, and now it goes off
    else eLow = eGoal < eLow ? eGoal : eLow + (eGoal - eLow) * .06f;
  }
}

float hit(uint8_t i) { return on_ && i < HITS && hits_[i].no >= 0 ? min((int32_t)(millis() - hits_[i].at) / 1000.0f, 99.0f) : 99; }
float hitPower(uint8_t i) { return i < HITS ? hits_[i].p : 0; }
float hitIn() { return on_ && coming.no >= 0 ? max((int32_t)(coming.at - millis()) / 1000.0f, 0.0f) : 99; }
float hitNext() { return on_ && coming.no >= 0 ? coming.p : 0; }
float sinceBeat() { return (int32_t)(millis() - at_) / 1000.0f; }
bool bassDrop() { return on_ && no_ - bassNo >= 0 && no_ - bassNo < 4; }

bool live() { return on_; }
bool lights() { return on_ && leds_; }
bool test() { return on_ && test_; }
Dance dance() { return (Dance)dance_; }
uint32_t colour(uint8_t i) { return col_[i & 1]; }
int seed() { return seed_; }
int bpm() { return bpm_; }
int count() { return no_; }
float phase(float ahead) {
  float ms = (int32_t)(millis() - at_) + ahead * 1000, len = next_[0].on ? max((float)(int32_t)(next_[0].at - at_), 100.0f) : 60000.0f / bpm_;
  if (ms <= len) return no_ + clamp01(ms / len);
  if (!next_[0].on) return no_ + 1;                   // nobody knows what comes: wait there
  float len2 = next_[1].on ? max((float)(int32_t)(next_[1].at - next_[0].at), 100.0f) : len;
  return no_ + 1 + clamp01((ms - len) / len2);
}
float pulse() {
  float t = (int32_t)(millis() - at_) / 1000.0f;
  if (t < 0 || t > 2) return 0;
  float k = .55f + .45f * strong;
  if (bpm_ > 175 && no_ & 1) k *= .3f;                // very fast songs: every second beat
  return k * expf(-t * 7);
}
float energy() { return e_; }
float band(uint8_t i) { return band_[i & 7]; }
float level() { return lev; }
float loud() { return loud_; }
float volume() { return vol_; }
bool drop() { return on_ && no_ - dropNo >= 0 && no_ - dropNo < 4; }
uint32_t started() { return startMs; }
}  // namespace Beat
