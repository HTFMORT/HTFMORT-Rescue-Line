// strip.cpp on a small model of the chip: is the signal right, and does the old way take over when the DMA doesn't work?
#include "Arduino.h"
#include "strip.h"
double ns = 0; uint32_t ram[32768]; int broken = 0; bool irqOff = false; uint32_t g_millis = 0; int oldShows = 0; std::vector<uint8_t> oldPx; volatile uint32_t uwTick;
static DWT_ dwt; DWT_ *DWT = &dwt; static GPIO_ ge; GPIO_ *GPIOE = &ge; static TIM_ t2; TIM_ *TIM2 = &t2; static ST_ st; ST_ *DMA1_Stream0 = &st; static DMA_ d1; DMA_ *DMA1 = &d1; static MUX_ mx; MUX_ *DMAMUX1_Channel0 = &mx; static CD_ cd; CD_ *CoreDebug = &cd; static RCC_ rc = {0x40}; RCC_ *RCC = &rc;
static double t0 = -1; double rnd01() { return rand() / (double)RAND_MAX; }
void tick(double d) { ns += d; if (!irqOff) g_millis = (uint32_t)(ns / 1e6); }
void Cr1::operator=(uint32_t x) { v = x; if (x & 1) t0 = (st.CR & 1) && (t2.DIER & 0x100) && mx.CCR == 22 && t2.PSC == 0 && broken != 1 ? ns : -1; }
uint32_t dmaPos() { if (t0 < 0) return 0; double step = (t2.ARR + 1) / .240 * (broken == 2 ? 2 : 1); return min<uint32_t>(st.NDTR, (uint32_t)((ns - t0) / step)); }
bool pinNow() { bool p = false; uint32_t k = dmaPos(); for (uint32_t i = k > 8 ? k - 8 : 0; i < k; i++) { if (ram[i] & 1u << 15) p = true; else if (ram[i] & 1u << 31) p = false; } return p; }
Lisr::operator uint32_t() const { tick(200); return t0 >= 0 && dmaPos() == st.NDTR ? 0x20 : 0; }
static int fails = 0; static void ok(bool c, const char *t) { printf("%s %s\n", c ? "ok  " : "FAIL", t); fails += !c; }
static bool decode(const std::vector<uint8_t> &want) {      // what a WS2812 would understand from the table
  std::vector<uint8_t> got; uint32_t v = 0; int bits = 0; bool pin = false; double up = 0, step = (t2.ARR + 1) / .240, low = 0; bool good = true; std::vector<uint8_t> grb;
  for (uint32_t i = 0; i < st.NDTR; i++) { uint32_t w = ram[i]; if (w & ~(1u << 15 | 1u << 31)) good = false; bool p = w & 1u << 15 ? true : w & 1u << 31 ? false : pin; if (p && !pin) up = i * step; if (!p && pin) { double h = i * step - up; v = v << 1 | (h > 600); if (++bits == 8) { grb.push_back(v); bits = 0; v = 0; } } pin = p; }
  if (bits || grb.size() != want.size() || pin) return false; for (size_t i = 0; i < grb.size(); i += 3) { if (grb[i] != want[i + 1] || grb[i + 1] != want[i] || grb[i + 2] != want[i + 2]) return false; } return good; }
static void wait(double ms) { for (double e = ns + ms * 1e6; ns < e;) tick(5000); }
int main() { char b[60]; Strip::begin(); Strip::state(b, 60); printf("measured on the pin: %s\n", b); ok(Strip::dma() && !irqOff, "the signal is right: DMA is used");
  for (int n : {1, 2, 60, 120, 160, 320}) { std::vector<uint8_t> p(n * 3); for (auto &x : p) x = rand(); wait(20); double a = ns; Strip::show(p.data(), n); double busy = ns - a; ok(decode(p), (std::to_string(n) + " LEDs: every colour arrives as sent").c_str()); ok(!Strip::ready(), "   not ready while it is sent"); int ms = 0; while (!Strip::ready() && ms < 50) { wait(.1); ms++; } printf("     sent after %.1f ms\n", (ns - a) / 1e6); }
  ok(Strip::dma() && !Strip::lost() && !oldShows, "nothing lost, the old way was never used");
  broken = 1; std::vector<uint8_t> p(360, 7); int k = 0; while (Strip::dma() && k < 100) { Strip::show(p.data(), 120); wait(2); Strip::ready(); k++; } ok(!Strip::dma() && Strip::lost(), "the DMA stops: after three lost pictures the old way takes over"); Strip::show(p.data(), 120); ok(oldShows > 0 && oldPx.size() >= 360 && oldPx[359] == 7, "the old way shows the picture"); printf("     after %d calls\n", k);
  printf(fails ? "FAILED %d\n" : "all fine\n", fails); return fails; }
