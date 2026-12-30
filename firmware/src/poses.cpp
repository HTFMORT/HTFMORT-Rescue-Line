#include "poses.h"
#include "config.h"
#include "display.h"
#include "ui_config.h"

namespace Poses {

static const uint16_t EE_ADDR = 0x7B00;        // guard.cpp has 0x7C00 and 0x7E00, servomap.cpp 0x7D00, the screen settings 0x7F00
static const uint32_t MAGIC = 0x48545031;      // "HTP1"
struct Saved { uint32_t magic; int16_t v[COUNT]; uint16_t sum; };
static const uint8_t START[COUNT] = {SHOULDER_UP_DEG, SHOULDER_DOWN_DEG, CLAW_L_OPEN_DEG, CLAW_L_CLOSED_DEG, CLAW_R_OPEN_DEG, CLAW_R_CLOSED_DEG, CAM_TILT_DEG};
static int16_t P[COUNT] = {-1, -1, -1, -1, -1, -1, -1};
static bool asked = false;                     // the EEPROM has answered

static int hashOf(const int16_t *v) {
  long h = 7;
  for (uint8_t i = 0; i < COUNT; i++) h = (h * 31 + v[i] + 2) % 30000;
  return h + 1;
}
static bool sane(const int16_t *v) {
  for (uint8_t i = 0; i < COUNT; i++) if (v[i] < -1 || v[i] > 180) return false;
  return true;
}

static void load() {
  Saved t;
  if (!Display::eeRead(EE_ADDR, (uint8_t *)&t, sizeof t)) return;
  asked = true;
  if (t.magic == MAGIC && t.sum == hashOf(t.v) && sane(t.v)) memcpy(P, t.v, sizeof P);
}
void begin() { for (uint8_t i = 0; i < 3 && !asked; i++) load(); }
void update() {
  static uint32_t t = 0;
  if (asked || millis() - t < 2000) return;
  t = millis();
  load();
}

int deg(uint8_t i) { return i >= COUNT ? 90 : P[i] >= 0 ? P[i] : START[i]; }
bool saved(uint8_t i) { return i < COUNT && P[i] >= 0; }
int hash() { return hashOf(P); }

const char *set(const int16_t *v) {
  if (!sane(v)) return "POSES <arm up> <arm down> <claw L open> <closed> <claw R open> <closed> <camera on the line> (0..180, -1 = not saved)";
  if (asked && !memcmp(P, v, sizeof P)) return nullptr;              // nothing new: the EEPROM isn't written for nothing
  memcpy(P, v, sizeof P);                                            // they count from now on, also if the EEPROM doesn't answer
  asked = true;
  Saved s = {}, t;
  s.magic = MAGIC;
  memcpy(s.v, v, sizeof s.v);
  s.sum = hashOf(v);
  if (!Display::eeWrite(EE_ADDR, (const uint8_t *)&s, sizeof s) || !Display::eeRead(EE_ADDR, (uint8_t *)&t, sizeof t) || memcmp(&s, &t, sizeof s))
    return "IN_USE_BUT_NOT_SAVED (EEPROM)";
  return nullptr;
}
}  // namespace Poses
