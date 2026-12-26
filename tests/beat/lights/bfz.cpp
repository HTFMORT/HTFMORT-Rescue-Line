#include "Arduino.h"
#include "beat.h"
#include "lights.h"
#include "leds.h"
#include "strip.h"
#include "face.h"
#include "show.h"
#include <vector>
#include <string>
uint32_t g_millis = 1000; static int maxMa = 0; static int over = 0;
namespace Strip { bool dma_ = true, ready_ = true, lost_ = false; void show(const uint8_t *p, uint16_t n) { int m = Leds::estimatedMa(); maxMa = max(maxMa, m); if (m > 2500) over++; } }
namespace Face { bool atWork() { return false; } } namespace Show { bool partyOn() { return false; } bool spinning() { return false; } }
int main(int c, char **v) { std::vector<std::string> L; char l[2000]; FILE *f = fopen(v[1], "r"); while (fgets(l, 2000, f)) { l[strcspn(l, "\r\n")] = 0; double t; int k; if (l[0] == 'L' && sscanf(l + 2, "%lf %n", &t, &k) == 1 && l[2 + k] == 'F' && strchr("MKV", l[3 + k])) L.push_back(l + 2 + k); }
  srand(7); Leds::begin(); Leds::setBrightness(255); long nan_ = 0, n = 0; for (long i = 0; i < 400000; i++) { std::string s = L[rand() % L.size()]; int r = rand() % 10;
    if (r < 4) { int a = rand() % s.size(), b = 1 + rand() % 12; s.erase(a, b); } else if (r < 6) for (int k = 0; k < 3; k++) s[rand() % s.size()] = 32 + rand() % 95; else if (r == 6) s += " " + std::to_string(rand() * 7919L); else if (r == 7) s = s.substr(0, 3) + "-99999999 2147483647 x 9e99 " + s.substr(3);
    if (s.size() < 3) continue; char z[400]; strncpy(z, s.c_str(), 399); z[399] = 0; if (strchr("MKV", z[1])) Beat::onLine(z[1], z + 2);
    if (i % 5000 == 0) Leds::setCount(1 + rand() % 320); g_millis += rand() % 40; Beat::update(); Leds::update(true); float q = Beat::pulse() + Beat::phase() + Lights::gain() + Beat::loud() + Beat::volume(); if (!(q == q) || fabsf(q) > 1e6) { nan_++; printf("pulse %g phase %g gain %g loud %g vol %g  after: %s\n", Beat::pulse(), Beat::phase(), Lights::gain(), Beat::loud(), Beat::volume(), s.c_str()); } n++; }
  printf("%ld damaged lines: no crash, %ld strange values, at most %d mA, over the limit %d times\n", n, nan_, maxMa, over); return nan_ || over; }
