#pragma once
#include "Arduino.h"
#define PI 3.14159265f
inline void pinMode(int, int) {}
namespace Strip { extern bool dma_, ready_, lost_; inline void begin() {} inline bool ready() { return ready_; } void show(const uint8_t *, uint16_t); inline void dark(uint16_t) {} inline bool dma() { return dma_; } inline bool lost() { bool l = lost_; lost_ = false; return l; } }
