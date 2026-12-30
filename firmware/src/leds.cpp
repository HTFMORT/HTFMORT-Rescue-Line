#include "leds.h"
#include "beat.h"
#include "config.h"
#include "face.h"
#include "lights.h"
#include "show.h"
#include "strip.h"

namespace Leds {

static Mode mode_ = OFF;
static uint8_t cr = 255, cg = 80, cb = 0;    // base colour
static uint8_t bright = LED_DEFAULT_BRIGHT;
static uint16_t n = LED_COUNT_DEFAULT;
static bool dirty = true;
static uint32_t lastFrame = 0;
static uint16_t lastMa = 0;
static uint8_t frameBuf[LED_COUNT_MAX * 3];

static const char *MODE_NAMES[MODE_COUNT] = {"off", "solid", "breathe", "rainbow",
                                             "chase", "police", "scanner", "confetti",
                                             "strobe", "fire", "ocean", "heart", "disco", "sparkle"};
static float spd = 1.0f;                     // animation speed
static uint32_t vt = 0, lastReal = 0;        // "virtual" time that runs at spd
static uint8_t heat[LED_COUNT_MAX];          // fire / sparkle / confetti state
static uint32_t rng = 0x12345678;
static inline uint32_t rnd() { rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5; return rng; }

static bool sledMan[NUM_SLED] = {false};
static bool sledManVal[NUM_SLED] = {false};
static bool sledAutoVal[NUM_SLED] = {false};
static bool sledWritten[NUM_SLED] = {false};

static void sledWrite(uint8_t i, bool on) {
  sledWritten[i] = on;
  digitalWrite(SLED_PINS[i], on ? LOW : HIGH);   // active LOW
}

static void wheel(uint8_t pos, uint8_t &r, uint8_t &g, uint8_t &b) {
  pos = 255 - pos;
  if (pos < 85) { r = 255 - pos * 3; g = 0; b = pos * 3; }
  else if (pos < 170) { pos -= 85; r = 0; g = pos * 3; b = 255 - pos * 3; }
  else { pos -= 170; r = pos * 3; g = 255 - pos * 3; b = 0; }
}

// Fill frameBuf (RGB, full scale) for the current mode_ and time
static void render(uint32_t t) {
  memset(frameBuf, 0, n * 3);
  switch (mode_) {
    case OFF: break;
    case SOLID:
      for (uint16_t i = 0; i < n; i++) { frameBuf[i*3] = cr; frameBuf[i*3+1] = cg; frameBuf[i*3+2] = cb; }
      break;
    case BREATHE: {
      float k = 0.5f - 0.5f * cosf((t % 2000) * 0.001f * PI);   // 2 s period
      for (uint16_t i = 0; i < n; i++) {
        frameBuf[i*3] = cr * k; frameBuf[i*3+1] = cg * k; frameBuf[i*3+2] = cb * k;
      }
    } break;
    case RAINBOW:
      for (uint16_t i = 0; i < n; i++) {
        uint8_t r, g, b;
        wheel(uint8_t(i * 256 / max<uint16_t>(n, 1) + t / 10), r, g, b);
        frameBuf[i*3] = r; frameBuf[i*3+1] = g; frameBuf[i*3+2] = b;
      }
      break;
    case CHASE: {
      uint16_t head = (t / 40) % max<uint16_t>(n, 1);
      for (uint8_t k = 0; k < 8 && k < n; k++) {
        uint16_t i = (head + n - k) % n;
        float f = 1.0f - k / 8.0f;
        frameBuf[i*3] = cr * f; frameBuf[i*3+1] = cg * f; frameBuf[i*3+2] = cb * f;
      }
    } break;
    case POLICE: {
      bool phase = (t / 400) % 2;          // which half is lit
      bool flash = ((t / 70) % 2) == 0;    // strobe inside the half
      if (!flash) break;
      for (uint16_t i = 0; i < n; i++) {
        bool left = i < n / 2;
        if (left == phase) frameBuf[i*3] = 255;
        else frameBuf[i*3+2] = 255;
      }
    } break;
    case SCANNER: {
      uint16_t span = n > 1 ? (n - 1) * 2 : 1;
      uint16_t p = (t / 15) % span;
      uint16_t head = p < n ? p : span - p;
      for (uint16_t i = 0; i < n; i++) {
        int d = abs((int)i - (int)head);
        if (d < 5) {
          float f = 1.0f - d / 5.0f;
          frameBuf[i*3] = cr * f; frameBuf[i*3+1] = cg * f; frameBuf[i*3+2] = cb * f;
        }
      }
    } break;
    case CONFETTI: {                       // random coloured dots that fade
      static uint32_t lastT = 0;
      uint32_t steps = (t - lastT) / 16;
      if (steps) lastT = t;
      for (uint16_t i = 0; i < n; i++) {
        if (steps) heat[i] = heat[i] > 12 * steps ? heat[i] - 12 * steps : 0;
      }
      for (uint32_t k = 0; k < steps; k++) {
        uint16_t i = rnd() % n;
        heat[i] = 255;
        frameBuf[i*3] = 0;                   // colour chosen below from the index + time
      }
      for (uint16_t i = 0; i < n; i++) {
        if (!heat[i]) continue;
        uint8_t r, g, b;
        wheel(uint8_t(i * 37 + (t >> 6)), r, g, b);
        frameBuf[i*3] = r * heat[i] / 255; frameBuf[i*3+1] = g * heat[i] / 255; frameBuf[i*3+2] = b * heat[i] / 255;
      }
    } break;
    case STROBE: {                         // multicolour flashes
      if (((t / 60) % 3) != 0) break;
      uint8_t r, g, b;
      wheel(uint8_t((t / 180) * 53), r, g, b);
      for (uint16_t i = 0; i < n; i++) { frameBuf[i*3] = r; frameBuf[i*3+1] = g; frameBuf[i*3+2] = b; }
    } break;
    case FIRE: {                           // flickering flames
      for (uint16_t i = 0; i < n; i++) {
        int h = heat[i] - (rnd() % 24);
        if ((rnd() % 100) < 18) h += 120 + rnd() % 90;
        heat[i] = constrain(h, 0, 255);
        uint8_t v = heat[i];
        frameBuf[i*3] = 255 * v / 255;
        frameBuf[i*3+1] = v > 128 ? (v - 128) * 2 * 140 / 255 : v / 6;
        frameBuf[i*3+2] = v > 230 ? (v - 230) * 4 : 0;
      }
    } break;
    case OCEAN: {                          // slow blue-teal waves
      for (uint16_t i = 0; i < n; i++) {
        float a = sinf(i * 0.21f + t * 0.0021f) * 0.5f + 0.5f;
        float c = sinf(i * 0.09f - t * 0.0013f) * 0.5f + 0.5f;
        frameBuf[i*3] = 0;
        frameBuf[i*3+1] = 40 + 120 * a * c;
        frameBuf[i*3+2] = 90 + 165 * a;
      }
    } break;
    case HEART: {                          // pink double heartbeat
      uint32_t p = t % 1100;
      float k = p < 120 ? p / 120.0f : p < 240 ? 1 - (p - 120) / 120.0f :
                p < 360 ? 0.6f * (p - 240) / 120.0f : p < 560 ? 0.6f * (1 - (p - 360) / 200.0f) : 0;
      k = 0.08f + 0.92f * k;
      for (uint16_t i = 0; i < n; i++) { frameBuf[i*3] = 255 * k; frameBuf[i*3+1] = 20 * k; frameBuf[i*3+2] = 110 * k; }
    } break;
    case DISCO: {                          // blocks of colour jumping to the beat
      uint16_t block = max<uint16_t>(n / 8, 1);
      uint32_t beat = t / 470;
      for (uint16_t i = 0; i < n; i++) {
        uint8_t r, g, b;
        wheel(uint8_t((i / block) * 61 + beat * 97), r, g, b);
        frameBuf[i*3] = r; frameBuf[i*3+1] = g; frameBuf[i*3+2] = b;
      }
    } break;
    case SPARKLE: {                        // dim base colour + white sparks
      for (uint16_t i = 0; i < n; i++) {
        heat[i] = heat[i] > 30 ? heat[i] - 30 : 0;
        if ((rnd() % 1000) < 25) heat[i] = 255;
        uint8_t w = heat[i];
        frameBuf[i*3] = max<uint8_t>(cr / 6, w); frameBuf[i*3+1] = max<uint8_t>(cg / 6, w); frameBuf[i*3+2] = max<uint8_t>(cb / 6, w);
      }
    } break;
    default: break;
  }
}

// The strip dances to the song on the speaker (option "LEDs", drawn in lights.cpp). It lies over the chosen mode, which
// comes back by itself when the song is over.
#define MUSIC_FPS 60                         // the DMA sends it, so twice as many pictures cost nothing
static bool beatOn = false;
static uint32_t shown_ = 0;
static bool wantBeat() { return Beat::lights() && !Show::partyOn() && !Show::spinning() && !Face::atWork(); }

// Apply brightness + current limiter, push to the strip
static void output() {
  uint32_t sum = 0;
  for (uint16_t i = 0; i < n * 3; i++) sum += frameBuf[i];
  float scale = beatOn ? sqrtf(bright / 255.0f) * Lights::gain() : bright / 255.0f;      // music: the volume and the loudness count too
  float ma = sum * scale / 255.0f * LED_MA_PER_CHANNEL;
  if (ma > LED_CURRENT_LIMIT_MA) { scale *= LED_CURRENT_LIMIT_MA / ma; ma = LED_CURRENT_LIMIT_MA; }
  lastMa = (uint16_t)ma;
  if (beatOn) shown_ = Lights::shown();                // for the picture on the web page
  static uint8_t px[LED_COUNT_MAX * 3];
  for (uint16_t i = 0; i < n * 3; i++) px[i] = frameBuf[i] * scale;
  Strip::show(px, n);
}

void begin() {
  for (uint8_t i = 0; i < NUM_SLED; i++) {
    digitalWrite(SLED_PINS[i], HIGH);     // off before becoming an output
    pinMode(SLED_PINS[i], OUTPUT);
  }
  Strip::begin();
  dirty = true;
}

void update(bool allowShow) {
  // status LEDs
  for (uint8_t i = 0; i < NUM_SLED; i++) {
    bool v = sledMan[i] ? sledManVal[i] : sledAutoVal[i];
    if (v != sledWritten[i]) sledWrite(i, v);
  }
  // strip
  uint32_t now = millis();
  bool beat = wantBeat();
  if (beat != beatOn) { beatOn = beat; dirty = true; }       // the song starts or is over: back to the chosen mode
  if (beatOn && Beat::test()) {      // sync test: buzzer and strip on the beat, without waiting for the next picture
    static int was = -1;
    if (Beat::count() != was && Beat::sinceBeat() < .05f) { beep(2700, 12); lastFrame = now - 1000; }
    was = Beat::count();
  }
  bool animated = beatOn || (mode_ != OFF && mode_ != SOLID);
  if (Strip::ready() && Strip::lost()) dirty = true;
  if (!dirty && !animated) return;
  if (now - lastFrame < 1000 / (beatOn ? MUSIC_FPS : LED_FPS)) return;
  if (!Strip::ready()) return;       // the last picture is still on its way to the strip
  if (!allowShow && !Strip::dma()) return;             // old way, serial bytes waiting: handle them first
  lastFrame = now;
  vt += (uint32_t)((now - lastReal) * spd);
  lastReal = now;
  if (beatOn) Lights::draw(frameBuf, n);
  else render(vt);
  output();
  dirty = false;
}

bool setModeByName(const char *name) {
  for (uint8_t i = 0; i < MODE_COUNT; i++) {
    if (strcasecmp(name, MODE_NAMES[i]) == 0) { mode_ = (Mode)i; dirty = true; return true; }
  }
  return false;
}
void setMode(Mode m) { if (m < MODE_COUNT) { mode_ = m; dirty = true; } }
Mode mode() { return Leds::mode_; }
const char *modeName() { return MODE_NAMES[mode_]; }
void setSpeed(float s) { spd = constrain(s, 0.2f, 4.0f); }
float speed() { return spd; }
void setColor(uint8_t r, uint8_t g, uint8_t b) {
  cr = r; cg = g; cb = b;
  if (mode_ == OFF) mode_ = SOLID;
  dirty = true;
}
void setBrightness(uint8_t b) { bright = b; dirty = true; }
bool setCount(uint16_t c) {
  if (c < 1 || c > LED_COUNT_MAX) return false;
  Strip::dark(n);                      // blank the old length first
  n = c;
  dirty = true;
  return true;
}
uint16_t count() { return n; }
uint8_t brightness() { return bright; }
uint32_t color() { return (uint32_t(cr) << 16) | (uint32_t(cg) << 8) | cb; }
uint16_t estimatedMa() { return (mode_ == OFF && !beatOn) ? 0 : lastMa; }
bool beat() { return beatOn; }
uint32_t shown() { return shown_; }

void sledAuto(uint8_t i) { if (i < NUM_SLED) sledMan[i] = false; }
void sledSet(uint8_t i, bool on) { if (i < NUM_SLED) { sledMan[i] = true; sledManVal[i] = on; } }
bool sledManual(uint8_t i) { return i < NUM_SLED && sledMan[i]; }
void sledAutoValue(uint8_t i, bool on) { if (i < NUM_SLED) sledAutoVal[i] = on; }
uint8_t sledBits() {
  uint8_t b = 0;
  for (uint8_t i = 0; i < NUM_SLED; i++) if (sledWritten[i]) b |= (1 << i);
  return b;
}

void beep(uint16_t hz, uint16_t ms) {
  if (hz < 50) hz = 50;
  if (hz > 8000) hz = 8000;
  if (ms > 3000) ms = 3000;
  tone(BUZZER_PIN, hz, ms);
}
}  // namespace Leds
