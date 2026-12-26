// LSM6DSOX on the shield (I2C1, 0x6A): accel + gyro, simple yaw integration
#pragma once
#include <Arduino.h>

namespace Imu {
bool begin();          // includes ~1 s gyro calibration: keep the robot still
void update();         // call every 10 ms
bool present();
void zero();           // yaw = 0 and re-calibrate the gyro bias (robot still!)

float yaw();           // deg, integrated gyro Z (drifts slowly)
float pitch();         // deg, from the accelerometer
float roll();
float gz();            // deg/s
float accelG(uint8_t axis);  // 0=x 1=y 2=z
}  // namespace Imu
