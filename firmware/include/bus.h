// I2C helpers for both buses (I2C1 = Wire, I2C2 = Wire2 for the Yahboom)
#pragma once
#include <Arduino.h>
#include <Wire.h>

extern TwoWire Wire2;

namespace Bus {
void begin();
bool probe(TwoWire &w, uint8_t addr);
bool write(TwoWire &w, uint8_t addr, uint8_t reg, const uint8_t *data, size_t n);
bool write8(TwoWire &w, uint8_t addr, uint8_t reg, uint8_t v);
bool write16be(TwoWire &w, uint8_t addr, uint8_t reg, uint16_t v);
bool read(TwoWire &w, uint8_t addr, uint8_t reg, uint8_t *data, size_t n);
bool read16be(TwoWire &w, uint8_t addr, uint8_t reg, uint16_t &v);

extern uint32_t err1;   // error counters, shown in telemetry
extern uint32_t err2;
extern uint32_t recov1; // how often a stuck bus was freed (unstick + restart)
extern uint32_t recov2;
void recover(TwoWire &w);   // free a stuck bus: 9+ SCL clocks, STOP, restart the I2C block
}  // namespace Bus
