// The song show on the touch screen: scenes without the face, and the lyrics (over the scenes or above the face).
//
// A show is made on the web page (Music > Song show) and lies on the Raspberry Pi. While its song plays, the Pi sends a little
// ahead what comes next, the STM32 plays it with its own clock and draws everything itself. A new song needs no new firmware.
//
//   FP <number> <ms> <scene> <light | -1> <rrggbb> <rrggbb> <variation>      a scene starts in <ms> (negative: it is already on);
//                                                                            light = effect of lights.h; "FP -1" = no show
//   FY <number> <big 0|1> <ms> <long ms> <w> <h> <words> {<x> <y> <w> <h> <10 ms>}     a card with words: when it comes, how long it
//                                                                            stays, its size, every word: where it is, when it is sung
//   FZ <number> <from byte> <base64>                                         the picture of that card, 2 bits a pixel, 4 pixels a byte
//   FI <number> <part 0|1> <ms> <base64>                                     the video as 64 x 48 light dots, 4 bits each, 768 bytes a part
//   FJ <number> <part> <parts> <bytes> <ms> <brightness %> <base64>          the same video sharp: a JPEG of 192 x 144, 1080 bytes a part,
//                                                                            unpacked between two pictures of the screen, ~10 a second
//
// The words arrive as pictures because the web page writes them: every alphabet works (Arabic: right to left, joined letters), the
// screen needs no font for it. If the lines stop, the show is over after 2.6 s and the face goes on dancing alone.
#pragma once
#include <Arduino.h>

namespace Stage {
enum Scene : uint8_t { FACE, VIDEO, SUNSET, TUNNEL, CITY, STARS, SCENES };       // same order as SCENES in shows.py

void onLine(char kind, char *s);               // 'P', 'Y', 'Z', 'I' or 'J' and the rest of the line
void update();                                 // call every loop

bool on();                                     // a show is running
bool draws();                                  // ... and the scene of this moment is one without the face
Scene scene();
int number();
float sing();                                  // -1: no words at the moment, 0..1: how much the mouth sings
bool words();                                  // a card with words is in the picture

// for face.cpp, which owns the screen. dirty: one bit per tile of 16 x 8 pixels, one number per row of tiles
void frame(uint32_t ms, uint32_t *dirty, bool fresh);                            // the next picture of a scene; fresh: the face was there before
void row(int y, int x0, int x1, float *r, float *g, float *b);                   // one line of it, with the words
void overFace(uint32_t ms, uint32_t *dirty, bool dancing);                       // the words above the dancing face
void textRow(int y, int x0, int x1, float *r, float *g, float *b);

// The sharp video needs 90 KB. The camera page has them and is never on the screen together with the face: ui.cpp lends them.
void lend(uint16_t *pic, uint8_t *in, uint32_t inBytes, uint8_t *work, uint32_t workBytes);      // pic: 192 x 144; nullptr = given back
bool unpack(uint32_t budget);                  // between two pictures: works for so many microseconds; true = not finished
}  // namespace Stage
