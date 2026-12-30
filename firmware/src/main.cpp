// ============================================================================
//  HTFMORT - hardware test firmware
//  Tests every output of the STM32 shield and talks to the Raspberry Pi.
//  Nothing moves on its own: motors, piston and servos only move on command,
//  and motors/piston stop by themselves 400 ms after the last command.
// ============================================================================
#include <Arduino.h>
#include "beat.h"
#include "bus.h"
#include "comms.h"
#include "config.h"
#include "guard.h"
#include "imu.h"
#include "leds.h"
#include "motors.h"
#include "poses.h"
#include "power.h"
#include "servomap.h"
#include "servos.h"
#include "display.h"
#include "show.h"
#include "stage.h"
#include "turn.h"
#include "ui.h"

static uint32_t t10 = 0, t20 = 0, t50 = 0;
static bool btnLast = false;
static uint8_t btnStable = 0;
static uint32_t lastI2cErr = 0, errUntil = 0;

static void automaticLeds() {
  uint32_t now = millis();
  // RUN: heartbeat
  Leds::sledAutoValue(0, (now % 1000) < 80);
  // PI: Pi link alive
  Leds::sledAutoValue(1, Comms::piAlive());
  // ERR: a core chip is missing, the servo or motor protection has fired, or I2C errors happened in the last 2 s
  uint32_t e = Bus::err1 + Bus::err2;
  if (e != lastI2cErr) { lastI2cErr = e; errUntil = now + 2000; }
  bool missing = !Servos::present() || !Power::motor().present || !Power::servo().present || !Imu::present();
  Leds::sledAutoValue(4, missing || Guard::tripped() || Guard::blind() || Guard::motorTripped() || Guard::motorBlind() || now < errUntil);
  // BAT: low battery (ignored when no battery is measured, e.g. on USB only)
  int32_t vb = Power::vbatMv();
  bool batLow = vb > 3000 && vb < VBAT_LOW_MV;
  bool batCrit = vb > 3000 && vb < VBAT_CRIT_MV;
  Leds::sledAutoValue(5, batCrit ? ((now / 250) % 2) : batLow);
}

static void inputs() {
  // DIP switches: tell the Pi at once when one flips (switch 1 = start/stop of the
  // competition run). Telemetry has them too, this is just faster.
  static uint8_t dipLast = 0xFF, dipCount = 0;
  uint8_t dip = 0;
  for (uint8_t i = 0; i < NUM_DIP; i++) if (digitalRead(DIP_PINS[i]) == LOW) dip |= 1 << i;
  if (dipLast == 0xFF) dipLast = dip;
  if (dip != dipLast) {
    if (++dipCount >= 2) {          // stable for 2 reads (~100 ms)
      char b[40];
      for (uint8_t i = 0; i < NUM_DIP; i++)
        if ((dip ^ dipLast) & (1 << i)) {
          snprintf(b, sizeof b, "{\"dip\":%u,\"v\":%u}", i + 1, (dip >> i) & 1);
          Comms::event(b);
        }
      dipLast = dip;
      dipCount = 0;
    }
  } else {
    dipCount = 0;
  }

  bool pressed = digitalRead(BUTTON_A_PIN) == LOW;
  if (pressed != btnLast) {
    if (++btnStable >= 2) {         // stable for 2 reads (~100 ms)
      btnLast = pressed;
      btnStable = 0;
      Comms::event(pressed ? "{\"btn\":\"A\",\"v\":1}" : "{\"btn\":\"A\",\"v\":0}");
      if (pressed && (Show::spinning() || Turn::active())) {   // button A also stops the 360s / a turn
        Show::stopSpin();
        Turn::cancel();
      } else if (pressed) Leds::beep(2400, 60);
    }
  } else {
    btnStable = 0;
  }
}

// The Yahboom keeps running the last speed it received. If it stops answering on I2C
// while a motor turns, it can't hear the stop any more and the robot keeps going.
// The only sure stop then is cutting the motor power (relay 1): press ARM again after.
static void motorWatchdog() {
  static bool wasOnline = false, wasMoving = false;
  bool online = Motors::online();
  if (wasOnline && !online && wasMoving && Power::relay(1)) {
    Show::stopSpin();
    Turn::cancel();
    Motors::stop();
    Power::setRelay(1, false);
    Leds::beep(700, 600);
    Serial.println(F("! motor driver stopped answering while driving: motor power cut"));
    Comms::event("{\"err\":\"motor driver lost while driving: motor power cut, press ARM\"}");
  }
  if (online) {
    wasMoving = false;
    for (uint8_t ch = 1; ch <= 4; ch++)
      if (Motors::outputPct(ch) != 0) wasMoving = true;
  }
  wasOnline = online;
}

// Everything the robot does each loop, except drawing the screen. Also called
// while the screen is busy (touch calibration), so motors, LEDs, buzzer,
// button and Pi link keep working even if the screen waits for a tap.
static void service() {
  Comms::poll();

  uint32_t now = millis();
  if (now - t10 >= 10) { t10 = now; Imu::update(); Turn::update(); Motors::update(); motorWatchdog(); }
  if (now - t20 >= 20) { t20 = now; Servos::update(); }
  if (now - t50 >= 50) { t50 = now; Power::update(); Guard::sample(); ServoMap::update(); Poses::update(); inputs(); automaticLeds(); }

  Guard::update();
  Beat::update();
  Stage::update();
  Show::update();
  Comms::service();
  // The strip is sent by DMA (strip.cpp), the processor goes on. Only the old way, if the DMA should
  // ever fail, blocks interrupts for ~30 us per LED: then it waits until no serial bytes are waiting.
  Leds::update(!PiSerial.available() && !Serial.available());
}

static void background() { service(); }

void setup() {
  Comms::begin();
  Bus::begin();
  Leds::begin();          // status LEDs off, strip off
  Power::begin();         // relays OFF, INA226 setup
  Servos::begin();        // PCA9685 at 50 Hz, all channels relaxed
  ServoMap::begin();      // which servo is on which channel, from the EEPROM
  Poses::begin();         // positions saved on the web page, from the EEPROM
  Guard::begin();         // servo protection: threshold and shoulder limits from the EEPROM
  Motors::begin();

  pinMode(BUTTON_A_PIN, INPUT_PULLUP);
  for (uint8_t i = 0; i < NUM_DIP; i++) pinMode(DIP_PINS[i], INPUT_PULLUP);

  Leds::sledSet(0, true);  // RUN on during IMU calibration
  Leds::update(false);
  Imu::begin();            // ~1 s gyro calibration, keep the robot still
  Leds::sledAuto(0);

  Show::begin();
  Display::begin();        // screen + touch + settings from the EEPROM
  Ui::begin(background);   // first start: asks to calibrate the touch

  Leds::beep(1800, 80);
  delay(120);
  Leds::beep(2600, 120);

  Serial.println();
  Serial.println(F("==== " FW_NAME " " FW_VERSION " ===="));
  Serial.print(F("PCA9685 ")); Serial.println(Servos::present() ? F("ok") : F("MISSING"));
  Serial.print(F("INA226 motors ")); Serial.println(Power::motor().present ? F("ok") : F("MISSING"));
  Serial.print(F("INA226 servos ")); Serial.println(Power::servo().present ? F("ok") : F("MISSING"));
  Serial.print(F("IMU ")); Serial.println(Imu::present() ? F("ok") : F("MISSING"));
  Serial.println(F("Relays are OFF. Type HELP for commands, ARM 1 to power the actuators."));
}

void loop() {
  service();
  Ui::loop();
}
