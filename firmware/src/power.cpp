#include "power.h"
#include "bus.h"
#include "config.h"

namespace Power {

static Rail railMot, railSrv;
static bool relayOn[3] = {false, false, false};
static float vbatF = 0;

// INA226 registers
static const uint8_t INA_CONFIG = 0x00, INA_SHUNT = 0x01, INA_BUS = 0x02, INA_MFG = 0xFE;
// AVG=16, VBUSCT=1.1 ms, VSHCT=1.1 ms, continuous shunt+bus
static const uint16_t INA_CFG_VALUE = 0x4527;

static bool inaInit(uint8_t addr) {
  uint16_t id = 0;
  if (!Bus::read16be(Wire, addr, INA_MFG, id) || id != 0x5449) return false;
  return Bus::write16be(Wire, addr, INA_CONFIG, INA_CFG_VALUE);
}

static void inaRead(uint8_t addr, Rail &r) {
  if (!r.present) return;
  uint16_t sh = 0, bus = 0;
  if (!Bus::read16be(Wire, addr, INA_SHUNT, sh) || !Bus::read16be(Wire, addr, INA_BUS, bus)) return;
  r.mv = (int32_t(bus) * 5) / 4;                          // 1.25 mV / LSB
  r.ma = (int32_t(int16_t(sh)) * 25) / (10 * SHUNT_MOHM); // 2.5 uV / LSB / R
  r.at = millis() | 1;
}

static void relayWrite(uint8_t idx) {
  uint32_t pin = (idx == 1) ? RELAY_MOTORS_PIN : RELAY_SERVOS_PIN;
  digitalWrite(pin, relayOn[idx] ? LOW : HIGH);           // active LOW
}

void begin() {
  // relays: drive HIGH (= off) before switching the pin to output
  digitalWrite(RELAY_MOTORS_PIN, HIGH);
  digitalWrite(RELAY_SERVOS_PIN, HIGH);
  pinMode(RELAY_MOTORS_PIN, OUTPUT);
  pinMode(RELAY_SERVOS_PIN, OUTPUT);

  pinMode(PSRC_PIN, INPUT);
  analogReadResolution(12);

  railMot.present = inaInit(ADDR_INA_MOT);
  railSrv.present = inaInit(ADDR_INA_SRV);
  vbatF = analogRead(VBAT_PIN) * ADC_VREF_MV / 4095.0f * VBAT_DIVIDER;
}

void update() {
  inaRead(ADDR_INA_MOT, railMot);
  inaRead(ADDR_INA_SRV, railSrv);
  float v = analogRead(VBAT_PIN) * ADC_VREF_MV / 4095.0f * VBAT_DIVIDER;
  vbatF += 0.2f * (v - vbatF);
  // retry a missing sensor now and then (e.g. loose JST)
  static uint32_t lastRetry = 0;
  if (millis() - lastRetry > 3000) {
    lastRetry = millis();
    if (!railMot.present) railMot.present = inaInit(ADDR_INA_MOT);
    if (!railSrv.present) railSrv.present = inaInit(ADDR_INA_SRV);
  }
}

void setRelay(uint8_t idx, bool on) {
  if (idx < 1 || idx > 2) return;
  relayOn[idx] = on;
  relayWrite(idx);
}
bool relay(uint8_t idx) { return (idx >= 1 && idx <= 2) ? relayOn[idx] : false; }
void setArmed(bool on) { setRelay(1, on); setRelay(2, on); }

const Rail &motor() { return railMot; }
const Rail &servo() { return railSrv; }
int32_t vbatMv() { return (int32_t)vbatF; }
bool onBuck() { return digitalRead(PSRC_PIN) == HIGH; }

bool motorPowered() {
  if (!relayOn[1]) return false;
  return railMot.present ? railMot.mv > MOT_POWER_MIN_MV : true;
}
bool servoPowered() {
  if (!relayOn[2]) return false;
  return railSrv.present ? railSrv.mv > 4000 : true;
}
}  // namespace Power
