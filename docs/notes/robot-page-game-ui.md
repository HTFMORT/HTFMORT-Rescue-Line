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
- 3D robot = the CAD v16: arm v15 and the speaker box behind the control panel (white, as Mohamed prints it). 134,022 triangles, `robot.bin` 3.3 MB, made by script from the STEP files. Size without the arm unchanged: 210 x 308 x 213 mm. The pictures of the robot on the touch screen were made again from the same model (`firmware/src/ui_art.c`).
- The touch screen of the 3D robot is alive: it shows the face that is on the real screen (`Robot3D.screen(RobotFace.draw)`), or the menu picture `robot_menu.png`; dark without telemetry.
- Workshop: new first card "The robot's face" (`face.js`), see `screen-face.md`.
- Arcade: casino with 8 games, see `casino.md`.
- `update_pi.ps1` now also copies `see.py` and the folder `models`.
