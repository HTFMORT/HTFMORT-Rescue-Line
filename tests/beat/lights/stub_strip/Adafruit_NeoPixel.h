#pragma once
#include "Arduino.h"
#define NEO_GRB 0
#define NEO_KHZ800 0
extern int oldShows; extern std::vector<uint8_t> oldPx;
struct Adafruit_NeoPixel { int n; Adafruit_NeoPixel(int k, int, int) : n(k) {} void begin() {} int numPixels() { return n; } void updateLength(int k) { n = k; } void setPixelColor(int i, uint8_t r, uint8_t g, uint8_t b) { if ((int)oldPx.size() < n * 3) oldPx.resize(n * 3); oldPx[i * 3] = r; oldPx[i * 3 + 1] = g; oldPx[i * 3 + 2] = b; } void show() { oldShows++; } };
