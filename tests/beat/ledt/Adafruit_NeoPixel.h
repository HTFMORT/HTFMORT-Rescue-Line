#pragma once
#include "Arduino.h"
#define PI 3.14159265f
inline void pinMode(int, int) {}
#include <cstdint>
#include <vector>
#define NEO_GRB 0
#define NEO_KHZ800 0
extern std::vector<uint8_t> px; extern int shows;
struct Adafruit_NeoPixel { Adafruit_NeoPixel(int n, int, int) { px.assign(n * 3, 0); } void begin() {} void clear() { for (auto &v : px) v = 0; } void show() { shows++; } void updateLength(int n) { px.assign(n * 3, 0); }
  void setPixelColor(int i, uint8_t r, uint8_t g, uint8_t b) { px[i * 3] = r; px[i * 3 + 1] = g; px[i * 3 + 2] = b; } };
