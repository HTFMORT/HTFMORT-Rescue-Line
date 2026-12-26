// The wire between Pi and STM32, byte by byte: what does the STM32 make of it while the strip is refreshed?
// serial.exe <script> <ms the refresh switches the interrupts off> <refreshes a second> <bytes of room in the USART>
#include "Arduino.h"
#include "beat.h"
#include <string>
#include <vector>
#include <deque>
#include <random>
uint32_t g_millis = 5000;
struct B { double t; int no; int st; };
int main(int c, char **v) {
  double off = atof(v[2]), fps = atof(v[3]); int room = atoi(v[4]);
  std::vector<B> beats; std::deque<std::pair<double, char>> wire; double free_ = 0; int lines = 0; char l[2000];
  FILE *f = fopen(v[1], "r");
  while (fgets(l, 2000, f)) { l[strcspn(l, "\r\n")] = 0; double t; int k = 0;
    if (l[0] == 'B') { B b; sscanf(l + 2, "%lf %d %d", &b.t, &b.no, &b.st); beats.push_back(b); continue; }
    sscanf(l + 2, "%lf %n", &t, &k); free_ = max(free_, t); for (char *q = l + 2 + k; *q; q++) wire.push_back({free_ += 10 / 921.6, *q}); wire.push_back({free_ += 10 / 921.6, '\n'}); lines++; }
  double end = wire.back().first + 300, now = 0, stm = 0, last = -100; std::string buf, line; int lost = 0, bad = 0, crc = 0, frames = 0; std::mt19937 r(5);
  std::vector<double> seen(beats.size(), 1e9), amp(beats.size(), 0); int noWas = -999;
  auto pass = [&](double ms, bool irq) { double e = now + ms; int in = 0;
    while (!wire.empty() && wire.front().first <= e) { if (irq || in < room) { buf += wire.front().second; in++; } else lost++; wire.pop_front(); }
    now = e; if (irq) stm += ms; else stm += min(ms, 1.0); g_millis = 5000 + (uint32_t)stm; };
  while (now < end) {
    for (char ch : buf) { if (ch != '\n') { line += ch; continue; } if (line.empty()) continue; char z[2000]; strcpy(z, line.c_str()); line.clear();
      if (z[0] == 'F' && z[1] && strchr("CBSHGXLWAMKV", z[1]) && (z[2] == ' ' || !z[2])) { if (strchr("MKV", z[1])) Beat::onLine(z[1], z + 2); continue; }
      if (!strncmp(z, "VIS ", 4) || !strncmp(z, "NET ", 4) || !strncmp(z, "PI ", 3) || !strncmp(z, "MU ", 3) || !strncmp(z, "LN ", 3)) continue;
      char *st = strrchr(z, '*'); if (st && strlen(st) == 3) { int cs = 0; for (char *q = z; q < st; q++) cs ^= *q; if (cs != (int)strtol(st + 1, 0, 16)) { crc++; continue; } } 
      if (z[0] == '@' && strstr(z, " PING")) continue; bad++; }
    buf.clear();
    Beat::update();
    int no = Beat::count(); for (size_t i = 0; i < beats.size(); i++) { if (beats[i].no == no && seen[i] > 1e8 && Beat::live()) seen[i] = now; if (beats[i].no == no && now > beats[i].t - 60 && now < beats[i].t + 250) amp[i] = max(amp[i], (double)Beat::pulse()); }
    if (off > 0 && stm - last >= 1000 / fps && buf.empty()) { last = stm; pass(off, false); frames++; }
    pass(1.5 + r() % 60 / 10.0, true);                       // the rest of the loop: the face, motors, sensors
  }
  int miss = 0, weak = 0, late = 0; double sum = 0, worst = 0; for (size_t i = 0; i < beats.size(); i++) { if (seen[i] > 1e8) { miss++; continue; } double e = seen[i] - beats[i].t; sum += fabs(e); worst = max(worst, fabs(e)); if (fabs(e) > 40) late++; if (amp[i] < (.55 + .0045 * beats[i].st) * .8) weak++; }
  printf("bytes lost %5d  red lines %3d (CRC %d)  STM32 clock %+5.1f %%  beats %zu: missed %d, more than 40 ms off %d, too weak %d, off on average %.0f ms, worst %.0f ms\n", lost, bad + crc, crc, (stm / now - 1) * 100, beats.size(), miss, late, weak, sum / max<size_t>(1, beats.size() - miss), worst);
}
