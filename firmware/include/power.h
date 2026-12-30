// Relays, INA226 current sensors, battery voltage, 5 V source
#pragma once
#include <Arduino.h>

namespace Power {
struct Rail {
  bool present = false;   // INA226 answered on I2C
  int32_t mv = 0;         // bus voltage
  int32_t ma = 0;         // current (negative = IN/OUT swapped)
  uint32_t at = 0;        // millis() of the last good reading, 0 = none yet
};

void begin();
void update();                       // call every ~50 ms

void setRelay(uint8_t idx, bool on); // 1 = motors, 2 = servos
bool relay(uint8_t idx);
void setArmed(bool on);              // both relays

const Rail &motor();
const Rail &servo();
int32_t vbatMv();
bool onBuck();                       // false = shield running on USB-C
bool motorPowered();                 // relay 1 on and 12 V present after J44
bool servoPowered();                 // relay 2 on and 6 V present after J45
}  // namespace Power
