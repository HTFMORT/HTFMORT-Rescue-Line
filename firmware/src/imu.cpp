#include "imu.h"
#include "bus.h"
#include "config.h"

namespace Imu {

static const uint8_t WHO_AM_I = 0x0F, CTRL1_XL = 0x10, CTRL2_G = 0x11, CTRL3_C = 0x12,
                     OUTX_L_G = 0x22;
static const float G_DPS_PER_LSB = 0.0175f;   // 500 dps full scale
static const float A_G_PER_LSB = 0.000122f;   // 4 g full scale

static bool ok = false;
static float bias[3] = {0, 0, 0};
static float g[3] = {0, 0, 0}, a[3] = {0, 0, 1};
static float yawDeg = 0;
static uint32_t lastUs = 0;

static bool readRaw(int16_t gr[3], int16_t ar[3]) {
  uint8_t b[12];
  if (!Bus::read(Wire, ADDR_IMU, OUTX_L_G, b, 12)) return false;
  for (int i = 0; i < 3; i++) {
    gr[i] = (int16_t)(b[i * 2] | (b[i * 2 + 1] << 8));
    ar[i] = (int16_t)(b[6 + i * 2] | (b[6 + i * 2 + 1] << 8));
  }
  return true;
}

static void calibrate() {
  float s[3] = {0, 0, 0};
  int nOk = 0;
  for (int k = 0; k < 100; k++) {
    int16_t gr[3], ar[3];
    if (readRaw(gr, ar)) {
      for (int i = 0; i < 3; i++) s[i] += gr[i] * G_DPS_PER_LSB;
      nOk++;
    }
    delay(10);
  }
  if (nOk > 0) for (int i = 0; i < 3; i++) bias[i] = s[i] / nOk;
}

bool begin() {
  uint8_t id = 0;
  if (!Bus::read(Wire, ADDR_IMU, WHO_AM_I, &id, 1) || id != 0x6C) { ok = false; return false; }
  Bus::write8(Wire, ADDR_IMU, CTRL3_C, 0x01);   // software reset
  delay(20);
  ok = Bus::write8(Wire, ADDR_IMU, CTRL3_C, 0x44);   // BDU + auto-increment
  ok &= Bus::write8(Wire, ADDR_IMU, CTRL1_XL, 0x48); // accel 104 Hz, +-4 g
  ok &= Bus::write8(Wire, ADDR_IMU, CTRL2_G, 0x44);  // gyro 104 Hz, 500 dps
  delay(100);
  if (ok) calibrate();
  lastUs = micros();
  return ok;
}

void update() {
  if (!ok) return;
  int16_t gr[3], ar[3];
  if (!readRaw(gr, ar)) return;
  uint32_t now = micros();
  float dt = (now - lastUs) * 1e-6f;
  lastUs = now;
  for (int i = 0; i < 3; i++) {
    g[i] = gr[i] * G_DPS_PER_LSB - bias[i];
    a[i] = ar[i] * A_G_PER_LSB;
  }
  if (dt > 0 && dt < 0.2f && fabsf(g[2]) > 0.15f) yawDeg += g[2] * dt;  // small dead band vs drift
  if (yawDeg > 180) yawDeg -= 360;
  if (yawDeg < -180) yawDeg += 360;
}

bool present() { return ok; }
void zero() { if (ok) { calibrate(); yawDeg = 0; } }
float yaw() { return yawDeg; }
float pitch() { return atan2f(-a[0], sqrtf(a[1] * a[1] + a[2] * a[2])) * 57.2958f; }
float roll() { return atan2f(a[1], a[2]) * 57.2958f; }
float gz() { return g[2]; }
float accelG(uint8_t axis) { return axis < 3 ? a[axis] : 0; }
}  // namespace Imu
