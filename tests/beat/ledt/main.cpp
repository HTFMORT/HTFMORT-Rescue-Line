#include <vector>
std::vector<unsigned char> px; int shows = 0;
#include "Arduino.h"
#include "leds.h"
#include "beat.h"
#include "face.h"
#include "show.h"
#include <string>
uint32_t g_millis = 1000; static bool work = false, party = false;
namespace Face { bool atWork() { return work; } } namespace Show { bool partyOn() { return party; } bool spinning() { return false; } }
int main(int c, char **v) { setvbuf(stdout, 0, _IONBF, 0); px.assign(360, 0);
  FILE *f = fopen(v[1], "r"), *o = fopen(v[2], "wb"); char l[200]; std::vector<std::pair<long, std::string>> S; while (fgets(l, 200, f)) { long t; int k; sscanf(l, "%ld %n", &t, &k); l[strcspn(l, "\n")] = 0; S.push_back({t, l + k}); }
  Leds::begin(); Leds::setMode(Leds::SOLID); Leds::setColor(255, 255, 255); Leds::setBrightness(255); size_t at = 0; int maxMa = 0, minMa = 9999; long end = S.back().first; int bad = 0;
  uint32_t s0 = g_millis; for (long t = 0; t < end; t++) { g_millis = s0 + t; while (at < S.size() && S[at].first <= t) { char z[90]; strcpy(z, S[at].second.c_str()); if (z[0] == 'F') Beat::onLine(z[1], z + 2); at++; }
    Beat::update(); if (t == 4000) work = true; if (t == 4200) work = false; if (t == 4400) party = true; if (t == 4600) party = false; int w = shows; Leds::update(true);
    if (Leds::beat()) { maxMa = max(maxMa, (int)Leds::estimatedMa()); if (t > 500) minMa = min(minMa, (int)Leds::estimatedMa()); }
    if ((t > 4050 && t < 4200 || t > 4450 && t < 4600) && (Leds::beat() || px[0] != px[1] || px[1] != px[2])) bad++;
    if (Leds::mode() != Leds::SOLID || Leds::color() != 0xFFFFFF) bad++;
    if (shows != w) fwrite(px.data(), 1, px.size(), o); }
  fclose(o); int off = Leds::beat(); for (int i = 0; i < 1500; i++) { g_millis++; Beat::update(); Leds::update(true); }
  printf("%s %s mA %d..%d, run and party keep their own light: %s, afterwards white again: %s\n", v[1], S[1].second.substr(0, 4).c_str(), minMa, maxMa, bad ? "FAIL" : "ok", !Leds::beat() && px[0] == px[1] && px[1] == px[2] && px[0] > 100 ? "ok" : "FAIL"); return 0; }
