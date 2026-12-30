# The robot's face on the touch screen (Dec 23, 2026, version "screen 2.3")

Firmware `src/face.cpp` + `include/face.h`, small changes in `ui.cpp`, `comms.cpp`, `ui.h`; Raspberry Pi: `pi/see.py` (camera, new), `pi/audio.py` (voice), `pi/server.py`, `pi/models/` (two small networks); page: `pi/static/game/face.js`. All copied to the laptop on Dec 23, the gym version (2.3) at 22:46. `config.h`, `motors.cpp`, `ui_config.h` not touched. Tested in the simulator and with made-up camera pictures only, not yet on the robot when this was written.

## When it is there
- During a run: at once (1.5 s after pressing RUN on the screen itself).
- After 30 s without a touch. Tools > Screen: "Face after" 10 s / 30 s / 1 min / 2 min / 5 min / never, and "Show it".
- Party: 4 s after the last touch. Jackpot: 1.7 s after the reels stop; afterwards the slot machine comes back by itself.
- **Three quick taps = menu** (Mohamed's wish on Dec 23, it was two: too easy by accident). Less than 0.65 s between two taps, wherever; long presses and stroking don't count; after the second one it says "One more tap!". The last tap can't press a button below it. STOP on the screen is therefore three taps away while the face is up; button A and switch 1 work as before.

## What it reacts to
- Run: start, steering (eyes follow the track outputs), green seen / left / right / double, corner, gap, line lost / found, ramp up / down, obstacle and going round it, stuck, goal, finished with time, lost, stopped, rescue zone, victim, carry, drop, exit. After 22 s of trouble-free following: sunglasses.
- Ball picking: aim, approach (eyes on the ball), grab, got it, missed.
- Driving from the web page, piston, arm (looks up / down), claw (the mouth copies it), ARM / DISARM, bump, shaking, lifting, motor driver lost, STOP, low battery.
- Music: the mouth sings every note of the buzzer song, lights and bars; speaker music from the Pi by its beat.
- Touch: poke an eye, tickle the mouth, stroke (purrs), poke too often (angry).
- Idle: 24 little acts. New: plays ping pong against itself with its eyes, scans the room (shows real battery and chip values), moustache disguise ("I'm Marcel"), counts sheep, takes off like a rocket, reads the rules, chases a laser dot, hums, snow in December and January. It remembers for a minute or two whether something good or bad happened (win, lost line, stroked) and looks glad or down. Gets tired slowly, asleep after 3 quiet minutes, backlight down to a quarter.
- The mouth moves when it says something (15 letters a second).

## The gym (new in 2.3; Mohamed loves the bench press, his record is 120 kg for one)
- **Bench press** (16 s, the most frequent act): bar, two red 25 kg plates on each side, "120 kg. One rep.", deep breath, down to the chest with the eyes following, stuck half way (red, shaking, sweat, "Hnnnnngh!"), up, "120! ONE REP!" with confetti, sunglasses. One in five fails: "Spotter? Anyone?", tips the plates off left and right, "Nobody saw that."
- **Curls** (ten each, the last ones hurt, "10... one more!"), then **Flex** (two robot arms from the corners, biceps pumping), **Push-ups** (hands on the floor, the face goes down between them, starts counting at 96).
- With music the first 16 beats are curls to the beat. A run that is faster than the best one since switching on: "41 s! New PR!" and both arms flexed.
- Remarks: bottle "Is that a protein shake?", banana "Pre-workout. Smart.", a bench "120 kg, please.", Monday is chest day.
- In every three quiet minutes it does each of them about once. A run, driving or the arm ends the gym at once; the camera never interrupts a lift.
- Sound on the loudspeaker: iron plates (`render_clang`), the grunt, a short sound for every number it counts.

## The 67 (Dec 26, 2026; Mohamed's wish, "like Mort and Vita")
- About 11 s: two open hands come up and go up and down in turn, the head tilts, "Six...", "...seven."; then the eyes become a gold 6 and 7, "SIX SEVEN!", confetti; sunglasses and a remark.
- Starts by itself like the other idle acts (3 of the 44 tickets when it is in a normal mood, 1 of 19 when it is happy, never when it is tired or sad), or with the button "67" in Workshop > Do something (`FA sixseven`). A run, driving or the arm ends it at once. Only the picture moves, never the robot.
- Code: `A_SIXSEVEN` and `GY_HANDS` in face.cpp; telemetry `"gy"` kind 5 (heights left and right in pixels, like the dumbbells); drawn the same in face.js; name in `ACTS` in see.py.
- Needs the new firmware AND the new Pi files. With the old page the live face would show push-up arms instead of the hands.
- Checked in the screen simulator and with a recording on the page only, not yet on the robot.

## The camera (`see.py`)
- Works only while the robot has nothing to do and the face is on the screen: no run, no pick-up, no party, tracks off, line preview off. In a simulated run the thread used 0.1 % of one core. No picture is kept or sent, faces are not recognised (only place and size).
- Notices: movement (the eyes follow), a waving hand, something coming close quickly or staying close (depth), lens covered / uncovered, light and dark (pupils, backlight half in the dark), a big coloured thing (the eyes take its colour), a black line on a light floor, one or several balls, being carried (gyro), faces (hello, bye, staring contest after 22 s), about 60 everyday things (cup, cat, phone, scissors, pizza ...). One reaction at a time, each with its own pause, things only once in 200 s. Now and then a remark if somebody is around.
- All sentences are in `LINES`, `COLOURS`, `THINGS` at the top of `see.py`: at most 36 letters, no accents.
- Its own moving LED modes and its own moving servos are taken into account (no false alarms).
- A face counts only if something moved there (patterns on the wall don't).
- The camera normally looks at the floor: to let it see faces, tilt it up (camera slider).
- Networks: YuNet (faces, MIT) and NanoDet (things, Apache 2.0) from OpenCV Zoo, licences in `pi/models`. Works with OpenCV 4.12 and 5.0; without the files everything else still works and the page says what is missing.

## The voice (`audio.py`, needs the loudspeaker)
- Not words: every letter is a short sound, same speed as the mouth, pitch and melody by mood. Special sounds: yawn, sneeze, hiccup, giggle, humming, purring while it is stroked.
- Silent during runs, while a song plays, in its sleep, and when nobody has been around for 2 minutes and no page is open; its own remarks at most every 9 s (at the gym every line is spoken). Uses the volume of the Music tab.

## On the web page
- Workshop, first card "The robot's face": the same face live, what it sees, what it said, a text field (it says it, line by line), 15 mood buttons, 8 buttons "Do something" (Bench press, Curls, Push-ups, Flex, Ping pong, Rocket, Count sheep, Scan the room; need firmware 2.3), switches: React to the camera / Recognise things / Remarks now and then / Voice on the speaker (saved in config.json, "face").
- The 3D robot shows the live face on its own screen (Robot and Line tab); the menu picture when the menu is on the robot's screen.
- The casino in the Arcade tab makes the face glad or sad (win, lose, big win).

## Lines Pi -> STM32 (only when telemetry has `"scr"` >= 3, those marked * >= 4)
- `FC <word> [number]` on every change within 0.05 s, repeated every second. Words: table `WORD` in face.cpp, made by `face_word()` in server.py. Directions: -1 left, 1 right, 2 both.
- `FB <x 0..100 | -1> [cm]` ball in view, `FS <bpm | 0> <ms to the next beat>` speaker music, `FH` somebody opened the page.
- `FG <x | -1> [y] [strength]` * the eyes go there (0..100). `FL <brightness 0..100> [1 = winter]` *.
- `FX <look> <ms> <effects | -> [#rrggbb] [text]` * a reaction. Looks: calm happy laugh content love stars focus brave angry sad worried surprised scared dizzy sleepy asleep bored smug curious effort whee money dead ouch green glad down. Effects: letters, list in `see.py`.
- `FW` * show the face now (only if nobody has touched the screen for 8 s and "Face after" isn't "never").
- `FA <bench | curls | pushups | flex | pong | rocket | sheep | scan>` (`"scr"` >= 5): do this now. Waits up to 10 s for the face, ignored in a run or a party. Op of the page: `face_act`.
- STM32 -> Pi: telemetry `"fc":[on, look, pupil x, pupil y, mouth, sunglasses, colour]`, `"pty":1` while a party or spin is going; `EVT {"say":"text","m":look}` when it says something by itself, `EVT {"snd":"purr"}` while it is stroked, `EVT {"snd":"clang"}` weight plates; `"g":1` in a "say" = at the gym. Telemetry `"gy":[kind, y, tilt, plates left x10, plates right x10, hands %]`: 0 nothing, 1 barbell, 2 dumbbells (heights), 3 flexed arms (pump %, in the picture %), 4 push-ups (down %, in the picture %); the page draws the same.
- Older Pi software: the state is guessed from the VIS lines (slower).

## Dancing to songs (firmware 2.4, `beat.cpp`, `songFace()` in `face.cpp`, Dec 26, 2026)
- 10 dances: bounce, headbang, cool, sway, robot, stars, gym (dumbbells), hands up, singer, party. Each changes its moves every 16 beats (3 variations). Eyes, mouth, notes and bars have the two colours of the song; the bars show the real sound (8 bands). Quiet part = smaller moves, after a break it jumps back in.
- What sits on the beat (`onBeat_[]`) is added on top of the springs, so it is exact; the looks still glide.
- **Beat, bass hits and drops (Mohamed's wish, Dec 30, 2026):** `punch()` in `face.cpp`, on top of every dance. Every beat: the whole face jumps at you and lights up for a moment. Big bass hit: it ducks 0.12 s before, then eyes and mouth fly open, it shakes, a ring runs outwards, the sunglasses hop so you see the eyes. Drop (the bass comes back after a break): it holds its breath for 0.65 s, smaller and trembling, then the same bigger, with two rings and confetti. The eyes change their shape at once then, not behind closed lids. It starts 20 ms early because the screen needs a moment.
  - Simulated with 15 songs: at most 3 flashes a second, 50 to 112 KB per picture (same song in all 10 dances: 57 to 109 before, 88 to 118 now), leftovers as before (single pixels), 9 runs with damaged lines without an error. RAM 89.9 %. The small face on the web page (`face.js`) doesn't have the punch yet.
  - While a song plays that the Pi knows, the camera leaves the face alone (`dancing()` in `see.py`): before, a reaction to something the camera saw (or to the moving light of the LEDs) covered the dance for up to 12 s. The buttons on the page still work.
- **"The face is spamming" (video of Dec 30): solved.** After 3 quiet minutes it fell asleep, and the check for waking up was true at once (`idleT > sleepAt - 200` with a `sleepAt` that never changed). So it fell asleep and woke up every 1.2 s: blink, brows up, "o" mouth, for ever. An old mistake. Now it remembers when it fell asleep (`sleptT`) and wakes only when something happened after that. The same loop came up in the simulator before the fix (100 times in 100 s), not after it.
- `FM <dance> <rrggbb> <rrggbb> <bpm> <energy 0..100> <leds 0|1|2> <seed> [<volume 0..100>]` twice a second, `FM -1` = over (leds 2 = the sync test, see `music-speaker-war-tabs.md`). `FK <number> <ms> <strength> [<ms> <strength>]` = the next two beats (number / 4 = a bar). `FV <8 hex digits> [<number> <ms> <power>]` = 8 bands, about 20 a second, and from 0.7 s before it the next big bass hit (power 1..99, 100 = drop; since Dec 27 for the LEDs, since Dec 30 for the face too, older firmware skips it). Only when telemetry has `"scr"` >= 6, then no `FS`. No `FM` for 1.2 s = the music is over.
- The way of these lines: `comms.cpp` -> `Ui::onFace()` -> `Beat::onLine()`. The branch in `Ui::onFace()` was forgotten at first and only found because the simulators called `Beat` directly. They use the real way now.
- Telemetry `"dn":[dance, beat x 1000, bpm, energy %, seed]`: the page draws the same dance (`face.js`).
- With the Music tab open the face comes up 6 s after the last touch, once per song. Closed with three taps it stays closed until the music is over.
- LED strip: `lights.cpp`, 13 effects + rave after a break, see `music-speaker-war-tabs.md`. At most 3 flashes a second.
- Three beats are kept in a queue (`beat.cpp`), so a line that comes early doesn't delete the beat that is still on its way.
- Drawing: 57 to 96 KB per picture (the old song face had 113). 0 of 2830 pictures with leftovers.

## How it draws
- Not LVGL. Expression = target values, every value moves on a spring, shapes from distance formulas, painted in 16 x 8 pixel tiles; only tiles whose checksum changed are sent.
- One picture is split into slices: during a run at most about 2-2.5 ms per loop (estimated by running the ARM code in an emulator), at most 55 % of the time, about 15-20 pictures/s; idle up to about 30, party about 15.
- LVGL keeps running under it (log, charts) with drawing switched off.
- `display.cpp`: pixels go through the SPI's FIFO, 4 bytes at a time (`TFT_FAST 1`), about twice as fast at the same 30 MHz clock; also used by the menu. **If the picture is wrong: set `TFT_FAST` to 0.** A time-out falls back to the slow way by itself.
- The barbell is the biggest thing it draws: about 70 KB per picture, so roughly 20 pictures/s there.
- `Tp` = time of the frame before: one-time events compare with it (`t >= x && was < x`). Before 2.3 some lines or sounds could come twice or not at all.
- Songs from the speaker: the Pi sends the beat every second; before 2.3 the beat counter started again each time, so the face only nodded. Now it goes through all seven dance scenes.
- SPI1 really runs at 30 MHz (120 MHz / 4), not 40.
- RAM 80 %, flash 54 % (Dec 26). Setting kept in `Settings.pad[1]` (steps of 5 s, 0 = 30 s, 255 = never).

## Song show (screen 2.5, Dec 26, 2026)
While a song with a show plays, `stage.cpp` puts words over the face or draws a scene instead of it. Without a show the face is unchanged (2000 pictures compared). After a change of the face, build `show.wasm` again. See `song-show.md`.
