#include "display.h"
#include <SPI.h>
#include <Wire.h>
#include "config.h"
#include "ui_config.h"

namespace Display {

static const uint32_t MAGIC = 0x48544631;   // "HTF1"
static Settings S;
static SPISettings tftSpi(TFT_SPI_HZ, MSBFIRST, SPI_MODE0);
static SPISettings touchSpi(TOUCH_SPI_HZ, MSBFIRST, SPI_MODE0);
static PinName dcPin, csPin;

// ------------------------------------------------------------- low level ---
static inline void csLow()  { digitalWriteFast(csPin, LOW); }
static inline void csHigh() { digitalWriteFast(csPin, HIGH); }
static inline void dcCmd()  { digitalWriteFast(dcPin, LOW); }
static inline void dcData() { digitalWriteFast(dcPin, HIGH); }

static void command(uint8_t c, const uint8_t *data = nullptr, uint8_t n = 0) {
  SPI.beginTransaction(tftSpi);
  csLow();
  dcCmd();
  SPI.transfer(c);
  dcData();
  for (uint8_t i = 0; i < n; i++) SPI.transfer(data[i]);
  csHigh();
  SPI.endTransaction();
}

static void window(int16_t x0, int16_t y0, int16_t x1, int16_t y1) {
  uint8_t c[4] = {uint8_t(x0 >> 8), uint8_t(x0), uint8_t(x1 >> 8), uint8_t(x1)};
  uint8_t r[4] = {uint8_t(y0 >> 8), uint8_t(y0), uint8_t(y1 >> 8), uint8_t(y1)};
  command(0x2A, c, 4);   // column address
  command(0x2B, r, 4);   // page address
}

// ILI9341 power-up register values (from the controller datasheet / common modules)
static const uint8_t INIT[] = {
    0xEF, 3, 0x03, 0x80, 0x02,
    0xCF, 3, 0x00, 0xC1, 0x30,
    0xED, 4, 0x64, 0x03, 0x12, 0x81,
    0xE8, 3, 0x85, 0x00, 0x78,
    0xCB, 5, 0x39, 0x2C, 0x00, 0x34, 0x02,
    0xF7, 1, 0x20,
    0xEA, 2, 0x00, 0x00,
    0xC0, 1, 0x23,                   // power control 1
    0xC1, 1, 0x10,                   // power control 2
    0xC5, 2, 0x3E, 0x28,             // VCOM 1
    0xC7, 1, 0x86,                   // VCOM 2
    0x37, 1, 0x00,                   // no vertical scroll
    0x3A, 1, 0x55,                   // 16 bit pixels
    0xB1, 2, 0x00, 0x18,             // frame rate
    0xB6, 3, 0x08, 0x82, 0x27,       // display function
    0xF2, 1, 0x00,                   // 3-gamma off
    0x26, 1, 0x01,                   // gamma curve 1
    0xE0, 15, 0x0F, 0x31, 0x2B, 0x0C, 0x0E, 0x08, 0x4E, 0xF1, 0x37, 0x07, 0x10, 0x03, 0x0E, 0x09, 0x00,
    0xE1, 15, 0x00, 0x0E, 0x14, 0x03, 0x11, 0x07, 0x31, 0xC1, 0x48, 0x08, 0x0F, 0x0C, 0x31, 0x36, 0x0F,
    0x00};

// ------------------------------------------------------------- settings ---
bool eeRead(uint16_t addr, uint8_t *buf, size_t n) {
  while (n) {
    size_t k = n > 28 ? 28 : n;
    Wire.beginTransmission(ADDR_EEPROM);
    Wire.write(uint8_t(addr >> 8));
    Wire.write(uint8_t(addr));
    if (Wire.endTransmission(false) != 0) return false;
    if (Wire.requestFrom((uint8_t)ADDR_EEPROM, (uint8_t)k) != k) return false;
    for (size_t i = 0; i < k; i++) *buf++ = Wire.read();
    addr += k;
    n -= k;
  }
  return true;
}

bool eeWrite(uint16_t addr, const uint8_t *buf, size_t n) {
  while (n) {
    size_t room = 64 - (addr % 64);          // stay inside one 64-byte page
    size_t k = min(min(n, room), (size_t)28);
    Wire.beginTransmission(ADDR_EEPROM);
    Wire.write(uint8_t(addr >> 8));
    Wire.write(uint8_t(addr));
    Wire.write(buf, k);
    if (Wire.endTransmission() != 0) return false;
    delay(6);                                // write cycle
    addr += k;
    buf += k;
    n -= k;
  }
  return true;
}

static void defaults() {
  memset(&S, 0, sizeof(S));
  S.magic = MAGIC;
  S.version = 1;
  S.flip = 0;
  S.backlight = 220;
  S.winChance = 30;
  S.spins = 2;
  S.spinPower = 55;
  S.maxSpeed = 60;
  S.music = 1;
  S.calOk = 0;
}

Settings &settings() { return S; }

void saveSettings() { eeWrite(SETTINGS_EE_ADDR, (const uint8_t *)&S, sizeof(S)); }

// ---------------------------------------------------------------- public ---
void setBacklight(uint8_t v) {
  if (v < 10) v = 10;
  analogWrite(TFT_BL_PIN, v);
}

void setFlip(bool flip) {
  uint8_t madctl = flip ? 0xE8 : 0x28;       // landscape (MV + BGR), or turned 180 deg
  command(0x36, &madctl, 1);
}

bool begin() {
  dcPin = digitalPinToPinName(TFT_DC_PIN);
  csPin = digitalPinToPinName(TFT_CS_PIN);
  pinMode(TFT_CS_PIN, OUTPUT);
  digitalWrite(TFT_CS_PIN, HIGH);
  pinMode(TOUCH_CS_PIN, OUTPUT);
  digitalWrite(TOUCH_CS_PIN, HIGH);
  pinMode(TFT_DC_PIN, OUTPUT);
  pinMode(TFT_RST_PIN, OUTPUT);
  pinMode(TOUCH_IRQ_PIN, INPUT_PULLUP);
  pinMode(TFT_BL_PIN, OUTPUT);
  digitalWrite(TFT_BL_PIN, LOW);

  SPI.begin();
  digitalWrite(TFT_RST_PIN, HIGH);
  delay(5);
  digitalWrite(TFT_RST_PIN, LOW);
  delay(20);
  digitalWrite(TFT_RST_PIN, HIGH);
  delay(150);
  command(0x01);                             // software reset
  delay(150);
  for (const uint8_t *p = INIT; *p;) {
    uint8_t c = *p++, n = *p++;
    command(c, p, n);
    p += n;
  }
  command(0x11);                             // sleep out
  delay(120);
  command(0x29);                             // display on

  Settings tmp;
  if (eeRead(SETTINGS_EE_ADDR, (uint8_t *)&tmp, sizeof(tmp)) && tmp.magic == MAGIC && tmp.version == 1) {
    S = tmp;
  } else {
    defaults();
  }
  setFlip(S.flip);
  fill(0x0000);
  setBacklight(S.backlight);
  return true;
}

// Sends pixels through the SPI's 16-byte buffer, 4 bytes at a time, without waiting for each byte: about
// twice as fast as SPI.transfer() at the same clock. Same register steps as ST's HAL_SPI_Transmit().
// If the picture ever looks wrong: set TFT_FAST to 0.
#define TFT_FAST 1
#if TFT_FAST
static bool fastOk = true;
static bool fastWrite(const uint8_t *px, uint32_t n) {
  SPI_TypeDef *S1 = SPI.getHandle()->Instance;
  const uint32_t cfg1 = S1->CFG1, cfg2 = S1->CFG2;
  bool ok = true;
  CLEAR_BIT(S1->CR1, SPI_CR1_SPE);
  while (n && ok) {
    uint32_t k = n > 32768 ? 32768 : n;                        // always a multiple of 4 here
    MODIFY_REG(S1->CFG1, SPI_CFG1_FTHLV, 3UL << SPI_CFG1_FTHLV_Pos);     // room for 4 bytes = send 4
    MODIFY_REG(S1->CFG2, SPI_CFG2_COMM, SPI_CFG2_COMM_0);      // send only
    MODIFY_REG(S1->CR2, SPI_CR2_TSIZE, k);
    SET_BIT(S1->CR1, SPI_CR1_SPE);
    SET_BIT(S1->CR1, SPI_CR1_CSTART);
    uint32_t t = micros(), limit = 2000 + k;                   // normal: 0.27 us per byte
    for (const uint32_t *w = (const uint32_t *)px, *e = w + k / 4; w < e;) {
      if (S1->SR & SPI_SR_TXP) *(volatile uint32_t *)&S1->TXDR = *w++;
      else if (micros() - t > limit) { ok = false; break; }
    }
    while (ok && !(S1->SR & SPI_SR_EOT)) if (micros() - t > limit) ok = false;
    SET_BIT(S1->IFCR, SPI_IFCR_EOTC | SPI_IFCR_TXTFC | SPI_IFCR_UDRC | SPI_IFCR_OVRC | SPI_IFCR_MODFC);
    CLEAR_BIT(S1->CR1, SPI_CR1_SPE);
    px += k;
    n -= k;
  }
  S1->CFG1 = cfg1;                                             // as SPI.transfer() and the touch expect it
  S1->CFG2 = cfg2;
  return ok;
}
#endif

void pushRect(int16_t x0, int16_t y0, int16_t x1, int16_t y1, uint8_t *px, uint32_t bytes) {
  window(x0, y0, x1, y1);
  SPI.beginTransaction(tftSpi);
  csLow();
  dcCmd();
  SPI.transfer(0x2C);                        // memory write
  dcData();
#if TFT_FAST
  if (fastOk && !((uintptr_t)px & 3) && !(bytes & 3)) {
    fastOk = fastWrite(px, bytes);           // a time-out: the slower way from now on
    bytes = 0;
  }
#endif
  while (bytes) {
    uint32_t k = bytes > 32768 ? 32768 : bytes;
    SPI.transfer(px, k, SPI_TRANSMITONLY);
    px += k;
    bytes -= k;
  }
  csHigh();
  SPI.endTransaction();
}

void fillRect(int16_t x, int16_t y, int16_t w, int16_t h, uint16_t color) {
  static uint8_t line[TFT_W * 2];
  if (w <= 0 || h <= 0) return;
  for (int i = 0; i < w; i++) { line[i * 2] = color >> 8; line[i * 2 + 1] = color; }
  window(x, y, x + w - 1, y + h - 1);
  SPI.beginTransaction(tftSpi);
  csLow();
  dcCmd();
  SPI.transfer(0x2C);
  dcData();
  for (int r = 0; r < h; r++) {
    // transfer() overwrites nothing with SPI_TRANSMITONLY, so the line can be reused
    SPI.transfer(line, w * 2, SPI_TRANSMITONLY);
  }
  csHigh();
  SPI.endTransaction();
}

void fill(uint16_t color) { fillRect(0, 0, TFT_W, TFT_H, color); }

// ----------------------------------------------------------------- touch ---
static uint16_t readChan(uint8_t cmd) {
  SPI.transfer(cmd);
  uint8_t hi = SPI.transfer(0);
  uint8_t lo = SPI.transfer(0);
  // 12 data bits. The bit above them should always read 0, but on this robot it comes back 1
  // (every reading was 4096 too high, so all touches were thrown away): keep only the 12 bits.
  return (((uint16_t(hi) << 8) | lo) >> 3) & 0x0FFF;
}

static int16_t median5(int16_t *v) {
  for (int i = 1; i < 5; i++)
    for (int j = i; j > 0 && v[j - 1] > v[j]; j--) { int16_t t = v[j]; v[j] = v[j - 1]; v[j - 1] = t; }
  return v[2];
}

// One full reading: pressure z and position a/b (raw 0..4095), whatever the pen pin says.
static void readTouch(int &z, int16_t &a, int16_t &b) {
  int16_t va[5], vb[5];
  SPI.beginTransaction(touchSpi);
  digitalWrite(TOUCH_CS_PIN, LOW);
  uint16_t z1 = readChan(0xB1);
  uint16_t z2 = readChan(0xC1);
  z = int(z1) + 4095 - int(z2);
  readChan(0x91);                            // first reading after switching is noisy
  for (int i = 0; i < 5; i++) {
    va[i] = readChan(0x91);
    vb[i] = readChan(0xD1);
  }
  readChan(0xD0);                            // power down, pen interrupt on
  digitalWrite(TOUCH_CS_PIN, HIGH);
  SPI.endTransaction();
  a = median5(va);
  b = median5(vb);
}

static int lastZ = 0;
int touchMin() { return S.pad[2] ? S.pad[2] * 10 : TOUCH_Z_MIN; }
int pressure() { return lastZ; }

static bool irqSeenLow = false;              // the pen pin (T_IRQ) has worked at least once

void touchProbe(bool &pen, int &z, int16_t &a, int16_t &b, bool &irqSeen) {
  pen = digitalRead(TOUCH_IRQ_PIN) == LOW;
  if (pen) irqSeenLow = true;
  readTouch(z, a, b);
  irqSeen = irqSeenLow;
}

bool touchRaw(int16_t &a, int16_t &b) {
  // The pressure reading decides; the pen pin (T_IRQ) is only shown in the diagnosis.
  // (A pen pin that flickers or is not wired can't block the touch this way.)
  if (digitalRead(TOUCH_IRQ_PIN) == LOW) irqSeenLow = true;
  int z;
  readTouch(z, a, b);
  lastZ = max(z, 0);
  if (z < touchMin()) return false;
  return a > 10 && a < 4085 && b > 10 && b < 4085;
}

bool setCalibration(const int16_t sx[3], const int16_t sy[3], const int16_t ra[3], const int16_t rb[3]) {
  // 3-point affine fit: screen = M * (a, b, 1)
  float a0 = ra[0], a1 = ra[1], a2 = ra[2], b0 = rb[0], b1 = rb[1], b2 = rb[2];
  float div = (a0 - a2) * (b1 - b2) - (a1 - a2) * (b0 - b2);
  if (fabsf(div) < 1000) return false;      // points too close / on a line
  auto fit = [&](float s0, float s1, float s2, float *c) {
    c[0] = ((s0 - s2) * (b1 - b2) - (s1 - s2) * (b0 - b2)) / div;
    c[1] = ((a0 - a2) * (s1 - s2) - (s0 - s2) * (a1 - a2)) / div;
    c[2] = (b0 * (a2 * s1 - a1 * s2) + b1 * (a0 * s2 - a2 * s0) + b2 * (a1 * s0 - a0 * s1)) / div;
  };
  fit(sx[0], sx[1], sx[2], &S.cal[0]);
  fit(sy[0], sy[1], sy[2], &S.cal[3]);
  S.calOk = 1;
  S.pad[0] = S.flip;                         // orientation the calibration was made in
  return true;
}

bool touched(int16_t &x, int16_t &y) {
  int16_t a, b;
  if (!touchRaw(a, b)) return false;
  if (!S.calOk) {                            // rough guess until calibrated
    x = map(b, 300, 3800, 0, TFT_W - 1);
    y = map(a, 300, 3800, 0, TFT_H - 1);
  } else {
    x = (int16_t)lroundf(S.cal[0] * a + S.cal[1] * b + S.cal[2]);
    y = (int16_t)lroundf(S.cal[3] * a + S.cal[4] * b + S.cal[5]);
    if (S.pad[0] != S.flip) { x = TFT_W - 1 - x; y = TFT_H - 1 - y; }   // turned since calibrating
  }
  x = constrain(x, 0, TFT_W - 1);
  y = constrain(y, 0, TFT_H - 1);
  return true;
}

}  // namespace Display
