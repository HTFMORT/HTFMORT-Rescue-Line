// The beat of the song that plays: the Raspberry Pi listens to every song (pi/beats.py) and sends what comes next.
// The face dances with it and, when the option "LEDs" is on, the LED strip too.
//
//   FM <dance> <rrggbb> <rrggbb> <bpm> <energy 0..100> <leds 0|1|2> <seed> [<volume 0..100>]  what kind of song, twice a second; "FM -1" = over
//      leds 2 = the sync test of the web page: the speaker says "tock", the buzzer "tick" and the strip flashes, all on the beat
//   FK <number> <ms> <strength 0..100> [<ms> <strength>]                    the next two beats; number / 4 = a bar
//   FV <8 hex digits> [<number> <ms> <power>]                               how loud 8 bands are now, low to high, 20 a second;
//      and the next big bass hit, from 0.7 s before it: power 1..99, 100 = the bass comes back after a break (a drop)
//
// If the lines stop, the music counts as over after 1.2 s: nothing keeps on dancing alone.
#pragma once
#include <Arduino.h>

namespace Beat {
enum Dance : uint8_t { BOUNCE, HEADBANG, COOL, SWAY, ROBOT, STARS, GYM, HANDS, SINGER, PARTY, DANCES };      // same order as DANCES in beats.py

void onLine(char kind, char *s);          // 'M', 'K' or 'V' and the rest of the line
void update();                            // call every loop

bool live();                              // a song plays and its beats arrive
bool lights();                            // ... and the LED strip may join in (option "LEDs")
bool test();                              // the sync test runs
Dance dance();
uint32_t colour(uint8_t i);               // the two colours of this song, 0xRRGGBB
int seed();                               // a number that is different for every song
int bpm();
int count();                              // number of the last beat; a multiple of 4 = the first of a bar
float phase(float ahead = 0);             // beats, with the part until the next one. ahead: seconds
float pulse();                            // 1 on the beat, then it fades (never more than 3 flashes a second)
float energy();                           // 0..1: how much happens in this part of the song
float band(uint8_t i);                    // 0..1: 8 bands, low to high
float level();                            // 0..1: how loud it is now
float loud();                             // 0..1: the same against the loudest moments of this song, up at once, down slowly
float volume();                           // 0..1: the volume of the speaker (or of the phone that plays)
bool drop();                              // the quiet part is over: true for the first 4 beats after it
float hit(uint8_t i = 0);                 // seconds since the last big bass hit (0), the one before it (1) ...; 99 = none
float hitPower(uint8_t i = 0);            // 0..1
float hitIn();                            // seconds until the next one; 99 = none is announced
float hitNext();                          // and how big it will be: 0..1, 1 = a drop
float sinceBeat();                        // seconds since the last beat
bool bassDrop();                          // the bass came back after a break: true for the first 4 beats after it
uint32_t started();                       // millis() when this song started, for the screen
}  // namespace Beat
