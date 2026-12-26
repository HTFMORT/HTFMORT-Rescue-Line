// face only: plays a scene list and writes raw frames
#include "Arduino.h"
#include "face.h"
#include "show.h"
#include "power.h"
#include "display.h"
#include <lvgl.h>
#include <string>
#include <chrono>
extern uint16_t fb[320 * 240];
extern int simVb, simL, simR, simPiston; extern float simPitch, simRoll, simGz, simAcc; extern bool simTurn;
namespace Display { extern long simBytes, simPush; }
namespace Show { extern uint32_t simNotes; extern uint16_t simHz; void simSpin(int); }
static uint8_t buf[320 * 40 * 2] __attribute__((aligned(4)));
static FILE *out; static long nF = 0; static double cpu = 0, worst = 0;
static void frame() {   // 1/30 s
  static double acc = 0; acc += 1000 / 30.0; int ms = (int)acc; acc -= ms;
  for (int i = 0; i < ms; i++) { g_millis++; auto a = std::chrono::steady_clock::now(); Face::loop(buf, sizeof buf); for (int k = 0; k < 2; k++) Face::loop(buf, sizeof buf); double d = std::chrono::duration<double>(std::chrono::steady_clock::now() - a).count(); cpu += d; worst = max(worst, d); }
  if (out) fwrite(fb, 2, 320 * 240, out); nF++;
}
static void run(float s) { for (int i = 0; i < s * 30; i++) frame(); }
static void pi(const char *t) { char b[80]; strcpy(b, t); Face::onPi(b); }
static void ball(int x, int cm) { char b[30]; snprintf(b, 30, "%d %d", x, cm); Face::onBall(b); }
static void keep(const char *t, float s) { for (float k = 0; k < s; k += .5f) { pi(t); run(min(.5f, s - k)); } }
static void mark(const char *n) { printf("SCENE %ld %s\n", nF, n); }
static void lab(const char *t) { printf("LAB %ld %s\n", nF, t); }
static void off() { for (int i = 0; i < 3; i++) Face::touch(false, 0, 0); }
static void poke(int x, int y) { Face::touch(true, x, y); run(.1); off(); }
static void notes(float s, int every, float gz = 0) { static int n = 0; for (int i = 0; i < s * 30; i++) { if (n++ % every == 0) { Show::simNotes++; Show::simHz = 420 + (n * 53) % 1000; } simGz = gz; frame(); } }
int main(int argc, char **argv) {
  out = fopen(argv[1], "wb"); if (argc > 2) { for (int i = 0; i < atoi(argv[2]); i++) g_millis += 1; }
  lv_init(); simVb = 11930; simL = simR = 0; g_millis = 1000 + (argc > 2 ? atoi(argv[2]) : 0); Face::show();
  lab("30 s without a touch: the face wakes up"); run(3.2);
  lab("RUN starts"); pi("start"); run(2.2); lab("Following the line: the eyes steer along"); simL = simR = 50; keep("follow", .8); simL = 15; simR = 85; keep("follow", 1); simL = 85; simR = 15; keep("follow", 1); simL = simR = 50; keep("follow", .5);
  lab("Green square on the left"); keep("near -1", .7); keep("green -1", 1); simL = -60; simR = 60; keep("green -1", 1.3); simL = simR = 55; keep("follow", .8);
  lab("Sharp corner"); keep("corner 90", .5); simL = 60; simR = -60; keep("corner 90", 1.2); simL = simR = 60; keep("follow", .6);
  lab("Ramp up, ramp down"); keep("up", 2); keep("down", 2); lab("Line lost"); simL = 30; simR = -30; keep("search", 2.6); simL = simR = 50; lab("Line found"); keep("follow", 1.5);
  lab("Obstacle: going round it"); simL = simR = 0; keep("obstacle -1", 1); simL = 20; simR = 60; keep("obstacle -1", 1.8); keep("around -1", 1.2); simL = simR = 50; keep("follow", 1.3);
  lab("Double green: turn round"); keep("green 2", 2.4); lab("Picking up a ball"); for (int i = 0; i < 20; i++) { ball(20 + i * 2, 60 - i * 2); pi("approach"); run(.1); } simL = simR = 0; keep("grab", 1.4); keep("got", 1.8);
  lab("Red strip: goal"); keep("goal", 2.4); lab("Run finished"); keep("finish 48", 6.6); pi("idle");
  lab("You poke it in the eye"); run(.6); poke(98, 96); run(1.5); lab("You stroke it"); for (int i = 0; i < 70; i++) { Face::touch(true, 160 + 60 * sin(i * .3), 60); run(.034); } off(); run(1);
  lab("You poke it too often"); for (int k = 0; k < 7; k++) { poke(230, 200); run(.62); } run(2.2);
  lab("Slot machine: jackpot"); Power::setArmed(true); Show::jackpot(2, 55); Face::jackpot(true); notes(1.9, 7); lab("The 360s"); simL = 55; simR = -55; notes(2.2, 7, 180); Show::simSpin(1); simL = -55; simR = 55; notes(1.8, 7, -180); Show::simSpin(2); simL = simR = 0; lab("Dizzy"); notes(4.4, 8);
  Show::setMood(Show::DISCO); lab("Party: it sings and dances to the song"); notes(16, 8); Show::stopParty(); Power::setArmed(false); run(1.6);
  lab("Nobody touches it: it finds something to do"); run(46);
  lab("3 minutes later: asleep"); FILE *k = out; out = nullptr; long n = nF; run(130); nF = n; out = k; run(5); printf("END %ld\n", nF); }
