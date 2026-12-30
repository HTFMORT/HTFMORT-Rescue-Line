// Party moods (lights + buzzer music + servo dance) and the slot-machine jackpot (360s)
#pragma once
#include <Arduino.h>

namespace Show {

enum Mood : uint8_t { CHILL, DISCO, RAVE, FIRE, OCEAN, LOVE, RAINBOW, POLICE, MIX, MOOD_COUNT };

void begin();
void update();                        // call every loop

// party
void setMood(Mood m);                 // starts the party with this mood
void stopParty();                     // lights back to what they were, music off
bool partyOn();
Mood mood();
const char *moodName(Mood m);
void setMusic(bool on);
bool music();
void setDance(bool on);               // claws + camera nod to the beat (servo power needed)
bool dance();

// jackpot: party mix + fanfare + 360s (only when the motors are powered)
void jackpot(uint8_t spins, uint8_t powerPct);
void setWinOnSpeaker(bool on);        // true: the Pi plays the win song on the speaker, the buzzer stays quiet. false: Tetris on the buzzer
void winTetris();                     // the song on the speaker didn't start: Tetris after all
void songCame();                      // it does play, only late: the buzzer stops
bool spinning();
uint8_t spinsDone();
uint8_t spinsTotal();
void stopSpin();                      // also called by STOP / ESTOP / button A

// for the face on the screen
uint32_t noteCount();                 // notes played since the start
uint16_t noteHz();                    // the note now, 0 = pause
uint32_t wins();                      // jackpots since the start (screen or web page)

// songs (public domain tunes in songs.h; edit tools/songs.py to change them)
uint8_t songCount();
const char *songName(int i);          // -1 -> "auto"
int song();                           // picked song, -1 = each mood its own
void setSong(int i);                  // -1 = auto
void nextSong();                      // auto -> 0 -> 1 -> ... -> auto
const char *nowPlaying();             // "" when silent

// short sounds for the UI
void click();
void tick();
void reelStop();
void lose();

}  // namespace Show
