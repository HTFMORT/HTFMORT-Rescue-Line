#include "strip.h"
#include <Adafruit_NeoPixel.h>
#include "config.h"

// Used only here: TIM2 (its "update" request), DMA1 stream 0 with DMAMUX1 channel 0, and SRAM1 of the D2 domain
// (128 KB that the linker script leaves empty; DMA1 sits right next to it).
extern "C" __IO uint32_t uwTick;

namespace Strip {

static_assert(LED_STRIP_PIN == PE15, "strip.cpp writes to PE15 directly");
static const uint32_t HIGH_ = 1UL << 15, LOW_ = 1UL << 31;     // GPIOE->BSRR: these two bits touch PE15 and no other pin
static const uint32_t LEAD = 16, TAIL = 768;                   // steps of silence before, and 0.32 ms after: the strip takes the picture over
static const uint32_t STEPS = LEAD + LED_COUNT_MAX * 72UL + TAIL;
static uint32_t *const table = (uint32_t *)D2_AHBSRAM_BASE;
static_assert(LEAD + LED_COUNT_MAX * 72UL + TAIL <= 32768, "the table must fit into SRAM1, and its length into NDTR");

static Adafruit_NeoPixel old(LED_COUNT_DEFAULT, LED_STRIP_PIN, NEO_GRB + NEO_KHZ800);
static bool dma_ = false, busy = false, lost_ = false;
static uint32_t t0 = 0, limit = 0;
static uint8_t fails = 0;
static uint16_t ns0 = 0, ns1 = 0, nsBit = 0;

static void stopTimer() {
  TIM2->CR1 = 0;
  TIM2->DIER = 0;
}

static bool stopDma() {
  DMA1_Stream0->CR &= ~DMA_SxCR_EN;
  for (int i = 0; i < 10000; i++) if (!(DMA1_Stream0->CR & DMA_SxCR_EN)) return true;
  return false;
}

static uint32_t fill(const uint8_t *rgb, uint16_t n) {
  uint32_t *w = table;
  for (uint32_t i = 0; i < LEAD; i++) *w++ = LOW_;
  for (uint16_t i = 0; i < n; i++, rgb += 3) {
    uint32_t v = (uint32_t)rgb[1] << 16 | (uint32_t)rgb[0] << 8 | rgb[2];                    // green first
    for (uint32_t m = 1UL << 23; m; m >>= 1) {
      *w++ = HIGH_;
      *w++ = v & m ? 0 : LOW_;                                 // 0 = writes nothing, the pin stays high
      *w++ = LOW_;
    }
  }
  for (uint32_t i = 0; i < TAIL; i++) *w++ = LOW_;
  uint32_t steps = w - table;
  SCB_CleanDCache_by_Addr(table, steps * 4);                   // out of the cache, into the memory the DMA reads
  return steps;
}

static bool start(uint32_t steps) {
  stopTimer();
  if (!stopDma()) return false;
  DMA1->LIFCR = DMA_LIFCR_CTCIF0 | DMA_LIFCR_CHTIF0 | DMA_LIFCR_CTEIF0 | DMA_LIFCR_CDMEIF0 | DMA_LIFCR_CFEIF0;
  DMA1_Stream0->PAR = (uint32_t)&GPIOE->BSRR;
  DMA1_Stream0->M0AR = (uint32_t)table;
  DMA1_Stream0->NDTR = steps;
  DMA1_Stream0->FCR = DMA_SxFCR_DMDIS | DMA_SxFCR_FTH;         // 4 steps always wait in the channel: no jitter
  DMA1_Stream0->CR = DMA_SxCR_PL | DMA_SxCR_MSIZE_1 | DMA_SxCR_PSIZE_1 | DMA_SxCR_MINC | DMA_SxCR_DIR_0;       // words, memory -> pin
  __DSB();
  DMA1_Stream0->CR |= DMA_SxCR_EN;
  TIM2->CNT = 0;
  TIM2->SR = 0;
  TIM2->DIER = TIM_DIER_UDE;
  t0 = millis();
  limit = steps / 2000 + 5;                                    // it takes steps / 2400 ms
  busy = true;
  TIM2->CR1 = TIM_CR1_CEN;
  return true;
}

// One LED, almost dark: seven 0 and a 1, three times. How long is the pin really high?
static bool measure() {
  static const uint8_t px[3] = {1, 1, 1};
  uint32_t edge[48], steps = fill(px, 1), mhz = SystemCoreClock / 1000000;
  int k = 0;
  bool was = false;
  noInterrupts();
  if (!start(steps)) { interrupts(); return false; }
  for (uint32_t s = DWT->CYCCNT; k < 48 && DWT->CYCCNT - s < 100 * mhz;) {
    bool is = GPIOE->IDR & HIGH_;
    if (is != was) { edge[k++] = DWT->CYCCNT; was = is; }
  }
  interrupts();
  delay(2);
  if (k < 48 || !ready()) return false;
  uint32_t s0 = 0, s1 = 0;
  bool good = true;
  for (int i = 0; i < 24; i++) {
    uint32_t h = (edge[i * 2 + 1] - edge[i * 2]) * 1000 / mhz;
    bool one = i % 8 == 7;
    if (one) { s1 += h; good &= h > 620 && h < 1050; }
    else { s0 += h; good &= h > 220 && h < 560; }
    if (i < 23) { uint32_t p = (edge[i * 2 + 2] - edge[i * 2]) * 1000 / mhz; good &= p > 1080 && p < 1450; }
  }
  ns0 = s0 / 21;
  ns1 = s1 / 3;
  nsBit = (edge[46] - edge[0]) / 23 * 1000 / mhz;
  return good;
}

void begin() {
  old.begin();                                                 // the pin becomes an output, low
  __HAL_RCC_D2SRAM1_CLK_ENABLE();
  __HAL_RCC_DMA1_CLK_ENABLE();
  __HAL_RCC_TIM2_CLK_ENABLE();
  CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;              // the processor's clock counter, to measure
  DWT->LAR = 0xC5ACCE55;
  DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
  uint32_t clk = HAL_RCC_GetPCLK1Freq() * (RCC->D2CFGR & RCC_D2CFGR_D2PPRE1_2 ? 2 : 1);      // timers run twice as fast as a divided bus
  stopTimer();
  TIM2->PSC = 0;
  TIM2->ARR = (clk + 1200000) / 2400000 - 1;                   // 2.4 million steps a second
  TIM2->EGR = TIM_EGR_UG;                                      // take PSC and ARR over (no request: UDE is off)
  TIM2->SR = 0;
  DMAMUX1_Channel0->CCR = DMA_REQUEST_TIM2_UP;
  for (int i = 0; i < 5 && !dma_; i++) dma_ = measure();
  if (!dma_) { stopTimer(); stopDma(); busy = false; }
  dark(LED_COUNT_MAX);
}

bool ready() {
  if (!busy) return true;
  bool done = DMA1->LISR & DMA_LISR_TCIF0, late = millis() - t0 > limit || DMA1->LISR & DMA_LISR_TEIF0;
  if (!done && !late) return false;
  stopTimer();
  busy = false;
  fails = done ? 0 : fails + 1;
  if (!done) lost_ = true;
  if (fails >= 3) { stopDma(); dma_ = false; }                 // it doesn't work any more: the old way
  return true;
}

void show(const uint8_t *rgb, uint16_t n) {
  if (n > LED_COUNT_MAX) n = LED_COUNT_MAX;
  if (dma_) {
    if (!ready() || !dma_) return;
    if (start(fill(rgb, n))) return;
    dma_ = false;
  }
  if (old.numPixels() != n) old.updateLength(n);
  for (uint16_t i = 0; i < n; i++) old.setPixelColor(i, rgb[i * 3], rgb[i * 3 + 1], rgb[i * 3 + 2]);
  uint32_t c = DWT->CYCCNT, m = millis();
  old.show();                                                  // the clock stood still: put it right
  uint32_t gone = (DWT->CYCCNT - c) / (SystemCoreClock / 1000), seen = millis() - m;
  if (gone > seen) uwTick += gone - seen;
}

void dark(uint16_t n) {
  static const uint8_t off[LED_COUNT_MAX * 3] = {0};
  for (uint32_t t = millis(); !ready() && millis() - t < 20;) {}
  show(off, n);
  for (uint32_t t = millis(); !ready() && millis() - t < 20;) {}
}

bool dma() { return dma_; }
bool lost() { bool l = lost_; lost_ = false; return l; }
void state(char *out, size_t n) { snprintf(out, n, "[%d,%u,%u,%u]", dma_, ns0, ns1, nsBit); }
}  // namespace Strip
