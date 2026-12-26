// PCA9685 16-channel servo driver on I2C1 (address 0x40), OE on PE12
#pragma once
#include <Arduino.h>

namespace Servos {
bool begin();
void update();                       // call every 20 ms (speed limit)
bool present();

bool setAngle(uint8_t ch, float deg); // clamped to the soft limits in config.h
bool setMicros(uint8_t ch, uint16_t us);
void relax(uint8_t ch);               // no pulse: servo goes limp
void relaxAll();
int  angle(uint8_t ch);               // -1 = relaxed
}  // namespace Servos
