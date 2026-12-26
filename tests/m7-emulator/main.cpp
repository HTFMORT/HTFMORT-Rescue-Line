#include "Arduino.h"
#include "face.h"
#include "show.h"
#include "display.h"
#include <lvgl.h>
extern int simVb, simL, simR; extern bool simTurn;
namespace Display { extern long simBytes, simPush; }
namespace Show { extern uint32_t simNotes; extern uint16_t simHz; }
static uint8_t buf[320 * 40 * 2] __attribute__((aligned(4)));
extern "C" { __attribute__((noinline)) void mark(int id, int bytes, int pushes) { asm volatile("" ::"r"(id), "r"(bytes), "r"(pushes)); } int _write(int, char *, int n) { return n; } }
static void run(int id, int frames, int ms) { for (int i = 0; i < frames; i++) { g_millis += ms; mark(id, 0, 0);
    for (int k = 0; k < 130; k++) { long b = Display::simBytes, p = Display::simPush; Face::loop(buf, sizeof buf); mark(100, Display::simBytes - b, Display::simPush - p); } mark(101, 0, 0); } }
static void pi(const char *t) { char b[60]; strcpy(b, t); Face::onPi(b); }
int main() {
  *(volatile uint32_t *)0xE000ED88 |= 0xF << 20;
  simVb = 11930; Face::show(); run(0, 12, 33); run(1, 14, 33);
  pi("start"); run(2, 8, 45); for (int k = 0; k < 4; k++) { simL = k & 1 ? 20 : 70; simR = 90 - simL; pi("follow"); run(3, 7, 45); } pi("green -1"); run(4, 12, 45); pi("search"); run(5, 12, 45); pi("goal"); run(7, 10, 45); pi("idle"); simL = simR = 0; run(8, 3, 200);
  Show::setMood(Show::DISCO); for (int i = 0; i < 20; i++) { if (i % 8 == 0) { Show::simNotes++; Show::simHz = 700; } run(9, 1, 45); }
  mark(999, 0, 0); for (;;) {} }
