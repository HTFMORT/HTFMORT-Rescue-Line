// Turn on the spot by an exact angle, closed loop on the IMU (for the Pi's line follower).
//   TURN <deg> [max%] [min%]     + = right (clockwise seen from above), e.g. TURN 90, TURN -180 70
// When it ends it sends EVT {"turn":"done"|"timeout"|"fail","want":..,"got":..}.
// STOP, ESTOP, DRIVE, ARM 0 and button A cancel it (EVT {"turn":"cancel"}).
#pragma once
#include <Arduino.h>

namespace Turn {
bool start(float deg, int maxPct, int minPct);   // false: no IMU or motors off
void cancel();
void update();       // every 10 ms
bool active();
}  // namespace Turn
