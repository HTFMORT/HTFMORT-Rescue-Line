// Touch-screen UI (LVGL): robot, line, calibrate, arcade, workshop (same style as the web page)
#pragma once
#include <Arduino.h>

namespace Ui {
void begin(void (*idle)());   // after Display::begin(); idle() keeps the robot running during calibration
void loop();                  // call every loop
void requestCalibration();    // 3-point touch calibration at the next loop (waits max 30 s per point)

// from Comms (Pi lines), only store data here
void onImagePart(char *s);    // "IMG <frame> <part> <parts> <bytes> <base64>"
void onVision(char *s);       // "VIS <balls> <state> <near_cm> <near_colour> <cam_fps> <message...>"
void onNet(char *s);          // "NET <kind> <ip> <name> [<kind> <ip> <name> ...]": the Pi's addresses
                              // (kind wifi | ap | eth, name = WiFi name or -), sent every 5 s
void onPi(char *s);           // "PI <cpu %> <temp x10> <mem MB> <mem total MB> <fan rpm|-1> <5V too low 0|1|-1>", every 1 s
void onLine(char *s);         // "LN <on> <time x10> <mm> <tilt x10> <green> <corners> <turns> <gaps> <lost> <obstacles>"
void onFace(char *s);         // "FC <word> [a] [b]" run decisions, "FB <x> <cm>" ball, "FS <bpm> <ms>" music, "FH" page opened, FG FX FL FA see face.h, "FW" show the face
void onMusic(char *s);        // "MU S ..." what the speaker plays, "MU E ..." the list of songs, "MU V ..." the song shows, "MU J ..." the jackpot music (see ui.cpp)
void onCal(char *s);          // "CL S / K / R ...": the Calibrate page (see ui.cpp)
void setSlot(int win, int spins, int power);     // slot machine: win chance %, 360s, spin power %
void setTouchMin(int z);      // lowest pressure that counts as a touch, 100..2000
int musicRev();               // number of the song list the screen has, -1 = none
void faceOops(const char *t); // something bad: the face shows it (if it is on the screen)
}  // namespace Ui
