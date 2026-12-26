// The robot's face on the touch screen.
//
// It takes the whole screen while a run is on, after 30 s without a touch, while it dances, while a song plays and after
// a jackpot. Three quick taps = back to the menu. It draws itself (not with LVGL): only the parts of
// the picture that changed, a few milliseconds at a time, so motors and commands never wait for it.
#pragma once
#include <Arduino.h>

namespace Face {
void show();                              // the caller stops LVGL drawing first
void hide();
bool on();
void loop(uint8_t *buf, size_t size);     // call every loop: draws a slice (buf = scratch memory)
bool touch(bool down, int x, int y);      // call every ~15 ms: true = tapped three times

void onPi(char *s, bool guess = false);   // "FC <word> [a] [b]": what the robot decides, from the Pi (guess: from the older VIS lines)
void onBall(char *s);                     // "FB <x 0..100 | -1> [cm]": the ball the camera sees
void onBeat(char *s);                     // "FS <beats per minute | 0> [ms to the next beat]": speaker music
void onSong(const char *name);             // the name of the song on the speaker (it dances to it with the lines of beat.h)
void onHello();                           // "FH": somebody opened the web page
void onGaze(char *s);                     // "FG <x 0..100 | -1> [y] [strength]": the camera sees something move, or somebody: the eyes go there
void onShow(char *s);                     // "FX <look> <ms> <effects | -> [#rrggbb] [text]": a reaction played by the Pi (see.py has the list)
void onLight(char *s);                    // "FL <0..100> [1 = winter]": how bright it is around the robot
void onAct(char *s);                      // "FA <bench | curls | pushups | flex | pong | rocket | sheep | scan>": do this now
void state(char *b, size_t n);            // what the screen shows now, for the telemetry ("fc")
void gymState(char *b, size_t n);         // barbell, dumbbells or arms in the picture ("gy")
bool danceState(char *b, size_t n);       // it dances to a song: how ("dn"), false = it doesn't
bool atWork();                            // a run or picking up a ball is going on
bool piTalks();                           // FC lines arrive (newer Pi software)
void jackpot(bool mega);                  // the slot machine has a winner
void oops(const char *text);              // STOP pressed, motor driver lost...
bool jackpotOver();                       // the party after a jackpot is finished
uint32_t frames();                        // drawn so far (diagnosis)
}  // namespace Face
