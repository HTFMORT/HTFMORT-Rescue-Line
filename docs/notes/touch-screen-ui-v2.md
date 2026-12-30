# Touch screen UI 2.0 (Dec 22, 2026)

Same style as the web page (see robot-page-game-ui.md). Mohamed uses the screen mostly to monitor and analyse, not to control: the Drive page (pad, max speed, piston) is gone.

- Always on top: battery, Pi CPU, STM32 temperature (tap = its chart), ARM, STOP.
- Robot: 3D turntable (48 pre-rendered views, drag to turn; stops while the robot moves), currents, Pi temperature and memory, module status, web address, RUN, last log line.
- Line: live floor map with the robot from above at the same scale (0.35 px/mm, grid 100 mm), RUN, state, counters of the run.
- Monitor: Power, Heat (last 2 min, 1 point/s; battery = lowest and current = highest value of that second, so short dips show), Motion (pitch/roll, yaw, track outputs, switches, button A, encoders), Log (last 24 events: arm, faults, I2C errors and repairs, battery low, run start/end with result, green, corner, lost, obstacle). The log is lost at power off.
- Rescue: camera, GET, ABORT; Arm tab: servo angles read only + 5 pose buttons.
- Arcade: Slot, Party, Jackpot settings, Music (since 2.4). Tools: Status, Lights, Screen (brightness, turn 180, calibrate).

Technical
- `ui.cpp` rewritten; generated files `ui_art.c/.h` (robot pictures, icons) and `ui_font_cp*.c` (Chakra Petch). `config.h`, `motors.cpp`, `ui_config.h` not changed. Touch calibration is kept (same EEPROM settings).
- New Pi -> STM32 lines: `PI <cpu> <temp x10> <mem MB> <total MB> <fan|-1> <5V low|-1>` every 1 s, `LN <on> <t x10> <mm> <tilt x10> <green> <corners> <turns> <gaps> <lost> <obstacles>` every 0.5 s. Sent only if telemetry has `"scr":2`, so older firmware is not disturbed. `EVT {"ui":"cam","on":1,"view":"line"|"balls"}` picks the picture; the Line page switches the line preview on by itself and off again.
- Build: RAM 74 %, flash 50 %. LVGL pool: at most 110 of 182 KB in the 32-bit simulator.
- Checked in the simulator only (12,000 random taps, no errors), not yet on the robot.
- Package: HTFMORT_screen.zip (contains the new web page too). Its `platformio.ini` and `src/comms.cpp` are too old, see below; the laptop has the right ones.

Upload fails with "Verify Failed" (fixed Dec 22, 2026)
- This firmware is the first one over 1 MB (1,058,416 bytes). The H753's 2 MB flash is two 1 MB banks, and PlatformIO's `nucleo_h753zi` board uses OpenOCD's single-bank target, so everything above 0x08100000 is not written and the check fails.
- Fix in `firmware/platformio.ini`, already on the laptop: `upload_flags =` with the two lines `-c` and `set DUAL_BANK 1`. Keep it in every future package. After the fix the new firmware ran on the robot.

STM32 temperature showed 4785 degC (Dec 22, 2026)
- ST's macro `__LL_ADC_CALC_VREFANALOG_VOLTAGE` compares a 12-bit reading with the 16-bit factory value on the H7: the supply comes out 16 times too big. Don't use it.
- Fix in `chipTemp10()` in `src/comms.cpp` (own maths with the factory values, readings outside -40..150 degC skipped). Compiled and copied to the laptop; the value on the robot was not confirmed yet when this was written.

Music tab in Arcade (screen 2.4, Dec 26, 2026)
- Fourth tab: title, time, bpm and a small equalizer (real bands), previous / play / next / stop, volume, "LEDs", the list (own songs first, then the tunes, 3 per page, up / down). It controls the speaker on the Pi, not the buzzer; the Party tab keeps the buzzer songs.
- Pi -> STM32: `MU S <0 stop|1 play|2 pause> <position s> <length s> <volume> <flags: 1 = LEDs, 2 = speaker found> <number | -1> <title>` every second and on a change. `MU E <revision> <count> <number> <1 own | 0 tune> <title>` = the list, only when telemetry `"mr"` is not the Pi's revision.
- STM32 -> Pi: `EVT {"ui":"mus","do":"play|next|prev|stop|vol|leds|song","v":..,"r":revision}`. A tap on an old list is refused.
- Without the Pi: "Waiting for the Raspberry Pi". With old Pi files: "Run update_pi.bat on the laptop". Without a sound card: "No speaker found".
- Letters the font doesn't have are sent without accent; long titles end with "...".
- LVGL memory with all pages built: 119 KB of 181 KB at most in 2700 random taps. Not on the real screen yet.

## Screen 2.8: servo protection (Dec 27, 2026, only simulated)
- Box "SERVOS RELAXED" (current, limit, angles, button "Servos may move again") or "SERVO POWER CUT" ("OK, I have read it"). STOP and ARM stay free. It closes the face, but not during a run: there the face says it, the box comes in the menu. Two lines in Monitor > Log. Pictures and check: `tests/servo-guard/uiguard.cpp`.

## Banner "MOTORS OFF" (Dec 29, 2026, only simulated)
- When the current limit of the motors fires: red banner with current and limit, "ARM = go on", a red line in Monitor > Log. It closes the face, but not during a run: there the face says "Motors off: too much current". Check with pictures: `tests/workshop/build_ui.sh`.

## Screen 2.9: Calibrate, shared values, video shows (Dec 30, 2026, only simulated)
Mohamed asked: Calibrate instead of Rescue; what he changes on the web page must count on the screen too (claw open / closed); a slider for the lowest touch pressure; Arcade > Party with his video shows instead of the mood icons; a song as jackpot music, only Tetris left of the melodies.
- **Why the screen had other positions:** the page kept them only in the Pi's `config.json`, the screen, its dances and the face used fixed angles from `ui_config.h`. Now every value has **one owner** and the others follow:

| Value | Owner | How the other side gets it |
|---|---|---|
| Arm, claw and camera positions | Pi (Servos > Positions) | `POSES`, sent only when they differ from what the STM32 holds; kept in its EEPROM, so right without the Pi too |
| Win chance, 360s, spin power | STM32 (as before) | telemetry `sk`; the page's sliders follow it and send `SLOT` |
| Win song, lose song | Pi (`jackpot.song`, "" = Tetris; `jackpot.lose`, "" = funeral march) | `MU J` and `MU L` lines; the page and the screen change the same values |
| Lowest touch pressure | STM32 (screen settings) | only on the screen |

- **Calibrate (4th button of the rail):** Black, Green, Red, Silver, Camera (its position), each with its date and Undo; "Refuse bent lines" and "Only tilt and height"; floor map or camera picture (tap it), a ruler line with the length of the black line in view. First tap = "sure?", second tap = measure. It uses the same functions as the web page. Without the Pi or during a run it says so. Driven distance stays on the web page.
- **Rescue is gone from the screen.** Its arm buttons are in Tools > Arm (now 4 tabs: Status, Lights, Screen, Arm). Ball camera, GET and ABORT are only on the web page; STOP is always at the top.
- **Tools > Screen > Touch pressure:** slider 100 to 2000 and a live bar "now". It can't be set above 3/4 of the finger that sets it, so the screen can't lock him out. Way back from the web page: console, `TOUCHMIN 300`.
- **Arcade > Party:** his song shows, those with a video first. Tap = play, tap again = stop. Only with the Pi (his choice, saves flash). The moods stay on the web page (Music > Party).
- **Arcade > Jackpot:** three sliders, song (Tetris + his own songs), Buzzer, Claws dance. A song plays on the robot's speaker to its end, or until End party / STOP. If the speaker or the Pi doesn't answer within 2.5 s: Tetris on the buzzer.
- LVGL memory at most 126 of 180 KB in random taps. RAM 90.2 %, flash 61.4 % (own build with the same compiler version, not PlatformIO; the old firmware gives 90.1 / 60.9 % there and 89.7 / 55.7 % in PlatformIO).
- **Tested in simulation only:** `tests/touch-screen`: every new page looked at; the real `server.py` on a serial line to the real `ui.cpp`, `comms.cpp`, `show.cpp`, `poses.cpp`; web page in phone and laptop size; about 10,000 random taps and broken lines. Old tests again: servo channels, servo protection, motor limit, menu, Calibrate page.
- **To do on the robot (Mohamed):** firmware upload **and** `update_pi.bat`, reload the page. Then: measure min and max of the new shoulder servo and save the positions again (the arm buttons of the screen go to the saved positions now, not to the old fixed ones); change Claw open on the page, look at Tools > Arm; touch pressure with finger and pen; a video show from the screen; a jackpot with a song; calibrate Black from the screen.
- **Open:** real pressure numbers of his screen; the fake shows in the test were short, a long sharp video was not started from the screen yet.

## Screen 3.0: lose song (Dec 30, 2026, 02:00, only simulated)
Mohamed: choose the lose song too, and "Jackpot and page sounds" under the slot machine in Arcade.
- **Arcade > Jackpot** has two rows now, Win and Lose, each with < song >. The three slider rows are 26 px high now (30 before), everything else stayed. Without the Pi or the speaker the row says so ("no speaker: Tetris").
- **When the lose song plays:** after every lost pull, on the robot's speaker, from the start of the song until the next pull, End party, Stop or its end. It never stops music he has started himself, and never plays during a run. If it doesn't start within 2.5 s: funeral march on the buzzer.
- On the Slot tab the face doesn't cover the lever while the lose song plays (elsewhere it dances as always).
- **Protocol:** `MU L <0 = funeral march | number + 1> <title>`, events `{"ui":"lose"}` and `{"ui":"mus","do":"lose","v","r"}`; page ops `jackpot_song {song, which: "lose"}` and `jackpot_lose`. `scr` stays 9, older firmware ignores the new line. Tools > Screen shows "screen 3.0".
- **Tested in simulation only:** `tests/touch-screen` (`both.py ... lose`, `music`, `sync`, `page.py` phone and laptop, `uinew`, `fuzz3`). RAM 90.2 %, flash 61.4 % (own build).
- **To do on the robot:** firmware upload and `update_pi.bat` (the page alone works with `update_pi.bat` only).

## Screen 3.1: a video for win or lose (Dec 30, 2026, 03:30, only simulated)
Mohamed: "add the possibility to add a video too for the win or lose at the jackpot instead of only a song".
- **Arcade > Jackpot:** the arrows go through the tune, his songs (note icon) and his videos (film icon). A video = a song show with a video (`show.js`, `shows.py`), so every video from Music > Song show can be chosen too. The page has the same two menus plus "Add video", see `robot-page-game-ui.md`.
- **What you see:** first the reels (1.2 s after a win, 0.8 s after a loss), then the whole video with its sound, then the page that was there before. **One tap** ends it, sound too (in Party it is still three taps). It also comes when somebody wins or loses on the web page, also while the robot turns its 360s. Only the video, without lyrics or other scenes, whatever the show looks like in Party. A song chosen without its video shows the dancing face.
- **When not:** during a run, over music he has started himself (losing), without the Pi or the speaker (then Tetris / funeral march as before). Without its video (deleted, or not examined yet) the song plays alone.
- The music of the slot machine plays once now, also with Loop or Shuffle on.
- **Pi:** `jackpot.song_video` and `jackpot.lose_video` in `config.json` (a flag beside `song` and `lose`). A track that the slot machine started carries `slot` (`audio.play`), so the same song from the Music tab still has its normal show (`server.song_show`, `Show.film`).
- **Protocol:** `MU X <win with video> <lose with video> <this video plays now: 1 win, 2 lose>`, before `MU J` / `MU L` and when it changes; the event `{"ui":"mus","do":"win"|"lose"}` has `"f":1` for a video. `scr` is 10, Tools > Screen shows "screen 3.1". Older firmware ignores the line and plays the song.
- **Mistakes found on the way:** the time limit for "the song didn't start" could end at once (unsigned subtraction) or cut into a video shorter than 2.5 s, so Tetris played on top; when the Pi is late, the buzzer stops now as soon as the song comes; 12 s after a win the buzzer was silenced once more although the party had been ended by hand (`show.cpp`).
- **Tested in simulation only:** `tests/touch-screen` (`both.py ... film` three times, `lose`, `music`, `sync`, `shows`, `cal`; `page.py` phone and laptop with real MP4 files; `uinew`; `fuzz3` 2 x). LVGL at most 127 of 180 KB. RAM 90.2 %, flash 61.6 % (own build, not PlatformIO).
- **To do on the robot (Mohamed):** firmware upload **and** `update_pi.bat`, reload the page. Then add a short video for win and one for lose, win chance 100 / 0 to see both.
- **Open:** how smooth a sharp video is while the robot turns; videos from his phone (iPhone HEVC only works if the browser can play it).
