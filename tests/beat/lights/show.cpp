// the light show without the robot. show.exe <script> <out.rgb> <leds> <brightness> [effect -1 = the real show] [volume 0..100, else as in the script]
#include "Arduino.h"
#include "strip.h"
#include "leds.h"
#include "lights.h"
#include "beat.h"
#include "face.h"
#include "show.h"
#include <string>
#include <vector>
uint32_t g_millis = 1000; static bool work = false, party = false; static std::vector<uint8_t> px; static int shows = 0;
namespace Strip { bool dma_ = true, ready_ = true, lost_ = false; void show(const uint8_t *p, uint16_t n) { px.assign(p, p + n * 3); shows++; } }
namespace Face { bool atWork() { return work; } } namespace Show { bool partyOn() { return party; } bool spinning() { return false; } }
struct L { long t; std::string s; }; struct B { double t; int no, st; };
int main(int c, char **v) {
  std::vector<L> S; std::vector<B> beats; char l[2000]; FILE *f = fopen(v[1], "r"), *o = fopen(v[2], "wb"); int n = atoi(v[3]), force = c > 5 ? atoi(v[5]) : -1, vol = c > 6 ? atoi(v[6]) : -1; long end = 0;
  while (fgets(l, 2000, f)) { l[strcspn(l, "\r\n")] = 0; if (l[0] == 'B') { B b; sscanf(l + 2, "%lf %d %d", &b.t, &b.no, &b.st); beats.push_back(b); } else { double t; int k; sscanf(l + 2, "%lf %n", &t, &k); std::string q = l + 2 + k; if (q[0] == 'F' && strchr("MKV", q[1])) { if (q[1] == 'M' && vol >= 0) { q = q.substr(0, q.rfind(' ')) + " " + std::to_string(vol); } S.push_back({(long)t, q}); end = (long)t; } } }
  Leds::begin(); Leds::setCount(n); Leds::setMode(Leds::SOLID); Leds::setColor(255, 255, 255); Leds::setBrightness(atoi(v[4])); Lights::force(force);
  size_t at = 0; int maxMa = 0, bad = 0; double sumMa = 0; long cnt = 0; std::vector<std::pair<long, std::vector<uint8_t>>> hist; std::string order; int was = -1, fps = 0;
  for (long t = 0; t < end; t++) { g_millis = 1000 + t; while (at < S.size() && S[at].t <= t) { char z[200]; strcpy(z, S[at].s.c_str()); Beat::onLine(z[1], z + 2); at++; }
    Beat::update(); if (force < 0) { if (t == 4000) work = true; if (t == 4200) work = false; if (t == 4400) party = true; if (t == 4600) party = false; }
    int w = shows; if (t % 3 == 0) Leds::update(true);
    if (shows != w) { fps++; fwrite(px.data(), 1, px.size(), o); hist.push_back({t, px}); if (Leds::beat()) { int m = Leds::estimatedMa(); maxMa = max(maxMa, m); sumMa += m; cnt++; } if (Leds::beat() && Lights::effect() != was) { was = Lights::effect(); char q[16]; sprintf(q, "%d@%d ", was, Beat::count()); order += q; } }
    if (((t > 4060 && t < 4200) || (t > 4460 && t < 4600)) && force < 0 && (Leds::beat() || px[0] != px[1] || px[1] != px[2])) bad++;
    if (Leds::mode() != Leds::SOLID || Leds::color() != 0xFFFFFF) bad++; }
  // does every beat change the picture? the picture 40 ms before the beat against the one 70 ms after it
  int same = 0, all = 0; double least = 9; for (B &b : beats) { if (b.t < 900 || b.t > end - 200 || (force < 0 && b.t > 3900 && b.t < 5200)) continue; const std::vector<uint8_t> *p = 0, *q = 0; for (auto &h : hist) { if (h.first <= b.t - 40) p = &h.second; if (h.first <= b.t + 70) q = &h.second; }
    double d = 0, s = 1; for (size_t i = 0; i < p->size(); i++) { d += abs((*p)[i] - (*q)[i]); s += (*p)[i] + (*q)[i]; } d /= s; all++; least = min(least, d); if (d < .35) same++; }
  fclose(o); if (FILE *tf = fopen("times.txt", "w")) { for (auto &h : hist) fprintf(tf, "%ld\n", h.first); fclose(tf); } for (int i = 0; i < 1500; i++) { g_millis++; Beat::update(); Leds::update(true); }
  printf("effect %2d: %4.1f pictures/s, mA avg %4.0f max %4d, beats %3d without a clear change %d (smallest change %2.0f %%), run/party light %s, afterwards white %s", force, fps * 1000. / end, sumMa / max(1L, cnt), maxMa, all, same, least * 100, bad ? "FAIL" : "ok", !Leds::beat() && px[0] == px[1] && px[1] == px[2] && px[0] > 30 ? "ok" : "FAIL"); if (force < 0) printf("\n   order: %s", order.c_str()); printf("\n"); return 0; }
