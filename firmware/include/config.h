// ============================================================================
//  HTFMORT - hardware configuration (STM32 SHIELD BOARD v1.0b on Nucleo-H753ZI)
//  Everything that depends on wiring lives here. Change values here, not in
//  the modules.
// ============================================================================
#pragma once
#include <Arduino.h>

#define FW_NAME    "HTFMORT-HWTEST"
#define FW_VERSION "0.1.0"

// ---------------------------------------------------------------- serial ---
// Pi link = USART2 on shield J8 (pin1 GND, pin2 PD6 RX, pin3 PD5 TX)
#define PI_UART_RX      PD6
#define PI_UART_TX      PD5
#define PI_BAUD         921600
// "Serial" = ST-LINK virtual COM port (USART3), for the PlatformIO monitor
#define DEBUG_BAUD      115200
#define PI_LINK_TIMEOUT_MS 1500   // LED_PI goes off after this long without a command

// ------------------------------------------------------------------- I2C ---
#define I2C1_SDA   PB9          // main bus: PCA9685, INA226 x2, EEPROM, IMU
#define I2C1_SCL   PB8
#define I2C1_HZ    400000
#define I2C2_SDA   PF0          // Yahboom only (its own 10k pull-ups to 5 V)
#define I2C2_SCL   PF1
#define I2C2_HZ    100000

#define ADDR_PCA9685   0x40
#define ADDR_INA_MOT   0x41     // U5, motor branch (J44), shunt R13
#define ADDR_INA_SRV   0x44     // U6, servo branch (J45), shunt R14
#define ADDR_EEPROM    0x50
#define ADDR_IMU       0x6A     // LSM6DSOX
#define ADDR_YAHBOOM   0x26
#define YB_WIRE        Wire2   // Yahboom bus: Wire = I2C1 (J40 "I2C SPARE"), Wire2 = I2C2 (J3)

// -------------------------------------------------------- Yahboom motors ---
// Channels are the M1..M4 sockets on the Yahboom board (1-based).
// Use the "raw channel" sliders on the web page to find out which is which,
// then set these 3 lines and the INVERT flags so forward = forward.
#define MOTOR_LEFT_CH        1
#define MOTOR_RIGHT_CH       2
#define PISTON_CH            4
#define MOTOR_LEFT_INVERT    false
#define MOTOR_RIGHT_INVERT   false
#define PISTON_INVERT        false   // + = extend

#define YB_PWM_MAX           3600    // Yahboom PWM full scale (100 % = this)
#define YB_MOTOR_TYPE        1       // written to the Yahboom when it comes online:
                                     // 1 = 520 motor with encoder (JGB3865-520R45-12): the tracks
                                     // count, the piston on M4 still moves (tested Dec 26, 2026).
                                     // 4 = motor without encoder: nothing counts. 0 = don't write.
#define YB_DEADZONE          0       // Yahboom dead zone, 0 = PWM sent exactly as commanded
#define TRACK_MIN_PCT        40      // tracks only: smallest real output while moving. Beats the
                                     // motor dead zone + track friction (spin turns need it).
                                     // 1 % asked -> 40 % sent, 100 % -> 100 %. Tune live: TRKMIN <0-90>
#define MOTOR_RAMP_PCT_PER_S 400     // soft start: 0 -> 100 % in 250 ms
#define DEADMAN_MS           400     // motors/piston stop if no command for this long
#define YB_REFRESH_MS        200     // re-send PWM even if unchanged
#define YB_ENCODER_MS        40      // encoder read period (tracks; the other two every 0.4 s)
#define YB_BOOT_MS           600     // wait after motor power appears before talking
#define MOT_POWER_MIN_MV     6000    // motor bus considered "on" above this (INA U5)

// --------------------------------------------------------- PCA9685 servos ---
#define PCA_OE_PIN       PE12    // LOW = outputs enabled
#define PCA_OSC_HZ       25000000UL  // internal oscillator (23-27 MHz). Tune if
                                     // pulses are off: measure 1500 us with a scope
#define SERVO_FREQ_HZ    50
#define NUM_SERVO_CH     16
#define SERVO_MAX_DEG_PER_S 240   // speed limit so servos don't slam (0 = off)

struct ServoCal {
  uint16_t usMin;   // pulse at 0 degrees
  uint16_t usMax;   // pulse at 180 degrees
  uint8_t  degMin;  // soft limit (mechanical stop of YOUR arm)
  uint8_t  degMax;
};
// Edit the limits once you know the safe range of each joint.
static const ServoCal SERVO_CAL[NUM_SERVO_CH] = {
  {500, 2500, 0, 180},   // CH0  free since Dec 28, 2026 (old shoulder)
  {500, 2500, 0, 180},   // CH1  shoulder (DS32xx 40 kg, 180 deg). Channels are set on the web page now
  {500, 2500, 0, 180},   // CH2  claw 2 / spare (ES08MA II)
  {500, 2500, 0, 180},   // CH3  camera tilt (ES08MA II)
  {500, 2500, 0, 180},   // CH4
  {500, 2500, 0, 180},   // CH5
  {500, 2500, 0, 180},   // CH6
  {500, 2500, 0, 180},   // CH7
  {500, 2500, 0, 180},   // CH8
  {500, 2500, 0, 180},   // CH9
  {500, 2500, 0, 180},   // CH10
  {500, 2500, 0, 180},   // CH11
  {500, 2500, 0, 180},   // CH12
  {500, 2500, 0, 180},   // CH13
  {500, 2500, 0, 180},   // CH14
  {500, 2500, 0, 180},   // CH15
};

// ------------------------------------------------------------- LED strip ---
#define LED_STRIP_PIN        PE15     // via 74AHCT125 -> J5 DIN
#define LED_COUNT_DEFAULT    120       // set to your real number (or LEDN cmd)
#define LED_COUNT_MAX        320
#define LED_CURRENT_LIMIT_MA 2500     // J5 JST is rated 3 A: never go above this
#define LED_MA_PER_CHANNEL   8.33f    // 20 W/m, 160 LED/m => 25 mA per LED at white
#define LED_FPS              30
#define LED_DEFAULT_BRIGHT   150       // 0..255

// ----------------------------------------------------------- status LEDs ---
// Active LOW. Order matters: index 0..5 is used by the SLED command.
#define NUM_SLED 6
static const uint32_t SLED_PINS[NUM_SLED]  = {PC9,  PC10, PC11,  PC12,   PD2,   PG2};
[[maybe_unused]] static const char* const SLED_NAMES[NUM_SLED] = {"RUN","PI", "LINE","VICT", "ERR", "BAT"};

// ----------------------------------------------------- relays / power ---
#define RELAY_MOTORS_PIN   PE8   // relay 1 -> J44 -> Yahboom   (active LOW)
#define RELAY_SERVOS_PIN   PE7   // relay 2 -> 6 V buck -> J45 -> PCA9685 V+
#define PSRC_PIN           PG3   // TPS2116 ST: HIGH = buck, LOW = USB-C
#define VBAT_PIN           PA3   // 100k / 27k divider
#define VBAT_DIVIDER       (127.0f / 27.0f)
#define ADC_VREF_MV        3300.0f
#define VBAT_LOW_MV        11100 // LED_BAT on
#define VBAT_CRIT_MV       10500 // LED_BAT blinks + beeps
#define SHUNT_MOHM         5     // R13 / R14 = 5 mOhm

// ----------------------------------------------------------- other I/O ---
#define BUZZER_PIN    PE10       // passive buzzer via AO3400
#define BUTTON_A_PIN  PC8        // START/STOP, active LOW
#define IMU_INT1_PIN  PC7
#define INA_ALERT_PIN PD11
#define NUM_DIP 4
static const uint32_t DIP_PINS[NUM_DIP] = {PA15, PB12, PB13, PC6};  // ON = LOW
