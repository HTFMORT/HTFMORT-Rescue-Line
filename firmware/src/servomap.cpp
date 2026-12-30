#include "servomap.h"
#include "config.h"
#include "display.h"
#include "guard.h"
#include "power.h"
#include "servos.h"
#include "ui_config.h"

namespace ServoMap {

static const uint16_t EE_ADDR = 0x7D00;        // guard.cpp has 0x7E00, the screen settings 0x7F00
static const uint32_t MAGIC = 0x48544D31;      // "HTM1"
struct Saved { uint32_t magic; uint8_t ch[COUNT]; uint8_t sum, pad[3]; };
static uint8_t C[COUNT] = {SV_SHOULDER_CH, SV_CLAW_L_CH, SV_CLAW_R_CH, SV_CAM_TILT_CH};
static int st = 0;

static uint8_t sumOf(const Saved &s) {
  uint8_t c = 0xA5;
  for (uint8_t v : s.ch) c = (c << 1 | c >> 7) ^ v;
  return c;
}
static bool sane(const uint8_t *c) {           // inside 0..15 and no channel twice
  for (uint8_t i = 0; i < COUNT; i++) {
    if (c[i] >= NUM_SERVO_CH) return false;
    for (uint8_t k = 0; k < i; k++) if (c[k] == c[i]) return false;
  }
  return true;
}

static void load() {
  Saved t;
  if (!Display::eeRead(EE_ADDR, (uint8_t *)&t, sizeof t)) return;
  if (t.magic != MAGIC) st = 1;                                      // nobody has saved channels yet
  else if (t.sum == sumOf(t) && sane(t.ch)) { memcpy(C, t.ch, sizeof C); st = 2; }
  else return;                                                       // damaged: not known, until they are saved again
  Guard::remap();
}

void begin() {
  const uint8_t d[COUNT] = {SV_SHOULDER_CH, SV_CLAW_L_CH, SV_CLAW_R_CH, SV_CAM_TILT_CH};
  memcpy(C, d, sizeof C);
  st = 0;
  for (uint8_t i = 0; i < 3 && !st; i++) load();
}

void update() {
  static uint32_t t = 0;
  if (st || millis() - t < 2000) return;
  t = millis();
  load();
}

uint8_t ch(uint8_t servo) { return C[servo < COUNT ? servo : 0]; }
int state() { return st; }

const char *set(const uint8_t *c) {
  if (!sane(c)) return "CHANNELS 0..15, every servo another one";
  if (Power::relay(2)) return "SERVO_POWER_IS_ON";                   // nobody should pull plugs then, and no servo may jump
  if (Servos::present() && !Servos::relaxAll()) return "THE_SERVO_DRIVER_DOES_NOT_ANSWER";    // else the old channel would keep its signal
  Saved s = {}, t;
  s.magic = MAGIC;
  memcpy(s.ch, c, sizeof s.ch);
  s.sum = sumOf(s);
  if (!Display::eeWrite(EE_ADDR, (const uint8_t *)&s, sizeof s) || !Display::eeRead(EE_ADDR, (uint8_t *)&t, sizeof t) || memcmp(&s, &t, sizeof s))
    return "NOT_SAVED (EEPROM)";
  memcpy(C, c, sizeof C);
  st = 2;
  Guard::remap();                                                    // the limits of the shoulder go with the shoulder
  return nullptr;
}
}  // namespace ServoMap
