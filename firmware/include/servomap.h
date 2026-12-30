// Which socket (channel) of the PCA9685 each servo is plugged into. Changed on the web page (Servos, Channels) or with
// SVCH, kept in the EEPROM. The numbers in ui_config.h only count until somebody has saved others.
#pragma once
#include <Arduino.h>

namespace ServoMap {
enum : uint8_t { SHOULDER, CLAW_L, CLAW_R, CAM_TILT, COUNT };

void begin();                     // after Bus, before Guard
void update();                    // now and then: asks the EEPROM again, if it did not answer at the start
uint8_t ch(uint8_t servo);        // channel 0..15
int  state();                     // 0 = the EEPROM can't be read: not known, 1 = start values, 2 = saved ones
const char *set(const uint8_t *c);   // all COUNT channels at once. nullptr = saved and in use, else why not (nothing changed then)
}  // namespace ServoMap
