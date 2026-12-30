// Servo protection: watches the current of the servo rail (INA226 0x44). High for about 1 s = something pushes
// against an obstacle: all servos get relaxed, before one burns. Also keeps the min / max angle of every servo.
// The same for the motor rail (INA226 0x41: both tracks and the piston together): too high for 1 s = motors stop, relay 1
// off, ARM starts again. That limit is OFF until somebody sets one.
// Everything is kept in the EEPROM, changed with GUARD, SVLIM and SHLIM (comms.cpp) or on the web page (Workshop).
#pragma once
#include <Arduino.h>

#define GUARD_HOLD_MS     1000    // so long the current must stay above the threshold
#define GUARD_LIMIT_MA    2500    // threshold until another one is saved. A GUESS: one 40 kg servo that is blocked
                                  // draws 3.1 A at 5 V and 3.9 A at 6.8 V (seller's data). Pick it from the log.
#define GUARD_LIMIT_MIN   500
#define GUARD_LIMIT_MAX   10000
#define GUARD_RELAXED_MA  500     // relaxed servos draw almost nothing. Still more than this after 1 s: relay 2 off
#define GUARD_MOT_MIN     1000    // motor limit: 0 = off, else 1 to 15 A (the sensor ends at 16.4 A)
#define GUARD_MOT_MAX     15000

namespace Guard {
void begin();                     // after Bus and Servos
void sample();                    // right after Power::update()
void update();                    // every loop: the beeps

bool tripped();                   // servos relaxed, they take no commands until reset() or ARM
bool powerCut();                  // ... and relay 2 was switched off, because relaxing did not help
bool blind();                     // servo power is on, but the current can't be measured: NO protection
void reset();                     // servos take commands again (nothing moves by itself: they stay limp)
uint32_t trips();                 // how often since the start
int tripMa();                     // current and threshold of the last time
int tripLimit();
int tripAngle(uint8_t ch);        // where a servo was then, -1 = it was off

int limitMa();
bool setLimit(long ma);           // false = out of range or not saved
int servoMin(uint8_t servo);      // servo = ServoMap::SHOULDER, CLAW_L, CLAW_R, CAM_TILT
int servoMax(uint8_t servo);
bool servoSet(uint8_t servo);     // false = nobody has measured them yet: 0..180
bool setServo(uint8_t servo, long lo, long hi);
bool clearServo(uint8_t servo);
inline int shoulderMin() { return servoMin(0); }
inline int shoulderMax() { return servoMax(0); }
inline bool shoulderSet() { return servoSet(0); }
inline bool setShoulder(long lo, long hi) { return setServo(0, lo, hi); }
inline bool clearShoulder() { return clearServo(0); }
void remap();                     // the channels have changed (servomap.cpp): the limits move with their servo
void zeroPeaks();                 // start again with "highest"

bool motorTripped();              // motor power cut because of the current, until relay 1 is switched on again (ARM)
bool motorBlind();                // a motor limit is set, but the current can't be measured
uint32_t motorTrips();
int motorTripMa();
int motorTripLimit();
int motorLimitMa();               // 0 = off
bool setMotorLimit(long ma);
void zeroMotorPeaks();

size_t json(char *out, size_t n, bool samples);   // for the telemetry; samples = hand over the readings since the last time
size_t motorJson(char *out, size_t n);
size_t limitsJson(char *out, size_t n);           // [[min,max,set], ...] of the 4 servos
}  // namespace Guard
