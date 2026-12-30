// The positions of the arm, the claws and the camera that he saves on the web page (Servos, Positions). The Raspberry Pi keeps them in
// its config.json and sends them with POSES whenever they differ from what the robot holds ("po" in the telemetry), so a change on the
// page is at once also the one of the touch screen and of the dances. Kept in the EEPROM: they are right without the Pi too.
// The angles in ui_config.h only count until a position has been saved on the page. Nothing here moves a servo.
#pragma once
#include <Arduino.h>

namespace Poses {
enum : uint8_t { ARM_UP, ARM_DOWN, CLAW_L_OPEN, CLAW_L_CLOSED, CLAW_R_OPEN, CLAW_R_CLOSED, CAM_LINE, COUNT };      // the order of the POSES command

void begin();                       // after Bus
void update();                      // now and then: asks the EEPROM again, if it did not answer at the start
int  deg(uint8_t i);                // 0..180
bool saved(uint8_t i);              // false = still the start value from ui_config.h
const char *set(const int16_t *v);  // all COUNT at once, -1 = not saved on the page. nullptr = kept, else why not
int  hash();                        // for the telemetry: a number that changes with the positions (server.py counts the same way)
}  // namespace Poses
