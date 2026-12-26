// The light show of the LED strip while a song plays (option "LEDs").
//
// 13 effects + one for the moment when the song goes off again after a quiet part. Every one changes its colour and its place on
// EVERY beat. After 8 beats comes the next one; which ones and in which order depends on the dance and the number of the song.
// The colours come from the two colours of the song, two more are made from them.
// How bright: the volume of the speaker x how loud the song is at this moment x the brightness set on the page (its square root,
// so a middle setting is already bright). The current limit in leds.cpp has the last word.
#pragma once
#include <Arduino.h>

namespace Lights {
enum Effect : uint8_t { BALL, TWINS, RINGS, PAINT, CHESS, DISCO, TOWER, BARS, TRAIN, RAINBOW, FIREWORK, PUMP, WAVE, RAVE, EFFECTS };

void draw(uint8_t *rgb, uint16_t n);           // the picture of this moment, n x red, green, blue
float gain();                                  // 0..1: brightness from volume and loudness
uint32_t shown();                              // the main colour now, 0xRRGGBB, for the web page
Effect effect();
void force(int e);                             // simulator: always this effect, -1 = the normal show
}  // namespace Lights
