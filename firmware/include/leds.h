// WS2812B strip (PE15), 6 status LEDs (active LOW), passive buzzer
#pragma once
#include <Arduino.h>

namespace Leds {
enum Mode : uint8_t { OFF, SOLID, BREATHE, RAINBOW, CHASE, POLICE, SCANNER,
                      CONFETTI, STROBE, FIRE, OCEAN, HEART, DISCO, SPARKLE, MODE_COUNT };

void begin();
void update(bool allowShow);           // call every loop; draws at LED_FPS

bool setModeByName(const char *name);
void setMode(Mode m);
Mode mode();
const char *modeName();
void setSpeed(float s);                // animation speed, 0.2 .. 4 (1 = normal)
float speed();
void setColor(uint8_t r, uint8_t g, uint8_t b);
void setBrightness(uint8_t b);
bool setCount(uint16_t n);
uint16_t count();
uint8_t brightness();
uint32_t color();
uint16_t estimatedMa();                // after the current limiter
bool beat();                           // the strip follows the song on the speaker now (mode() comes back after it)
uint32_t shown();                      // ... and its average colour, 0xRRGGBB

// status LEDs: idx 0..5 = RUN, PI, LINE, VICT, ERR, BAT
void sledAuto(uint8_t idx);            // back to automatic behaviour
void sledSet(uint8_t idx, bool on);    // manual override
bool sledManual(uint8_t idx);
void sledAutoValue(uint8_t idx, bool on);  // used by main for automatic LEDs
uint8_t sledBits();

void beep(uint16_t hz, uint16_t ms);
}  // namespace Leds
