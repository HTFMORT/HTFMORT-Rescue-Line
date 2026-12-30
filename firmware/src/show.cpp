#include "show.h"
#include "config.h"
#include "imu.h"
#include "leds.h"
#include "motors.h"
#include "poses.h"
#include "power.h"
#include "servomap.h"
#include "servos.h"
#include "songs.h"
#include "ui_config.h"

namespace Show {

using Note = Songs::Note;

// --------------------------------------------------------- music ---
// Real tunes (public domain) from songs.h, made by tools/songs.py.
struct Track { const Note *notes; uint16_t n; bool loop; const char *name; };
static Track cur = {nullptr, 0, false, ""};
static uint16_t noteIdx = 0;
static uint32_t noteEnd = 0;
static uint32_t noteN = 0, winN = 0;         // for the face on the screen: notes played, jackpots
static uint16_t lastHz = 0;
static bool special = false;                 // police siren generated in code
static const Songs::Song *thenSong = nullptr; // plays once after the current one (jackpot)
static int8_t songSel = -1;                  // -1 = each mood its own song
static bool winSpeaker = false;              // a song from the Pi is chosen and can play
static uint8_t winMode = 0;                  // the party is a jackpot: 1 = Tetris on the buzzer, 2 = a song on the speaker
static uint8_t mixSong = 0;                  // Mix: next song in the list

static void play(const Songs::Song &sg, bool loop) {
  cur = {sg.notes, sg.n, loop, sg.name};
  noteIdx = 0;
  noteEnd = 0;
  special = false;
}
static void silence() {
  cur = {nullptr, 0, false, ""};
  thenSong = nullptr;
  special = false;
  noTone(BUZZER_PIN);
}

// ------------------------------------------------------------------ party ---
static const char *NAMES[MOOD_COUNT] = {"Chill", "Disco", "Rave", "Fire", "Ocean", "Love", "Rainbow", "Police", "Mix"};
static bool party = false, musicOn = true, danceOn = false;
static Mood moodNow = CHILL, mixMood = CHILL;
static uint32_t mixNext = 0, beatNext = 0;
static uint16_t beatMs = 480;
static bool beatPhase = false;
// lights before the party, to put them back
static bool saved = false;
static Leds::Mode svMode;
static uint32_t svColor;
static uint8_t svBright;
static float svSpeed;

static void saveLights() {
  if (saved) return;
  svMode = Leds::mode();
  svColor = Leds::color();
  svBright = Leds::brightness();
  svSpeed = Leds::speed();
  saved = true;
}

static void lightsFor(Mood m) {
  switch (m) {
    case CHILL:   Leds::setColor(80, 40, 255); Leds::setMode(Leds::BREATHE); Leds::setSpeed(0.5f); beatMs = 1200; break;
    case DISCO:   Leds::setMode(Leds::DISCO); Leds::setSpeed(1.0f); beatMs = 470; break;
    case RAVE:    Leds::setMode(Leds::STROBE); Leds::setSpeed(1.3f); beatMs = 420; break;
    case FIRE:    Leds::setMode(Leds::FIRE); Leds::setSpeed(1.0f); beatMs = 700; break;
    case OCEAN:   Leds::setMode(Leds::OCEAN); Leds::setSpeed(0.7f); beatMs = 1300; break;
    case LOVE:    Leds::setMode(Leds::HEART); Leds::setSpeed(1.0f); beatMs = 1100; break;
    case RAINBOW: Leds::setMode(Leds::RAINBOW); Leds::setSpeed(1.6f); beatMs = 880; break;
    case POLICE:  Leds::setMode(Leds::POLICE); Leds::setSpeed(1.0f); beatMs = 400; break;
    default: break;
  }
}

static void musicFor(Mood m) {
  if (!musicOn || winMode == 2) { silence(); return; }
  if (winMode == 1) { play(Songs::LIST[Songs::JACKPOT_SONG], true); return; }      // again and again until the party is over
  if (songSel >= 0) { play(Songs::LIST[songSel], true); return; }      // one song picked: always that
  if (m == MIX) {                                                       // DJ: every song once, in turn
    play(Songs::LIST[mixSong % Songs::COUNT], false);
    mixSong++;
    return;
  }
  int8_t k = m < sizeof(Songs::MOOD_SONG) ? Songs::MOOD_SONG[m] : -1;
  if (k >= 0) play(Songs::LIST[k], true);
  else { cur = {nullptr, 0, false, "Siren"}; special = true; }
}

void setMood(Mood m) {
  if (m >= MOOD_COUNT) return;
  saveLights();
  party = true;
  winMode = 0;
  moodNow = m;
  if (m == MIX) {
    mixMood = CHILL;
    mixNext = 0;                              // lights switch right away in update()
    musicFor(MIX);
  } else {
    lightsFor(m);
    musicFor(m);
  }
}

void stopParty() {
  party = false;
  winMode = 0;
  silence();
  if (saved) {
    Leds::setColor(svColor >> 16, svColor >> 8, svColor);
    Leds::setMode(svMode);
    Leds::setBrightness(svBright);
    Leds::setSpeed(svSpeed);
    saved = false;
  }
  if (danceOn && Power::servoPowered() && ServoMap::state()) {     // claws back closed, camera back
    Servos::setAngle(ServoMap::ch(ServoMap::CLAW_L), Poses::deg(Poses::CLAW_L_CLOSED));
    Servos::setAngle(ServoMap::ch(ServoMap::CLAW_R), Poses::deg(Poses::CLAW_R_CLOSED));
    Servos::setAngle(ServoMap::ch(ServoMap::CAM_TILT), Poses::deg(Poses::CAM_LINE));
  }
}

bool partyOn() { return party; }
Mood mood() { return moodNow; }
const char *moodName(Mood m) { return m < MOOD_COUNT ? NAMES[m] : "?"; }
void setMusic(bool on) {
  musicOn = on;
  if (party) musicFor(moodNow);
  else if (!on) silence();
}

uint8_t songCount() { return Songs::COUNT; }
const char *songName(int i) { return i >= 0 && i < Songs::COUNT ? Songs::LIST[i].name : "auto"; }
int song() { return songSel; }
void setSong(int i) {
  songSel = (i >= 0 && i < Songs::COUNT) ? i : -1;
  if (party) musicFor(moodNow);
}
void nextSong() { setSong(songSel + 1 >= Songs::COUNT ? -1 : songSel + 1); }
const char *nowPlaying() { return (cur.notes || special) ? cur.name : ""; }
bool music() { return musicOn; }
void setDance(bool on) { danceOn = on; }
bool dance() { return danceOn; }

// -------------------------------------------------------------- jackpot ---
enum SpinState : uint8_t { IDLE, PAUSE, SPIN };
static SpinState sp = IDLE;
static uint8_t spinsWanted = 0, spinsDone_ = 0, spinPower = 55;
static int8_t dir = 1;
static float turned = 0, lastYaw = 0;
static uint32_t stateT = 0, partyEndAt = 0;
static bool hadPartyBefore = false;
static Mood moodBefore = CHILL;

uint32_t noteCount() { return noteN; }
uint16_t noteHz() { return lastHz; }
uint32_t wins() { return winN; }

void jackpot(uint8_t spins, uint8_t powerPct) {
  winN++;
  hadPartyBefore = party;
  moodBefore = moodNow;
  setMood(MIX);
  winMode = winSpeaker ? 2 : 1;
  silence();                                  // on the speaker: ui.cpp tells the Pi to play
  if (musicOn && winMode == 1) {              // bugle "charge!", then Tetris
    play(Songs::CHARGE_SONG, false);
    thenSong = &Songs::LIST[Songs::JACKPOT_SONG];
  }
  Leds::setMode(Leds::CONFETTI);
  Leds::setSpeed(1.5f);
  mixNext = millis() + 2500;
  spinsWanted = constrain(spins, 0, 5);
  spinsDone_ = 0;
  spinPower = constrain(powerPct, 30, 90);
  dir = 1;
  partyEndAt = 0;
  if (spinsWanted && Power::motorPowered()) {
    sp = PAUSE;
    stateT = millis() + 900;                  // let the fanfare start first
  } else {
    sp = IDLE;
    partyEndAt = millis() + PARTY_AFTER_WIN_MS;
  }
}

void setWinOnSpeaker(bool on) { winSpeaker = on; }
void winTetris() {
  if (!party || winMode != 2) return;
  winMode = 1;
  musicFor(MIX);
}
void songCame() {
  if (winMode == 1) winMode = 2;
  silence();
}

bool spinning() { return sp != IDLE; }
uint8_t spinsDone() { return spinsDone_; }
uint8_t spinsTotal() { return spinsWanted; }

void stopSpin() {
  if (sp == IDLE) return;
  sp = IDLE;
  Motors::drive(0, 0);
  Motors::stop();
  partyEndAt = millis() + 4000;
}

static void updateSpin(uint32_t now) {
  if (sp == IDLE) return;
  if (!Power::motorPowered()) { stopSpin(); return; }
  if (sp == PAUSE) {
    Motors::drive(0, 0);
    if ((int32_t)(now - stateT) >= 0) {
      sp = SPIN;
      stateT = now;
      turned = 0;
      lastYaw = Imu::yaw();
    }
    return;
  }
  // SPIN
  Motors::drive(dir * spinPower, -dir * spinPower);
  bool done;
  if (Imu::present()) {
    float y = Imu::yaw();
    float d = y - lastYaw;
    if (d > 180) d -= 360;
    if (d < -180) d += 360;
    lastYaw = y;
    turned += fabsf(d);
    done = turned >= 350.0f;                  // stops a little early, the robot coasts
  } else {
    done = now - stateT > (uint32_t)(2200.0f * 55 / spinPower);
  }
  if (done || now - stateT > SPIN_TIMEOUT_MS) {
    Motors::drive(0, 0);
    spinsDone_++;
    dir = -dir;                               // next one the other way
    if (spinsDone_ >= spinsWanted) {
      sp = IDLE;
      Motors::stop();
      partyEndAt = now + PARTY_AFTER_WIN_MS;
    } else {
      sp = PAUSE;
      stateT = now + SPIN_PAUSE_MS;
    }
  }
}

// ----------------------------------------------------------- UI sounds ---
static void sfx(uint16_t hz, uint16_t ms) {
  if (cur.notes || special) return;           // don't cut the music
  tone(BUZZER_PIN, hz, ms);
}
void click() { sfx(2800, 8); }
void tick() { sfx(3600, 4); }
void reelStop() { sfx(950, 35); }
void lose() {
  if (party) return;                          // don't cut the party music
  play(Songs::FUNERAL_SONG, false);           // Chopin's funeral march, one line
}

// ----------------------------------------------------------------- loop ---
static void updateMusic(uint32_t now) {
  if (special) {
    static uint32_t next = 0;
    if ((int32_t)(now - next) < 0) return;
    Mood m = moodNow == MIX ? mixMood : moodNow;
    if (m == POLICE) {                        // siren: up and down sweep
      uint32_t p = now % 1600;
      float k = p < 800 ? p / 800.0f : (1600 - p) / 800.0f;
      tone(BUZZER_PIN, 650 + 500 * k, 40);
      next = now + 25;
    } else {                                  // fire: crackles
      tone(BUZZER_PIN, 1200 + random(2800), 6);
      next = now + 30 + random(260);
    }
    return;
  }
  if (!cur.notes) return;
  if ((int32_t)(now - noteEnd) < 0) return;
  if (noteIdx >= cur.n) {
    if (!cur.loop) {
      cur.notes = nullptr;
      if (thenSong && musicOn) {              // charge done: Tetris
        const Songs::Song *t = thenSong;
        thenSong = nullptr;
        play(*t, true);
        return;
      }
      if (party && musicOn && moodNow == MIX) musicFor(MIX);      // next song of the mix
      return;
    }
    noteIdx = 0;
  }
  const Note &nt = cur.notes[noteIdx++];
  noteN++;
  lastHz = nt.hz;
  if (nt.hz) tone(BUZZER_PIN, nt.hz, nt.ms > 10 ? nt.ms - 8 : nt.ms);
  else noTone(BUZZER_PIN);
  noteEnd = now + nt.ms;
}

static void updateDance(uint32_t now) {
  if (!party || !danceOn || !Power::servoPowered() || !ServoMap::state()) return;
  if ((int32_t)(now - beatNext) < 0) return;
  beatNext = now + beatMs;
  beatPhase = !beatPhase;
  int lShut = Poses::deg(Poses::CLAW_L_CLOSED), rShut = Poses::deg(Poses::CLAW_R_CLOSED), cam = Poses::deg(Poses::CAM_LINE);
  int lOpen = (lShut + Poses::deg(Poses::CLAW_L_OPEN)) / 2;   // half open is enough to dance
  int rOpen = (rShut + Poses::deg(Poses::CLAW_R_OPEN)) / 2;
  Servos::setAngle(ServoMap::ch(ServoMap::CLAW_L), beatPhase ? lOpen : lShut);
  Servos::setAngle(ServoMap::ch(ServoMap::CLAW_R), beatPhase ? rShut : rOpen);
  Servos::setAngle(ServoMap::ch(ServoMap::CAM_TILT), cam + (beatPhase ? 6 : -6));
}

void begin() { noTone(BUZZER_PIN); }

void update() {
  uint32_t now = millis();
  updateSpin(now);
  if (party && moodNow == MIX && (int32_t)(now - mixNext) >= 0) {
    static const Mood order[] = {DISCO, RAINBOW, RAVE, FIRE, LOVE, POLICE, OCEAN, CHILL};
    static uint8_t k = 0;
    mixMood = order[k++ % (sizeof(order) / sizeof(order[0]))];
    lightsFor(mixMood);                       // lights change every 6 s, songs play to the end
    if (musicOn && !cur.notes && !special && !winMode) musicFor(MIX);
    mixNext = now + 6000;
  }
  if (!party) partyEndAt = 0;                 // ended by hand: nothing left to end later
  if (partyEndAt && sp == IDLE && (int32_t)(now - partyEndAt) >= 0) {
    partyEndAt = 0;
    if (hadPartyBefore) setMood(moodBefore);
    else stopParty();
  }
  updateMusic(now);
  updateDance(now);
}

}  // namespace Show
