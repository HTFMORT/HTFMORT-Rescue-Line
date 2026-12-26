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
- **Current** (simulated): 120 LEDs, slider 150, volume 100: 0.4 A on average, 1.3 A at most. The 2.5 A limit still has the last word. At most 3 flashes a second, checked up to 172 bpm: keep that when you add effects.
- "Play on: this device": the page tells the Pi every 2 s and after a jump where the song is (op `audio_here`), so the robot dances to the phone too. Without news for 5 s it stops. A Bluetooth speaker adds a delay the page may not know.
- The face on the page dances with the robot (telemetry `dn`).
- Off during a run, while collecting, and while the green calibration measures colours.
- Checked in simulation only: beats on artificial drums 98 to 100 % within 35 ms; the lines to the STM32 about 1 ms from the beat (worst 11 ms, once 25 ms while other tests kept the laptop busy); page in phone and laptop size, no console errors. **Not on the real robot yet.**
- To look at on the robot: is the light or the face early or late against the real sound? The delay of the sound card is in `Player.heard_at` (`audio.py`).

## Robot speaker (`pi/audio.py`, ops `audio_*` in `server.py`)
- Visaton BF 32 + **MAX98357A** I2S amplifier on the **Pi 5** (not the STM32). Holder: see `cad-speaker-box-v1.md`.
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
