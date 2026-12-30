// ILI9341 display + XPT2046 touch on SPI1, and the screen settings kept in the EEPROM
#pragma once
#include <Arduino.h>

namespace Display {

struct Settings {
  uint32_t magic;
  uint8_t version;
  uint8_t flip;          // 1 = screen turned 180 deg
  uint8_t backlight;     // 10..255
  uint8_t winChance;     // slot machine: % chance of a jackpot
  uint8_t spins;         // 360s after a jackpot
  uint8_t spinPower;     // % command for the spins
  uint8_t maxSpeed;      // drive pad max %
  uint8_t music;         // buzzer music on in party moods
  uint8_t calOk;         // touch calibrated
  uint8_t pad[3];        // 0: orientation the touch was calibrated in, 1: face after x 5 s (ui.cpp), 2: lowest touch pressure / 10, 0 = TOUCH_Z_MIN
  float cal[6];          // touch: x = c0*a + c1*b + c2, y = c3*a + c4*b + c5
};

bool begin();                           // display on, touch ready, settings loaded
Settings &settings();
void saveSettings();                    // write to the EEPROM (call after a change)
bool eeRead(uint16_t addr, uint8_t *buf, size_t n);          // the EEPROM itself (guard.cpp keeps its settings there too)
bool eeWrite(uint16_t addr, const uint8_t *buf, size_t n);

void setBacklight(uint8_t v);
void setFlip(bool flip);

// drawing for the LVGL flush (pixels already in display byte order)
void pushRect(int16_t x0, int16_t y0, int16_t x1, int16_t y1, uint8_t *px, uint32_t bytes);
void fill(uint16_t color);
void fillRect(int16_t x, int16_t y, int16_t w, int16_t h, uint16_t color);

// touch
bool touchRaw(int16_t &a, int16_t &b);  // averaged raw reading, false = not touched
int touchMin();                          // pressure that counts as a touch
int pressure();                          // the last reading, also one that was too light
// diagnosis: pen pin LOW now, pressure (>= touchMin() = pressed), raw position, pen pin ever LOW
void touchProbe(bool &pen, int &z, int16_t &a, int16_t &b, bool &irqSeen);
bool touched(int16_t &x, int16_t &y);   // calibrated screen position
// 3-point calibration: screen points s[i] (x,y) touched at raw points r[i] (a,b)
bool setCalibration(const int16_t sx[3], const int16_t sy[3], const int16_t ra[3], const int16_t rb[3]);

}  // namespace Display
