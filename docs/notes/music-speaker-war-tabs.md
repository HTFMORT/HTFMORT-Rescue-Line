# Music tab, robot speaker and War tab (Dec 23, 2026, speaker fix Dec 25)

The page has 8 tabs now: Robot, Line, Drive, Rescue, Workshop, Arcade, Music, War (keys 1 to 8). Mohamed wanted all music out of Arcade to leave room there for more games (blackjack etc., see `casino.md`).

## Music tab (`pi/static/game/music.js`)
- Player: play / pause, stop, next, previous, seek, Repeat, Shuffle, volume. "Play on": this device or the robot speaker. 16 built-in songs (list `SONGS` in app.js, the same as on the buzzer) and own songs.
- Own songs: MP3, WAV, M4A, OGG, FLAC, up to 15 min. The browser converts them (mono, 44.1 kHz, bass below about 150 Hz cut, same loudness, WAV), finds the beat and sends them to the Pi: folder `pi/music/`, `index.json` holds beats per minute and first beat. No MP3 program is needed on the Pi.
- Moved here from Arcade: party moods + song (buzzer and LED strip), win song, "Sounds on this device". Arcade keeps slot machine, win chance, 360s, spin power.
- Mort and Vita dance to everything, own songs too (on their beat).

### Your songs first, groups, names (Mohamed's wish, Dec 26, 2026)
- Order on the page: Player, **Your songs**, then **Built-in tunes** (the 16 songs, own section, closed until tapped; each device remembers it).
- "Edit" next to each own song: name, group, Delete. A group is any word he types; ideas shown as buttons: Dance, Chill, Competition. Only groups with songs appear; the rest is under "No group yet". Order: group, then name.
- The WAV file on the Pi keeps its file name. Name and group are `title` and `group` in `pi/music/index.json`, op `audio_edit` in `server.py`, `Player.edit()` in `audio.py`. `update_pi` does not copy `pi/music`, so names and songs stay. The index is written to `index.tmp` first, then put in place (power cut).
- An upload never replaces another song any more: same file name but other sound = "name (2)". The identical file is not stored twice.
- Next, previous and shuffle stay in the section that is playing (own songs or tunes).
- The built-in tunes can't be renamed: their names are also in the firmware (`songs.h`, buzzer and touch screen).
- On the robot on Dec 26: 2 own songs, both with a computer-made file name (28.7 s and 34.7 s).
- Checked in the simulator only (Chrome, phone and laptop size), not on the real robot yet.

### The face and the LEDs dance to the song (Mohamed's wish, Dec 26, 2026)
What he asked for: the face reacts to every song in a different way, on the beat; an option "LEDs" that lets the LED strip follow the beat too; a Music tab on the touch screen, in Arcade.
- **`pi/beats.py`** listens to every song once (own songs and tunes): beats, bar, 8 frequency bands, loudness, character. It runs as a second program with low priority, waits during a run, and keeps the result in `pi/music/beats/` (`<key>.npz`, `looks.json`). Everything comes from the sound, nothing from the name, so new uploads work by themselves. First start: all 18 songs took 16 s on the laptop, the Pi needs longer. Until a song is done, the face uses the old simple nodding.
- Every song gets one of 10 dances (what fits its sound, songs of the same section share as little as possible), one of 12 colour pairs and a number that varies the moves. The choice stays the same (`looks.json`). His two songs in the test: "cool" (sunglasses, 110 bpm) and "bounce" (115 bpm).
- The next two beats are sent **ahead**, the STM32 plays them with its own clock. So a slow line or a busy Pi does not make the dance late.
- **LEDs**: button in the player (`mpLeds`) and on the touch screen, saved in config.json (`audio.leds`, off at first). It is a layer on top of the chosen LED mode: the mode comes back by itself. Not in a run, not in a buzzer party, not in a spin. Needs both parts new: Pi files and firmware.
- **LEDs, second version (Dec 26, evening).** Mohamed tried the first one on the robot and didn't like it: only breathing, missed beats, no link to the volume. He asked for a change on every beat, brighter when louder, back and forth, party. Now `lights.cpp`: 13 effects (ball there and back, twins, rings, paint, chess, disco, tower, bars, train, rainbow, firework, pump, wave) + rave for the 4 beats after a break. New effect every 8 beats, new colour on every beat. He likes the face, the Music tab and the song list: leave those.
- **Brightness** = brightness slider (its square root) x volume setting x how loud the song is right now. Volume 0 = 18 %, 40 = 42 %, 70 = 68 %, 100 = 100 %. Song on the phone: the volume of the phone's player counts (`vol` in `audio_here`).
- **Why beats were missed:** lines cut by the LED refresh, the STM32 clock too slow while LEDs changed, and `beats()` threw the coming beat away when the next line was early. Simulated, before / after: 44 of 52 beats too weak / 0.
- **Current** (simulated): 120 LEDs, slider 150, volume 100: 0.4 A on average, 1.3 A at most. The 2.5 A limit still has the last word. At most 3 flashes a second: the firmware makes sure of it since Dec 27, see below.
- **Big bass hits and drops (Mohamed's wish, Dec 27, 2026).** "It is ok" that not every beat shows, but on a big drop or strong bass he wants a clear reaction, then back to the normal beat. His video ("2 phut hon phonk", 83 bpm, 1:20) shows why nothing happened: the lights follow the steady beat, the big bass comes in groups **between** the beats (79.8 / 82.3 / 82.7 / 83.0 s). The old drop detection looks at the loudness, and this song is always loud.
  - **Finding them** (`bass_hits()` in `beats.py`, 16 to 150 Hz): a kick on every beat is no big hit. What counts: hits between the beats, hits much louder than those around, the first one after a pause. Hits that follow quickly are one group, with at least 2 normal beats between two groups. 100 = the bass comes back after a break (drop). 13 songs tried: phonk 95 hits and drops at 0:10, 0:56 and 2:29, Gangnam 24, Gimme 6. Calm songs get few or none.
  - **Showing them** (`boom()` in `lights.cpp`): dark for 0.1 s, then a wave from the middle over the whole strip, white-hot on the first hit, a new colour on every next hit of the group, then it fades within about half a second. The normal effect keeps running underneath, so the beat goes on by itself. After a drop: rave for 4 beats. Simulated: 2.2 to 5 times brighter than the normal light, there about 40 ms after the hit. 1 of 266 groups was held back by the flash limit. Works on top of a song show too.
  - **Flash limiter** (`calmFlashes()` in `lights.cpp`): measured on real songs, the version before made 4 or 5 flashes in some seconds, not 3 as this note said. Now the firmware counts them itself, in the whole strip and in every quarter, and holds the fourth one back, whatever an effect does. 13 songs at full brightness and every effect at 172 bpm: 3 at most.
  - Current at brightness 255 and volume 100: 2.46 A at most, limit 2.5 A. RAM still 89.4 %.
  - The Pi listens to all songs once more in the background (6 songs: 6 s on the laptop, the Pi needs longer, not during a run). Until a song is done it uses the old data. Dances and colours stay the same. Needs the Pi files **and** the firmware; with only one of them everything works as before.
  - Mohamed ran it on the robot on Dec 27, 22:47: the reaction works, but "the drop sync with the leds are a bit late, early". See the next point.
- **Timing of the drops (Dec 27, 2026, night). Pi files only, the firmware is the same.** Two videos measured (sound of the video against the song file, light against the simulator): light early by about 0.15 s in the first and 0.08 s in the second, and the drop at 2:29 flashed one whole beat late (149.77 s, right is 149.04 s). Two reasons:
  1. **The page cuts the bass** (two highpass filters at 150 Hz in `music.js`, the small speaker can't play it) before a song goes to the Pi. `bass_hits()` had only been tested with the full songs from the laptop, so on the Pi it searched the bass in songs without bass. Now `_deep()` in `beats.py` runs the same filters backwards (down to 43 Hz; bass loudness of the phonk song against the full song: correlation 0.17 before, 0.86 now). `_exactly()` then moves each hit to the moment when the sound really gets louder (at most 0.05 s away), and a hit is sent 25 ms early (`LEAD`) because the wave needs that to get bright. The drops of the phonk song are right again: 10.6 / 56.75 / 149.05 s. **Always test with songs prepared by the page** (`tests/beat/sync/prep.py` does that).
  2. **The delay of the speaker was a guess** (`DELAY` 0.19 s). We ask for a pipe of 8 kB, but Linux rounds up to its memory pages (16 kB on the Pi 5), and the buffer of the card isn't exactly what we ask for either. In a model with such sizes the guess is 0.03 to 0.1 s wrong, with a big buffer even 0.3 s. Now `Player._wait()` in `audio.py` measures it: samples sent minus samples the card has played (`hw_ptr` in `/proc/asound/.../status`). Model: 0 to 1 ms off, after a gap in the sound up to 17 ms. If Linux doesn't tell, the guess is used, with the real pipe size. 3 s after a song starts the server log says "speaker: heard ... ms after it is sent (measured ...)"; the next `update_pi.bat` brings that line into `pi_status.txt`.
  - "Play on: this device": a message of the page can only come late, so the quickest one counts now (messages 4 to 90 ms late: clock 22 ms behind on average, before 47).
  - Simulated with 15 songs prepared by the page: light half bright 9 ms after the sound (before 30), 83 % of the hits within 30 ms (before 49 %), 3 flashes a second at most, 2.42 A at most. The data of all songs is made once more by itself (`VERSION` 3), dances and colours stay.
  - **Not on the real robot yet.** What size the pipe and the buffer really have on his Pi is not known, the log line will tell. If the light is still off by the same amount every time, it is something behind the sound card or in the phone's video, then compare with that line first.
- **Still not in time (Mohamed, Dec 30, 2026): "the drop fix with the leds didn't work well still isn't synchronized".** What was checked:
  - The log line of his Pi says "speaker: heard 182 ms after it is sent (measured, guess 233 ms)", ten times in a row. The model of pipe, aplay and card with 16 kB pages gives the same number, and 215 ms on average over a song. So the clock on the Pi is right to a few milliseconds. **Reason 2 above was much smaller than written there:** the old guess (190 ms) was only about 27 ms wrong on his Pi, not 0.1 s, and `LEAD` moved the hits by about the same amount the other way. The drops ended up almost where they were.
  - Speed and beats of all 15 songs against the sound files: right.
  - What is left in the older videos (light 0.02 to 0.13 s early, the same inside one video, different from video to video) can't be split up with them: either the phone's own shift between sound and picture, or something behind the sound card. The Pi has no way to measure that.
- **Sync test (Dec 30, 2026), Music > Robot speaker.** Every 0.8 s the speaker says "tock" (low), the buzzer of the STM32 "tick" (high) and the whole strip flashes white, all on the same beat, for 2 minutes. Two sounds = the light is off by just that much. Slider and the buttons Earlier / Later (10 ms) move face, LEDs, song shows and the dance of the robot against the robot's speaker until it is one single tick. High one first: Later. Low one first: Earlier.
  - Pi: `Player.test()`, `render_test()` in `audio.py`, `test_beats()` in `beats.py`, op `audio_test` (refused in a run and while collecting; a run that starts ends it). The number is `audio.sync` in `config.json` (ms, plus = light later, -250..250, 0 at first) and is used in `Player.heard()`, only for the robot's speaker, not for "this device".
  - STM32: the LEDs field of the `FM` line is 2 during the test (0 and 1 as before; older firmware just shows no LEDs). `Beat::test()`, the beep is in `Leds::update()`, the flash in `Lights::draw()`. A beat no longer waits up to 10 ms for the next turn of `Beat::update()`.
  - The robot doesn't move in the test: `dance.py` doesn't count it as a song.
  - Simulated with the real player and the real `beat.cpp` / `leds.cpp` / `lights.cpp`: buzzer and flash 0 to 2 ms after the beat, also with the slider at -120 and +90. Page tested in phone and laptop size.
  - **Not on the real robot yet.** One phone video of the test tells everything: buzzer against speaker in the sound = the real rest, buzzer against LED = the phone's own shift.
- "Play on: this device": the page tells the Pi every 2 s and after a jump where the song is (op `audio_here`), so the robot dances to the phone too. Without news for 5 s it stops. A Bluetooth speaker adds a delay the page may not know.
- The face on the page dances with the robot (telemetry `dn`).
- Off during a run, while collecting, and while the green calibration measures colours.
- Checked in simulation only: beats on artificial drums 98 to 100 % within 35 ms; the lines to the STM32 about 1 ms from the beat (worst 11 ms, once 25 ms while other tests kept the laptop busy); page in phone and laptop size, no console errors. **Not on the real robot yet.**
- The clock of the song that is heard is `Player.heard_at` (`audio.py`), measured since Dec 27.

## Robot speaker (`pi/audio.py`, ops `audio_*` in `server.py`)
- Visaton BF 32 + **MAX98357A** I2S amplifier (2-pack) on the **Pi 5** (not the STM32). Holder: see `cad-speaker-box-v1.md`.
- Wiring: VIN = Pi pin 2 (5 V), GND = pin 6, BCLK = pin 12 (GPIO18), LRC = pin 35 (GPIO19), DIN = pin 40 (GPIO21), GAIN and SD free. Speaker only on the amplifier's + and - outputs, never to GND.
- **Once, not after every restart:** `speaker_setup.bat` on the laptop = update_pi + `speaker_setup.sh` on the Pi (installs alsa-utils if missing, adds `dtoverlay=hifiberry-dac` to `/boot/firmware/config.txt`, keeps `config.txt.before_speaker`, asks before restarting the Pi). When the driver is already there it only restarts the page server.
- Player: numpy mixes, `aplay` plays, volume and Stop heard after about 0.2 s, output never above 80 % (BF 32 is rated 2 W, 5 W maximum). The driver shows up even without an amplifier connected, so only the ear can confirm it: "Test the speaker".
- Sounds: Hello, Horn, Chirp, Laser, Boom, Win, Fail, Alarm. Options (kept in config.json, "audio"): sounds at run start / end (on), music off during a run (on), hello at start (off).

### Silent after a restart (Mohamed, Dec 25)
- Weak spot in the first version: if the sound card was busy or not there yet for one moment (for example while the Pi was still starting), the player gave up. The face and the run sounds then stayed silent until somebody pressed a button in the Music tab or the server was restarted. Running `speaker_setup.bat` again restarts the server, so it looked as if the setup was needed every time.
- Reproduced with a stand-in sound card, but **it was not the reason that evening**: the report of 21:40 shows no busy sound card, and the new version (on the robot since 21:40) plays without any error.
- Checked live on the robot's page at 21:45: volume 100 %, test tone accepted, a song runs at normal speed, so the Pi's sound clock runs. Still nothing to hear. That leaves the five wires, the amplifier, the speaker wires or the speaker. **Solved on Dec 26:** bad contact at the amplifier's pins. Mohamed soldered the wires directly to the pins and it works again. Power (5 V at Vin) was fine.
- Order of the amplifier's 7 pins (printed on the chip side): LRC, BCLK, DIN, GAIN, SD, GND, Vin. So 3 wires, 2 free pins, 2 wires. On the Pi only LRC (pin 35) is in the inner row.
- New version: looks for the card again by itself (every 5 s, after 3 minutes every 30 s). Songs and sounds wait up to 8 s and then play from the start. A sentence of the face that would come too late is left out. The page says why it is silent, below "Test the speaker", and names the program that has the card if Linux tells it.
- `pi_status.sh` has a speaker part now: driver line, sound cards, who uses them, sound programs of the desktop, the server's messages about the speaker since the start. `update_pi.bat` saves it on the laptop as `pi_status.txt`.
- If the report shows that pipewire or wireplumber always holds the card: tell WirePlumber to leave this card alone (rule with `device.disabled`), don't change the player again.
- "Driver ready", no message and still no sound = wires or amplifier.
- Tests: `tests/speaker` in the project pack (`bin/aplay` = the stand-in, `t_boot.py`, `t_more.py`, `page.py`).

## War tab (`pi/static/game/war.js`)
Mort and Vita against THE HOUSE, a casino battleship (own story, no film characters). 7 scenes, about 2 min 45 s: Contact, Dogfight, The big gun, On board (blades), The pit boss, One spin, The end of THE HOUSE. Tap = fire. Buttons: Next scene, End, Sound. Own music, made in the browser. THE HOUSE is shot to pieces pixel by pixel. The two leave the page while it runs and come back with a comment.
Console: `War.scene(4)` (0 to 6), `War.state`.
Nothing is sent to the robot. It stops at once when a run, driving, the piston or ball collecting starts, and when the tab is left.

## Also in this update
`server.py` on the laptop was older than the robot's screen firmware: the new one sends the Pi values and the floor map to the touch screen (Line page). `update_pi.ps1` now also copies `audio.py`.

## Checked (simulator and a stand-in sound card, not on the real robot)
All player controls on both outputs; MP3 upload (128 bpm song found as 128.05); broken file refused; sound card that disappears and comes back; STOP in all 7 war scenes; run started during the war; resize, tab change, phone. All 173 controls of the page send the same commands as before.
Dec 25: card busy at the start, driver 2 s late, card busy for ever, card lost in the middle of a song, song and test tone after waiting identical to a clean start, page in phone and laptop size.

## Song show (Dec 26, 2026)
New plate in the Music tab under "Your songs": lyrics, WAV and video become a show for screen and LEDs. `music.js` got small hooks (`window.Music`). Files on the Pi in `music/shows`. See `song-show.md`.

## Add song from video (Dec 30, 2026, only simulated)
- **Why:** Mohamed wants a button beside "Add songs" that takes only the song out of a video.
- **How:** second button `mpAddVid` in the same row (`index.html`), `bring()` and `soundOf()` in `music.js`. The browser reads the sound out of the video and `add()` prepares it like every other song (mono, bass cut, same loudness, beat). The picture stays on the phone or laptop, the Pi only gets the sound. Several videos at once work too. No change to `server.py`, `audio.py`, `app.js` or the firmware.
- Difference to "Start with a video" in Song show: that one makes a show too, this one only the song.
- Refused with a clear message, nothing is sent: no sound, not readable, longer than 15 minutes (checked before the whole file is read), bigger than 600 MB.
- **Tested:** `tests/page/song_from_video.py` in Chrome, laptop and two phone sizes, no console errors: MP4, MOV, MOV with HEVC (iPhone), WebM, MKV. The song from the video is the same as the song file (match 0.99 or better, same bass cut, same beat). "Add songs" works as before.
- **Not tested:** the real Pi, his phone, Safari on an iPhone.
