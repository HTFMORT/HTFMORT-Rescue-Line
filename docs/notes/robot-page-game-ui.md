# Robot web page, game style (Dec 22, 2026)

Files: `pi/static/index.html` (structure), `pi/static/game/` = `game.css`, `app.js` (all logic), `robot3d.js` (three.js bundled, works without internet), `robot.bin` (replica from the CAD, 1:1 in mm), Chakra Petch fonts, `classic.html` = the previous page (http://<pi>:8080/game/classic.html). `server.py` serves them at `/game/<name>`. `update_pi.ps1` now copies the whole `static` folder.

- Tabs: Robot, Line, Drive, Rescue, Workshop, Arcade (keys 1-6), later Music and War. ARM, STOP, battery, Pi CPU, STM32 temperature always on top. The camera and the servo panel move to the open tab; the camera streams only while visible.
- Line tab: the floor map lies on a 50 mm grid in front of the true-size robot. Views 3D / Top / Side / Camera, Sizes, X-ray. The map is placed so that the CAD lens (136 mm ahead of the turning centre) matches `cam_y_mm`; distances count from the robot's front edge (150 mm ahead of the turning centre).
- 3D arm: shoulder from the servo angle (taught pick pose = 48.6 deg down, 1:1), claws from the taught open / closed poses. The piston has no position sensor: always drawn retracted. Tracks roll with the motor outputs.
- New data: the server pushes `{"type":"pi"}` every second (CPU total + per core, temperature, memory, clock, fan, disk, supply warning, addresses). Firmware telemetry has `tc` = STM32 chip temperature in 0.1 degC (`comms.cpp`, needs a firmware upload; until then the page shows "not sent").
- Opening Rescue switches the line preview off (the camera can't look for balls while it is on).
- Checked: every button, slider and list of the old and the new page pressed by script, same commands sent.

Live graphs and animations (Dec 22, 2026, late evening). Mohamed loves this design: add to it, don't restyle it.
- The four graphs (current, battery, temperatures, Pi CPU, last 2 min) are also on the Line tab, Run. There they have marks for green square, corner, line lost, obstacle, and a lighter background while the run is on. One point per second: battery = lowest, current = highest value of that second; the end of the line is the value right now. Kept in the browser since the page was opened, not saved.
- Animations that show real data: rings on the stage amber = armed, sparks faster with the motor current, light under the robot = colour of the LED strip, replica leans with the tilt used by the line follower (over 2.5 deg), floor grid runs under the tracks, frame colour of the map = state of the run, sign over the map at each event, moving light round the RUN box while the run is on.
- "Effects" button on the Robot page (next to Sizes) switches the animations off, per device (localStorage `htf_fx`); off by default only when the device asks for reduced motion.

Dec 23, 2026, evening (copied to the laptop at 20:36, checked in the simulator only when this was written):
- 3D robot = the whole robot v18 since Dec 30, 2026: arm v15 on the old base, camera support v15, blue claws, side plates, front face, speaker box. 157,780 triangles, `robot.bin` 3.7 MB. Same format and pivots as before; one new colour "claw" in `robot3d.js`. `robot_top.png`, `robot_menu.png` and the robot pictures in the firmware's `ui_art.c` were made again from it (only these pictures changed, not the icons). Made by script from the STEP files: `tests/robot-model` in the pack and on GitHub. Size without the arm unchanged: 210 x 308 x 213 mm. The pictures of the robot on the touch screen were made again from the same model (`firmware/src/ui_art.c`).
- The touch screen of the 3D robot is alive: it shows the face that is on the real screen (`Robot3D.screen(RobotFace.draw)`), or the menu picture `robot_menu.png`; dark without telemetry.
- Workshop: new first card "The robot's face" (`face.js`), see `screen-face.md`.
- Arcade: casino with 8 games, see `casino.md`.
- `update_pi.ps1` now also copies `see.py` and the folder `models`.

## SHUTDOWN in the console (Dec 27, 2026)
- **Why:** button B (power button of the Pi 5) pulled out while Mohamed was unscrewing the decks. He wants to type SHUTDOWN in Workshop > Console instead.
- **How:** `server.py` catches the word (alone on the line, small letters work too), the STM32 never gets it: no firmware upload, no change to the page's files. `Panel.shutdown()` first ends dance, run, ball collecting and a recording and sends STOP (at most 3.5 s, then it goes on anyway), answers the page, and 0.5 s later calls `sudo -n /usr/bin/systemctl poweroff`. If that is refused, a red line says the Pi is still ON.
- **The servo power is not cut** (no ESTOP, no ARM 0), so the arm doesn't drop while nobody holds it. The STM32 stays armed without the Pi until STOP on the screen, button A or battery off. The answer says so when it is armed.
- `pi_setup.sh` (run by `update_pi.bat`) adds `/etc/sudoers.d/090_htfmort-shutdown` for this one command, only if sudo asks for a password on the Pi. It prints "SHUTDOWN in the console: allowed".
- `--sim` never switches anything off.
- Battery off: when the Pi's light is steady red (green blinking = still writing). Start again: main switch off and on, the Pi 5 starts by itself when it gets power.
- Loose wires of button B: open they do nothing. If they touch each other it is a press: menu or shutdown while running, hard power off if they stay together, start when it is off. Tape each end alone.
- **Tested in simulation only:** `tests/shutdown` in the pack (server with a stand-in sudo, the setup block with a stand-in sudo, the page in phone and laptop size). Not tested: the real Pi really going off.

## Protection and Shoulder limits (Dec 27, 2026, only simulated; since Dec 29 in Workshop > Servos, see the last section)
- Below "Relax all": current limit (0.5 to 6 A), current now, highest that lasted 1 s, highest peak, "Measure again", "Current logs"; shoulder "Min = angle now", "Max = angle now", "Clear", and a warning that lists poses outside. When it fires: red line at the top, red box with the reason and "Servos may move again". Old firmware: "needs the new firmware". Details: `hwtest-firmware.md`, last section.

## Drive > Encoders (Dec 28, 2026, only simulated)
- **Why:** Mohamed wants to see the encoder readings on the Drive page. Before they were only one line on the Robot page (still there).
- **Where:** own panel under the camera on the laptop, under the pad on the phone. Left = M1, right = M2 (`chOf`). Files: `index.html`, `app.js` (`renderEnc`), `game.css`. No firmware or `server.py` change, the numbers (`enc`) were already sent.
- **Rows:** Reading = total of the motor driver as it comes (M1 goes down driving forward). Since zero = counts since "Set to 0" or since the page was opened. Driven and Speed = + is forward, counts x `enc_mm` from the line settings (0.0859, calculated, not measured). State = counting / no counts yet / no signal (motor on for 1 s without a count) / motor relay off / driver: no answer / no data.
- M2 shows its 0 in grey, no way and no speed, "no signal", and a line that says why. The right track reckoned from M1 + gyro is **not** shown: `line.py` only has it during a run.
- "Set to 0" works on this page only. The driver's counters and the line program are not touched. A power cut of the motors (reading starts at 0 again) doesn't change "Driven".
- The direction is learned: M1 starts as "forward = minus", 5 to 15 cm of driving confirm it or turn it round.
- **Tested:** `tests/encoders` in the pack: the server's simulator with encoders like on the real robot, Chrome in phone, laptop and tablet size, no console errors. Not on the real robot.
- **Open:** measure `enc_mm`: Set to 0, drive exactly 1 m straight without slipping, mm per count = 1000 / "Since zero" (without the minus). Then set `enc_mm`.

## Channels (Dec 29, 2026, only simulated; now in Workshop > Servos, see the last section)
- Below the shoulder limits: one field per servo (CH0 to CH15), "Save channels", "Undo". Small text at the right: saved on the robot / start values / not saved yet / switch ARM off to save / two servos on CH7 / needs the new firmware. Files: `index.html`, `app.js` (`buildChannels`, `renderChannels`, `moveSvLast`), `game.css` (`.chg`). Details: `hwtest-firmware.md`, last section.

## Workshop: all settings in one place (Dec 29, 2026, only simulated)
- **Why:** Mohamed: "it is all spread away without organization". He wants channels, min and max, current limits and the arm positions in one servo tab in the Workshop, and the rest sorted too.
- **Two parts since Dec 29, 02:30** (Mohamed about the first version with five: "when these were together in one page it looked better"). Same `.subs` buttons as in Rescue and Line, the page remembers the last one, `htf_shop`:
  - **Servos:** sliders, Positions (the old "Arm poses"), Min and max of all four servos (type degrees or "Now"), Current limit of the servos, Channels, Any servo channel.
  - **Workshop** (opens first): everything else on one page in the old order: face, LED strip, status LEDs and buzzer, Yahboom channels, I2C scan, Motor current limit (new), console with a Logs button.
- **Moved:** Arm poses, Protection, Shoulder limits and Channels were in Rescue > Arm (and in the same panel on Drive and Line). Drive, Line > Camera & arm and Rescue > Arm keep the sliders, Relax all, the red box when the protection fires and a button "Servo settings".
- **Stayed on purpose:** Pickup spot and Test grab (Rescue, need the camera picture), Save tilt / Save arm pose (Line, step by step with the floor map), piston, max speed and encoders (Drive), grab sequence (Rescue > Approach), everything with music (Music).
- **Red line at the top and a banner** when the motor limit fires. Positions outside min and max are listed for every servo. Old firmware: "needs the new firmware".
- **Fixed on the way:** on the phone, Home and Relax stood above the slider in a column. The phone rule for `.ctl` in `casino.css` was meant only for the slot machine.
- The red marker in the side bar stood on the wrong button after loading, until the next click (placed before the font arrived). It watches the buttons now.
- **Files:** `index.html`, `app.js` (`buildLimits`, `renderLimits`, `renderMotGuard`), `game.css` (last lines). `[data-go="tab:part"]` opens a part directly.
- **Tested:** `tests/workshop/page.py` in Chrome, phone and laptop size, no console errors. 55 buttons and sliders pressed in the old and the new page: they send exactly the same.

## Calibrate tab (Dec 29, 2026, only simulated)
- New tab after Line, key 9. Calibrate green, the straight line calibration, the colour sliders and Camera position moved there from Line. The stage `#slotLine` travels between both tabs (`[data-stage]`, `LNTAB()`). Nine tabs on the phone: a little smaller text in the bar. Everything else: `calibration.md`.

## Same values on the page and on the touch screen (Dec 30, 2026, only simulated)
- Slot card: the three sliders follow the robot (`tel.sk`) and are changed there with `SLOT`, 360s 0 to 5, spin power 30 to 90. Before, the page had its own.
- "Win song" = Tetris + his own songs, saved on the Pi, the same choice as on the screen (Arcade > Jackpot). The other melodies are gone from there. When the robot's speaker plays it, the phone stays quiet. Stop on the slot card stops it too.
- Positions saved in Workshop > Servos reach the screen by themselves in under a second. Details: `touch-screen-ui-v2.md`, last section.
- **Files:** `index.html`, `app.js`, `casino.js`. **Tested:** `tests/touch-screen/page.py`, phone and laptop size, no console errors.

## Lose song, "Jackpot and page sounds" in Arcade (Dec 30, 2026, only simulated)
- The plate moved from Music to Arcade, right under the slot machine. It has a "Lose song" too: funeral march or one of his own songs. Funeral march = as before, 3 seconds on the device. His own song = on the robot's speaker until the next pull or Stop, the device stays quiet.
- "Sounds on this device" is for the whole page (all games, War, Music), but its switch is there now.
- **Files:** `index.html`, `app.js`, `casino.js` (it looked for the first `.tune` plate, now for the one with the sliders). Details: `touch-screen-ui-v2.md`, last section.

## Win and lose video (Dec 30, 2026, only simulated)
- "Jackpot and page sounds": the menus Win and Lose have the tune, "Songs" and "Videos". **Add video** beside each takes a video from this device: its sound becomes a song, that song gets a show with nothing but the video, and it is chosen at once. Keep the page open meanwhile, the line below tells how far it is.
- The video plays on the robot's screen with the sound on its speaker, not on the page. The next pull or Stop ends it. A video needs sound and at least 1.2 s. The same file twice stays one song. It is also in Music > Your songs and Song show, and can be renamed or deleted there.
- **Files:** `index.html`, `app.js` (`slotFilm`, `slotVideo`, `winSongs`), `show.js` (`clip`, `window.Shows`). Pi side and screen: `touch-screen-ui-v2.md`, last section.
