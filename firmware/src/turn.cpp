#include "turn.h"
#include "comms.h"
#include "imu.h"
#include "motors.h"
#include "power.h"
#include "show.h"

// How it works: the tracks turn the robot on the spot (left forward, right back for a
// right turn) with less power the closer it gets. The motors stop a little early (the
// robot coasts on), then after a short pause it measures where it really ended up and,
// if it is more than 4 degrees off, corrects with a slow turn (max 3 times).
// Learned while running and kept until the next reset:
//   - which way the IMU yaw counts (from the first 8 degrees of the first turn)
//   - how long the robot coasts after the motors stop (from each turn's over/undershoot)

namespace Turn {

enum Phase : uint8_t { OFF, RUN, SETTLE };
static Phase phase = OFF;
static float target = 0;          // asked angle, + = right
static float raw = 0;             // IMU yaw change since the start (IMU's own sign)
static float lastYaw = 0;
static float rate = 0;            // deg/s in the direction of the current leg (filtered)
static float legStart = 0;        // progress when the leg (or the stall check) started
static int8_t dir = 1;            // this leg: +1 right, -1 left
static int pMax = 60, pMin = 30, pBoost = 0;
static uint32_t t0 = 0, tPhase = 0, tLast = 0;
static uint8_t fixes = 0;

static int8_t yawSign = 1;        // +1: the IMU yaw grows on a right turn
static bool signKnown = false;
static float coastS = 0.10f;

static const float TOL_DEG = 4.0f;
static const uint32_t SETTLE_MS = 300;

// progress so far, + = right
static float got() { return signKnown ? raw * yawSign : fabsf(raw) * (target >= 0 ? 1 : -1); }

static void finish(const char *how) {
  Motors::drive(0, 0);
  phase = OFF;
  char b[112];
  snprintf(b, sizeof b, "{\"turn\":\"%s\",\"want\":%d,\"got\":%d,\"ys\":%d,\"ms\":%lu}", how,
           (int)lroundf(target), (int)lroundf(got()), signKnown ? yawSign : 0,
           (unsigned long)(millis() - t0));
  Comms::event(b);
}

bool start(float deg, int maxPct, int minPct) {
  if (!Imu::present() || !Power::motorPowered()) return false;
  Show::stopSpin();
  target = constrain(deg, -720.0f, 720.0f);
  pMax = constrain(maxPct, 10, 100);
  pMin = constrain(minPct, 1, pMax);
  raw = 0;
  rate = 0;
  legStart = 0;
  fixes = 0;
  pBoost = 0;
  lastYaw = Imu::yaw();
  t0 = tPhase = tLast = millis();
  dir = target >= 0 ? 1 : -1;
  phase = RUN;
  if (fabsf(target) < 1.0f) finish("done");
  return true;
}

void cancel() {
  if (phase == OFF) return;
  phase = OFF;
  Motors::drive(0, 0);
  Comms::event("{\"turn\":\"cancel\"}");
}

bool active() { return phase != OFF; }

void update() {
  if (phase == OFF) return;
  uint32_t now = millis();
  if (!Power::motorPowered() || !Imu::present()) { finish("fail"); return; }

  float y = Imu::yaw();
  float d = y - lastYaw;
  if (d > 180) d -= 360;
  if (d < -180) d += 360;
  lastYaw = y;
  raw += d;
  float dt = (now - tLast) / 1000.0f;
  tLast = now;
  if (!signKnown && fabsf(raw) > 8.0f && fixes == 0) {
    yawSign = (raw * dir > 0) ? 1 : -1;     // the robot turns the way the tracks push it
    signKnown = true;
  }
  if (dt > 0.001f) {
    float r = (signKnown ? d * yawSign * dir : fabsf(d)) / dt;
    rate = 0.6f * rate + 0.4f * r;
  }
  if (now - t0 > 1500 + (uint32_t)(fabsf(target) * 30)) { finish("timeout"); return; }

  float g = got();
  if (phase == RUN) {
    float rem = (target - g) * dir;          // still to go in this leg's direction
    if (rem <= 0.5f || rem <= rate * coastS) {
      Motors::drive(0, 0);
      phase = SETTLE;
      tPhase = now;
      return;
    }
    if (now - tPhase > 500) {                // stuck (carpet, a track blocked): more power
      if (fabsf(g - legStart) < 3.0f && pMin + pBoost < 100) pBoost += 10;
      legStart = g;
      tPhase = now;
    }
    int p = pMin + (int)((pMax - pMin) * fminf(1.0f, rem / 45.0f)) + pBoost;
    p = constrain(p, 1, 100);
    Motors::drive(dir * p, -dir * p);
    return;
  }

  // SETTLE: motors off, let it coast to a stop, then check
  Motors::drive(0, 0);
  if (now - tPhase < SETTLE_MS) return;
  float err = target - g;                    // + = still more to the right needed
  float over = -err * dir;                   // > 0: went too far in this leg's direction
  if (over > 2.0f) coastS = fminf(0.35f, coastS * 1.15f);
  else if (over < -2.0f) coastS = fmaxf(0.02f, coastS * 0.87f);
  if (fabsf(err) > TOL_DEG && fixes < 3) {
    fixes++;
    dir = err > 0 ? 1 : -1;
    pBoost = 0;
    pMax = max(pMin, pMax / 2);
    legStart = g;
    rate = 0;
    tPhase = now;
    phase = RUN;
    return;
  }
  finish("done");
}

}  // namespace Turn
