// Yahboom 4-channel encoder motor driver on I2C2 (address 0x26)
// Tracks + piston, open-loop PWM, soft ramp, dead-man stop.
#pragma once
#include <Arduino.h>

namespace Motors {
void begin();
void update();                          // call every 10 ms

void drive(int leftPct, int rightPct);  // -100..100, needs repeating (dead-man)
void piston(int pct);                   // -100..100, + = extend, needs repeating
void raw(uint8_t ch, int pct);          // ch 1..4, for finding the wiring
void stop();                            // everything to 0 immediately

bool online();                          // Yahboom answering
int  outputPct(uint8_t ch);             // current output of channel 1..4
int32_t encoder(uint8_t ch);            // total encoder count of channel 1..4
bool setType(uint8_t type);             // Yahboom motor type (1..5), applied now if online
bool setDeadzone(uint16_t dz);          // Yahboom dead zone, applied now if online
uint8_t type();
bool setTrackMin(int pct);              // tracks: lowest real output while moving (0..90 %)
int  trackMin();
}  // namespace Motors
