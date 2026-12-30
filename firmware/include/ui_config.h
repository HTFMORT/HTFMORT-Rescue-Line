// Touch screen + party/slot settings. Pins follow the shield (CN7 group).
#pragma once
#include <Arduino.h>

#define PAD_TURN_PCT       70      // drive pad: power for turning on the spot (web page: Turn power)
#define UI_VERSION        "1.0.0"

// ---------------------------------------------------------------- display ---
// 2.8" ILI9341 320x240 + XPT2046 touch, both on SPI1 (PA5 SCK, PB5 MOSI, PA6 MISO)
#define TFT_CS_PIN        PA4
#define TFT_DC_PIN        PD14
#define TFT_RST_PIN       PD15
#define TFT_BL_PIN        PB4      // backlight (PWM)
#define TOUCH_CS_PIN      PF3
#define TOUCH_IRQ_PIN     PB15     // LOW while touched (INPUT_PULLUP)
#define TFT_SPI_HZ        40000000 // write clock (the SPI picks the nearest lower)
#define TOUCH_SPI_HZ      2000000  // XPT2046 max ~2.5 MHz
#define TFT_W             320
#define TFT_H             240
#define TOUCH_Z_MIN       300      // pressure threshold (raw), start value: Tools > Screen > Touch pressure wins

// settings are kept in the 24LC256 EEPROM (I2C1, ADDR_EEPROM) at this address
#define SETTINGS_EE_ADDR  0x7F00

// ---------------------------------------------------------------- servos ---
// Start values. Channels and positions saved on the web page win: servomap.h, poses.h
// (same numbers as the web page "Arm & collect" card).
#define SV_SHOULDER_CH    1        // start values: channels saved on the web page win (servomap.h)
#define SV_CLAW_L_CH      7
#define SV_CLAW_R_CH      4
#define SV_CAM_TILT_CH    3
#define SHOULDER_UP_DEG   103      // carry
#define SHOULDER_DOWN_DEG 164      // pick
#define CLAW_L_OPEN_DEG   174
#define CLAW_L_CLOSED_DEG 83
#define CLAW_R_OPEN_DEG   60
#define CLAW_R_CLOSED_DEG 130
#define CAM_TILT_DEG      35

// ------------------------------------------------------------ party/slot ---
#define SPIN_TIMEOUT_MS   9000     // safety: one 360 never lasts longer than this
#define SPIN_PAUSE_MS     700      // between two 360s
#define PARTY_AFTER_WIN_MS 12000   // lights + music keep going this long after the spins
