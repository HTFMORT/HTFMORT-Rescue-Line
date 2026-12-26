#include "bus.h"
#include "config.h"

TwoWire Wire2(I2C2_SDA, I2C2_SCL);

namespace Bus {
uint32_t err1 = 0;
uint32_t err2 = 0;
uint32_t recov1 = 0;
uint32_t recov2 = 0;

// The Yahboom drives the motors, so its I2C wires carry motor noise. When it shares
// I2C1 with the IMU, servo driver and current sensors, run that bus at 100 kHz:
// slower edges, more margin against noise on long jumper wires.
static const uint32_t I2C1_WITH_YAHBOOM_HZ = 100000;
static uint32_t hz1() { return (&YB_WIRE == &Wire) ? I2C1_WITH_YAHBOOM_HZ : I2C1_HZ; }

// STM32 internal pull-up (~40 k to 3.3 V) on an I2C pin. The framework sets I2C pins
// without pull, so this has to be done again after every Wire.begin().
static void pullUp(uint32_t pin) {
  PinName pn = digitalPinToPinName(pin);
  LL_GPIO_SetPinPull(get_GPIO_Port(STM_PORT(pn)), STM_LL_GPIO_PIN(pn), LL_GPIO_PULL_UP);
}

// I2C2 (Yahboom bus): the internal pull-ups keep SDA/SCL high when the Yahboom is
// unpowered (relay off) and add a little to the Yahboom's own pull-ups. They are weak:
// with nothing else on the bus they are too slow for 100 kHz, external 4.7 k are better.
static void i2c2PullUps() {
  pullUp(I2C2_SDA);
  pullUp(I2C2_SCL);
}

static uint8_t streak1 = 0, streak2 = 0;          // errors in a row on each bus
static uint32_t lastRecov1 = 0, lastRecov2 = 0;

// A glitch can leave a chip holding SDA low in the middle of a byte: the whole bus
// is then dead until a power cycle. Clocking SCL until the chip lets go of SDA,
// then sending a STOP, frees it without one.
static void unstick(uint32_t sda, uint32_t scl) {
  pinMode(sda, INPUT_PULLUP);
  pinMode(scl, OUTPUT_OPEN_DRAIN);
  pullUp(scl);                                     // released SCL must still go high
  digitalWrite(scl, HIGH);
  delayMicroseconds(10);
  for (uint8_t i = 0; i < 18 && digitalRead(sda) == LOW; i++) {
    digitalWrite(scl, LOW);
    delayMicroseconds(10);
    digitalWrite(scl, HIGH);
    delayMicroseconds(10);
  }
  pinMode(sda, OUTPUT_OPEN_DRAIN);                 // STOP: SDA low -> high while SCL is high
  pullUp(sda);
  digitalWrite(sda, LOW);
  delayMicroseconds(10);
  digitalWrite(scl, HIGH);
  delayMicroseconds(10);
  digitalWrite(sda, HIGH);
  delayMicroseconds(10);
  pinMode(sda, INPUT);
  pinMode(scl, INPUT);
}

void recover(TwoWire &w) {
  bool one = (&w != &Wire2);
  w.end();                                         // also resets the STM32's I2C block
  if (one) unstick(I2C1_SDA, I2C1_SCL);
  else unstick(I2C2_SDA, I2C2_SCL);
  if (one) { Wire.setSDA(I2C1_SDA); Wire.setSCL(I2C1_SCL); }
  w.begin();
  w.setClock(one ? hz1() : I2C2_HZ);
  if (!one) i2c2PullUps();
  if (one) recov1++; else recov2++;
}

static void countErr(TwoWire &w) {
  bool one = (&w != &Wire2);
  if (one) err1++; else err2++;
  uint8_t &st = one ? streak1 : streak2;
  uint32_t &last = one ? lastRecov1 : lastRecov2;
  // 3 failures in a row with nothing working in between = the bus is stuck
  if (++st >= 3 && millis() - last > 300) {
    st = 0;
    last = millis();
    recover(w);
  }
}

static inline void good(TwoWire &w) {
  if (&w != &Wire2) streak1 = 0; else streak2 = 0;
}

void begin() {
  Wire.setSDA(I2C1_SDA);
  Wire.setSCL(I2C1_SCL);
  Wire.begin();
  Wire.setClock(hz1());
  Wire2.begin();
  Wire2.setClock(I2C2_HZ);
  i2c2PullUps();
}

bool probe(TwoWire &w, uint8_t addr) {
  w.beginTransmission(addr);
  return w.endTransmission() == 0;
}

bool write(TwoWire &w, uint8_t addr, uint8_t reg, const uint8_t *data, size_t n) {
  w.beginTransmission(addr);
  w.write(reg);
  for (size_t i = 0; i < n; i++) w.write(data[i]);
  if (w.endTransmission() != 0) { countErr(w); return false; }
  good(w);
  return true;
}

bool write8(TwoWire &w, uint8_t addr, uint8_t reg, uint8_t v) {
  return write(w, addr, reg, &v, 1);
}

bool write16be(TwoWire &w, uint8_t addr, uint8_t reg, uint16_t v) {
  uint8_t b[2] = {uint8_t(v >> 8), uint8_t(v & 0xFF)};
  return write(w, addr, reg, b, 2);
}

bool read(TwoWire &w, uint8_t addr, uint8_t reg, uint8_t *data, size_t n) {
  w.beginTransmission(addr);
  w.write(reg);
  if (w.endTransmission(false) != 0) { countErr(w); return false; }
  if (w.requestFrom(addr, (uint8_t)n) != n) { countErr(w); return false; }
  for (size_t i = 0; i < n; i++) data[i] = w.read();
  good(w);
  return true;
}

bool read16be(TwoWire &w, uint8_t addr, uint8_t reg, uint16_t &v) {
  uint8_t b[2];
  if (!read(w, addr, reg, b, 2)) return false;
  v = (uint16_t(b[0]) << 8) | b[1];
  return true;
}
}  // namespace Bus
