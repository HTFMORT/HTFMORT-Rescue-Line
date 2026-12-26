// Sends the colours to the WS2812B strip on PE15 without stopping the processor.
//
// The old way (Adafruit_NeoPixel) switches all interrupts off while it sends: 3.6 ms for 120 LEDs, up to 30 times a second.
// In that time the STM32 is deaf (lines from the Raspberry Pi arrive cut) and its clock stands still.
// Here a timer and a DMA channel do the work alone: every 0.417 us the DMA writes one step from a table to the pin.
//
//   one bit = 3 steps:  high | high or low | low      0 = 0.42 us high, 1 = 0.83 us high, together 1.25 us
//
// begin() measures the signal on the pin with the processor's own clock. If it isn't right, or if the DMA stops working
// later, the old way takes over, so the strip always works. INFO shows which way is used ("strip").
#pragma once
#include <Arduino.h>

namespace Strip {
void begin();
bool ready();                                  // the last picture is out: show() may be called
void show(const uint8_t *rgb, uint16_t n);     // n x red, green, blue. Copies them, comes back at once
void dark(uint16_t n);                         // n LEDs off, waits until it is done (at most 0.02 s)
bool dma();                                    // false: the old way
bool lost();                                   // true once: the last picture didn't arrive, send it again
void state(char *out, size_t n);               // for INFO: [dma, ns high of a 0, ns high of a 1, ns per bit]
}  // namespace Strip
