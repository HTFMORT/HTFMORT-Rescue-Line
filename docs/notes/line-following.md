# HTFMORT – competition line following (RoboCup Rescue Line 2027)

Companion to hwtest-firmware.md (firmware modules, protocol, Pi panel).
## Status (2026-12-16): package HTFMORT_line.zip, not yet on the robot
Built while the user was away from the laptop (bridge offline); delivered as a zip + README_LINE.md. Rules used: RCJ Rescue Line 2027 final (https://junior.robocup.org/wp-content/uploads/2026/11/RCJRescueLine2027-final.pdf).
- Start/stop: DIP switch 1 (OFF→ON start, ON→OFF stop = the rules' single start/stop switch; telemetry value debounced over 2 lines + firmware `EVT {"dip":n,"v":0|1}`), RUN on the page (new "Line following" card) or on the screen dashboard (buttons now ARM / STOP / RUN / 777, RUN shows the state from `VIS ... RUN-<state>`, sent every 0.5 s by `screen_status()`). STOP/ESTOP, manual DRIVE/STOP/ARM/TURN/JACKPOT from the page, button A during a turn stop it; closing the page does not. Ball lock refused during a run.
- Firmware: `turn.cpp/.h` = `TURN <deg> [max%] [min%]` (+ = right): IMU closed loop at 100 Hz, power min..max scaled by remaining angle, stops early by rate × coast time (learned), settles 300 ms, corrects if > 4° (max 3), learns the IMU yaw sign on the first 8°, timeout 1.5 s + 30 ms/°; `EVT {"turn":"done|timeout|fail|cancel","want","got","ys","ms"}`. Cancelled by STOP/ESTOP/DRIVE/ARM 0/RELAY 1 0/button A/motor watchdog. `config.h`: only `YB_WIRE Wire2` changed (user moved the Yahboom to I2C2). Builds: RAM 73.7 %, flash 23.8 %.
- `pi/linevision.py`: bird's-eye map (robot frame mm, x right, y forward, origin = turning centre) by remap from camera geometry (`cam_x_mm` 70, `cam_y_mm` 30, `cam_h_mm` 190 (depth measured ~191 mm), `pitch_deg`, `roll_deg`, `yaw_deg`), 4 mm/px, x ±200, y 40..380. Black = V < min(black_max_v 120, black_ratio 0.5 × per-row floor brightness), minus green/red; line under the robot = component in the 50 mm entry strip closest to last frame; BFS from its nearest rows; exits where it leaves the box (±90 × 170 mm, also through the side of the view at a corner); steering target `look_mm` 60 along the path; "end" (with `edge` flag when it leaves the view) and gap look-ahead. Green squares 0.3–2.8 × 25² mm²: "before" if black within 32 mm beyond them, side L/R vs the line, crossing y; cut off by the view edge → "?". Red strip at any angle (minAreaRect thin 8–70 mm, long ≥ 110 mm) near the path. Silver = grey/shiny band (S < 50, 1.3 × black thr < V < 0.88 × floor) across ±110 mm, 10–70 mm deep, no black beyond. Obstacle from depth every 4th px (height > 90 mm, within 110 mm of `front_mm` 120, ±100 mm, neighbourhood ≥ 4 to reject stereo noise). Self mask: tall things < front+100 mm in the first 6 depth frames. `calibrate_straight()`: robot centred on a straight line → pitch (line width constant with distance), yaw (line straight ahead), cam_x (line at x 0); sim tests recover pitch ±0.7°, yaw/cam_x exact; width reads ~3 mm wide (blur).
- `pi/line.py` LineRunner: odometry from commands with the firmware ramp (400 %/s) + TRACK_MIN shaping, `speed_mm_s` 300 at 100 % real, learned from crossings/red strip moving in the picture (median, 0.6–1.6×); camera latency 0.07 s compensated; steering = PD on target angle (kp 1.3 real %/°, kd 0.06), spin on the spot above 55°; green squares: decide when the crossing is ≤ 35 mm past the view's near edge (≥ 2 frames per side, side counts only if ≥ 0.35 × the other), drive on until the crossing centre + 10 mm is under the turning centre, TURN ±90 / 180, squares ignored for 150 mm; sharp bend lost from view while turning → keep spinning that way; real line end → gap (IMU heading hold, ≤ 320 mm) → search (30° steps ±90°, back 100 mm, again) → "lost"; obstacle (2 frames) → turn 90 out, 200 mm, turn back, 380 mm, turn in, drive to the line, turn back; ramps by tilt (axis/sign settable); red → stop with the strip 30 mm ahead of the turning centre, wait 6 s, "finished"; silver → evac "try" (FIRST VERSION, untested: victims via Collector, green/red corner by colour, release sequence, exit by turning in 30° steps) / "stop" / "off". Strip and square sightings only count while heading the same way (± 25–30°). Per run: `pi/logs/line_<date>.csv` + pictures of key moments in `pi/logs/line_<date>/`. LEDs white during runs (`lights`), TELEM 50 ms during runs.
- `pi/simfield.py` + camera.SimWorld fields `f_tour f_curves f_cross_L f_cross_R f_cross_S f_dead f_gap f_obst f_silver` (with boxes in depth, 35 % depth holes); SimLink has TURN, IMU yaw from the sim world and `SIMDIP <n> <v>`. Regression (sim, camera 55° down): all 8 courses finish, max off-line 25–40 mm (99 on f_tour at the corner, ~220 = the planned obstacle detour), goal stop 5–20 mm; also OK with the pitch set ±5° wrong, camera at 45° / 65°, speed 55.
- Pose `cam_line` (camera tilt for line following) added; page card: RUN/STOP, state, stats, bird's-eye map (`/cam.mjpg?view=line`), Preview (line vision without driving), sliders (driving / seeing / camera position), Save tilt, Calibrate, Defaults (keeps camera position).
- Not tested on the real robot yet: real colours/reflections of the tape under the LED light, the robot's own parts in the map, real speed mm/s, TURN on the real IMU, obstacle detour sizes, evacuation zone.

## Update 2026-12-17
- Settings guide for tuning at home (every slider: label, config key, default, what to change, tuning order, symptom table): `pi/static/guide.html`
- Touch fixed: the XPT2046 reads came back with bit 12 set (every value +4096), so all touches were rejected by the range check. `readChan()` now masks to 12 bits; touch detection is pressure-only (T_IRQ only in the diagnosis), calibration crosses at (40,40) (280,120) (160,200), 8 samples, up to 3 automatic retries. User confirmed calibration works.
- Pi address on the screen: the server's `net_status()` sends `NET <kind> <ip> <name> ...` every 5 s (kind ap / wifi / eth from `ip -4 -o addr` + nmcli; "NET none" with no network). Dashboard shows it under the status chips (takes turns every 3 s if more than one), System page lists all as http://<ip>:8080. Delivered as files (laptop offline): firmware src/ui.cpp, src/comms.cpp, include/ui.h, pi/server.py. Not yet committed to the laptop or uploaded.

## Update 2026-12-20: green crossings
- Problem seen on the real robot: approaching a green-marked T, the steering target (the exit with the smallest angle) was on a branch, so the robot cut towards it before the decision, and `_cross` kept steering towards it (±20°); the relative TURN 90 then ended ~50–60° from the new line (sim reproduced: −47..−53° / +99..+118° instead of ±90).
- `linevision._stem()`: the straight piece of line the robot is on, scanned row by row from the bottom until the black gets > 1.7 × the line width (crossing) or jumps > 25 mm (bend); rows next to green squares skipped (the green's dilated mask eats the line edge and skewed the angle by ~4°). Fit x = a + b·y; `obs["stem"]` = ang, len, target at y_near + look_mm. Drawn as a cyan line on the map / camera view while used.
- `line.py`: once a "before" square is seen (until the decision), and during `_cross`, it steers only on the stem (≥ 30 mm visible) and records the line's IMU heading (yaw + stem angle, frames with ≥ 60 mm of stem); with less in view it holds that heading. The turn is ±90 / 180 minus how far the robot points off the line (≤ 35°).
- IMU yaw sign saved in config.json `imu.yaw_sign` after the first TURN, so later runs know it from the start (first run: vision-only stem steering, no heading correction).
- Sim fields `f_T_L`, `f_T_R` added (T without straight on). Sim results: turns 86–89° on T and X crossings from 5 start offsets/angles (±30 mm, ±8°); all 11 fields still behave as before (f_silver stops at the strip as before with evac off).
- Follow-up same day: the robot then turned ~10 cm early. Cause: `cam_y_mm` (camera ahead of the turning centre) was still the simulator's 30 mm; Calibrate can't measure it. v14 CAD: OAK-D lens (front face centre) at 136 mm ahead of the tracks' contact centre (contact y −62..90, road wheels and sprockets agree), 57.5 mm left, 183 mm high, front edge ~150 mm. With 30 mm everything looked ~106 mm nearer: green turns, goal stop (~110 mm early in sim) and obstacles were early. `server.py` `_migrate_real_robot()` (not in --sim / --fake-camera, once, flag `migrations: ["cam_y_v14"]`): cam_y 30 → 136, map_y0/map_y1 40/380 → 146/486 (the real view is ~207–520 mm), front_mm 120 → 150, only where still at the old defaults. Defaults button now also keeps map_y0/map_y1/mask_y/front_mm. Calibrate's "nearest floor" warning now relative to front_mm + 120. `_gap` now checks for obstacles (with the far view, a box hiding the line looked like a line end first → gap → lost).
- Sim with the real camera position (−57.5, 136, 183 mm, 45° down): cam_y 30 → turn 85 mm before the crossing; 136 → turn 11–28 mm past it (cross_offset 10 + coast); all 11 fields finish as before (f_silver stops with evac off). Original sim geometry still passes.
- Interactive settings guide (replaces the Docs one for everyday use): `pi/static/guide.html`. Live top/side view of camera view, box, target, turn point and obstacle zone (robot values: pitch 45, h 180, cam_y 136, cam_x −62); steering playground (same steer rule, 70 ms latency, sharp-bend / gap / search like line.py); black-threshold and green swatch demos; crossing steps; symptom finder; every setting with default/robot value. Playground finding: at pitch 45 (floor from ~202 mm) the robot cuts 90° corners by ~14–18 cm and needs searches; at ~60° (floor from ~146 mm) ~8 cm and no search.
- The same guide is served by the Pi at `http://<robot>:8080/guide` (`pi/static/guide.html`, route in server.py, link "Interactive settings guide" in the Line following card; update_pi.ps1 copies it). Opened there it connects to `/ws`, starts from the robot's config (incl. camera, map/box, speed_mm_s, track_min) and a bottom bar lists changes and sends them with op `line_set`; camera keys (pitch, cam_h, cam_x, cam_y) are shown but never sent. The claude.ai copy can't reach the robot (CSP + https→http) and says so.
- Obstacle vs wall (2026-12-20): rules 3.5.4–3.5.7 / 3.3.4 (obstacles ≥ 15 cm, on the path, ≤ one tile; line ≥ 10 cm from walls and from obstacles not ahead of the path; no colour rule; evac walls any colour except red/green/black). `linevision._obstacle_kind()`: the whole tall depth component the corridor hit belongs to → width (3–97 % of X), foot (5 % of Y), colour from the aligned RGB (median S/V), line_in = the robot's line component within `obst_line_mm` 70 in front of the foot over its width (None if < 25 mm of that floor is visible). kind: wider than `obst_wall_w_mm` 350 → wall; line_in → obstacle; no line → "aside"; floor not visible → white (S < `obst_white_s` 50, V > 100) = wall, else obstacle. Runner keeps the last line/width-based decision for 0.8 s over a colour-only one; ignored things logged as "wall" events; map text "WALL/NOT ON LINE … ignored (why)". Sliders "Wider than this = wall mm", "White = wall below saturation". Sim: boxes have colours (WOOD/WALL), fields f_wall (line turns 11 cm before a white wall), f_aside (block ahead at a bend, off the line), f_obst_white. Results with real camera position: f_obst and f_obst_white detoured (both "on the line"), f_wall and f_aside no detour (old code tried to go round the wall); other fields unchanged.
- Stuck in a turn (2026-12-20, real robot sat in FOLLOW with tracks L/R 0 / 47 cmd and mm/s @100 % at the 180 floor): one-track turn too weak to drag the stopped track, same picture → same command forever. `_stuck_turning()` (in `_follow`): a clear turn command (real |L−R| ≥ 25, max ≥ 45) for 0.8 s with gyro change < 3° → `_unstick()`: TURN 20° on the spot with min power 55 then 85 (`_turn(deg, max_pct, min_pct)`, result in `last_turn`); still < 5° → abort "stuck: it doesn't turn even at full power". Sim: env SIM_PIVOT_MIN (one-track stall below that real %) → detected and recovered on f_curves. Also `/logs` on the Pi: list of runs with CSV + pictures (`/logs/line_<date>.csv`, `/logs/line_<date>/<pic>.jpg`), linked from the Line following card. Noticed in the screenshot: a false bright-green "R" on the bluish-looking white floor.
- Calibrate failed on the real robot ("the line must run from the bottom of the picture well up into it") while the map saw the line fine: calibration's own black mask had `S < 120`, and under the cold light the tape looks dark blue (S ~155). Now it uses the map's rule (per-row floor × black_ratio, black_max_v, minus green/red, robot self-mask) and the error says how tall the longest dark piece was. Sim with a blue-tinted picture: old fails with that exact message, new calibrates (pitch 44.9, cam_x −57, h 182).
- Guide now has an interactive part for every slider: 90° turns (model of turn.cpp: max/min power, 45° ramp-down, coast learning, 4° corrections, +10 % stall boost; floor resistance slider), ramps (rough model: up/down speeds, Ramp above), gaps (sees across gaps up to ~115 mm with the far camera; else drives up to gap_mm), obstacles (height threshold chart, obstacle/wall decision flow, detour planner with the CAD footprint 194 × 275 mm: with out 200 / past 380 the real robot hits a 150 mm block while turning back; needs past ≥ ~580), red swatches (dark brown wood can pass as red), distances (speed_mm_s vs real, learning clamp 0.6–1.6×), goal wait (5 s rule), plus yaw/roll in the camera drawing and light brightness in the black demo. All of them are in the robot link (obst_side as a string).
- Calibrate green (2026-12-20): button in Seeing → op `green_calibrate` → `LineVision.calibrate_green()` on the bird map: loose greenish blobs (H 25–100, S ≥ 35, V ≥ 25) the size/shape of a 25 mm square; best = most saturated × closest to hue 60 × closest to 625 mm²; squares = blobs within ±10 hue and ≥ 0.6 × its saturation (others "ignored" and kept out). green_h = square hue p2..p98 ± 8 (25–100); green_s = floor's in-range S p99.5 + 8, 30 % of the way to 0.75 × square S p10, raised by 5 while other square-sized green spots remain; green_v = 0.3 × square V p5 (15–120). Saved straight to config. With Lights on the server switches the LEDs to the run light for 0.8 s while measuring, then restores them. Sim: blue-tinted picture + teal smudge (like the real false "R") → defaults see the smudge as a square, calibrated values don't. Guide: green demo with "Calibrate on the sample" and the button in Buttons.
- Beeps (setting `beeps`, toggle "Beeps" in Seeing): green decision 1800 Hz 120 ms (turn) / 700 Hz 700 ms (dead end), red strip 1000 Hz 150 ms + 1500 Hz 350 ms, played in a background task (`_beeps`). Green before red: `_green_cross_y()` (pending "before" squares + `self.mk`), `_goal_check` ignores red sightings at or beyond (≥ crossing − 20 mm) a green crossing and logs "red_skip". Sim fields f_T_red (red on the other branch) and f_X_red (red just past a + crossing): both turn and finish on the right branch (the old code did too in the sim with the right camera numbers; the rule is a safeguard). Page responses now Cache-Control no-cache.
- Turn point overshoot (real robot, 2026-12-20, 6 run logs read from /logs): with Turn after crossing −60 the robot stopped (by its odometry, which agreed with the crossing moving in the picture: Δ87 vs Δ90 mm) with the crossing ~60 mm ahead, yet right after each right turn the new line was 20–73 mm to its RIGHT at the turning centre (stem x at y=0), i.e. it had turned 80–130 mm later than intended. Most likely the robot spins about a point ~10 cm ahead of the track middle (front-heavy: arm, claws, camera); camera distances check out. Fix: `cross_learn` (toggle "Learn turn point", default on): `_learn_turn_point()` after each L/R green turn takes the median stem offset of up to 4 frames (len ≥ 60, |ang| ≤ 25), err = +a (R) / −a (L), moves cross_offset_mm 60 % of the way (rounded to 5, clamped −200..100, saved). Slider range now −200..100. Sim: SIM_PIVOT_FWD (mm) turns about a point ahead; field f_greens (right, left, left): pivot 100 / start −60 → −85 → −110, then within ±18 mm; true pivot / start 10 → −20 and stays.
- Also since 12-17: depth-based Calibrate (pitch/roll/height from the floor plane), sliders start from the current value, `arm_line` pose (Save arm pose) applied at run start and after the evac zone.

## Update 2026-12-20 (late): stuck going forward, 180° at one square
- **Stuck going forward** (log 22:34: tracks 7/19 cmd = 44/51 % real, Speed 14–17, battery 11.3 V): tilt, heading and the line in the picture stayed exactly the same for 10+ s. New check `_stuck_still`: driving forward, but for 0.8 s the tilt doesn't shake (range < 0.35°), the heading doesn't change (< 0.6°) and entry_x moves ≤ 3 mm (needs fresh telemetry). Then `_unstall`: new setting **move_min** ("Least power that moves it %", command %, default 0) = max(old + 8, faster track + 4), saved, short push; gives up at 80. `_drive` gives every moving track at least move_min. Sim: env `SIM_MOVE_MIN` (real %), tilt jitter now follows speed. Test: speed 17, robot needing 56 % → learned 21 then 29, finished; old code stayed stuck.
- **180° at one square** (log 22:38: "green both sides … L6 R8"): T with branch right, squares right-before and right-after. From far away the before-square read as L (branch blurred into its rows), close up R. Fixes: side from the stem (`_side_from_stem`, run after `_markers`); line-wide runs only (≤ 45 mm) for the fallback; dead end only when an L and an R square are seen in the same pictures (≥ 2 frames, ≥ 35 mm apart); otherwise the last 6 pictures pick the side. Sim fields `f_side2_L/R`; forced wrong far squares: old turned the wrong way, new correct. Regression fields all finish, f_dead still turns round.

## Update 2026-12-20 (night): sharp corners (no green)
- **Why it missed them:** the camera's view starts ~19 cm ahead of the turning centre. Steering at what it sees starts the turn far too early, cuts the corner (the sim showed the turning centre 65–80 mm inside every corner) and loses the line. A zigzag's second corner is never seen at all after the first turn. Real log 23:07: the robot steered toward the corner's top edge, then made a one-track pivot that stalled ("0/56 but not turning"), then "line ended", got lost, and TURN failed: NOT_ARMED (motor power off).
- **New strategy (`corners`, default on; `corner_deg` 55):** linevision `_route` traces the line over the whole map (BFS on the line's core so it can't cut corners, simplified with Douglas-Peucker) and returns its bends: apex, angle, in/out direction and lengths, `in_str` (straight approach) and `cont` (black going on straight past the apex = crossing; None = map doesn't reach far enough yet). line.py `_corner_check`: first bend ≥ corner_deg, within look_mm + 30 of the view's near edge, straight lined-up approach (stem agrees with it) → plan. If unsure ("wait"), it drives straight along the stem, no cutting. `_corner_turns`: drives along the line to the apex + cross_offset_mm (same as green turns), keeps re-measuring while approaching (adds a zigzag's next corner when it comes into view), then gyro TURN to the new line's IMU heading (90 ± 15° snapped to 90). It drives the next corner of a zigzag blind if it comes before the camera can see again. Learn turn point also works after single 90° corners. The map draws an orange circle "R90/L90" (grey = crossing, "?" = can't tell yet). The log has a `bends` column, plus counter "corners", toggle "Corners" and slider "Corner above °".
- **Sim:** new field `f_corners` (4 corners + an 80 mm zigzag). Old code: lost at the 1st corner (centre pivot), or cut every corner by 65–80 mm. New code: finishes with both robot models (centre pivot; pivot 100 mm ahead with one-track stall below 70 %) and map_y1 400 or 486. The pivot point stays within 12–31 mm of the line. All regression fields still pass. Remaining weak spot: a curve that leads straight into a corner (f_curves) is sometimes still steered.
- **Fixes after the first real tests (2026-12-21):**
  - *Zigzags were taken for corners and it lost the line.* Sharp bends closer than 130 mm to each other now form a group. If the group keeps going the same way overall (|net| ≤ 60°), or any piece of it is shorter than 60 mm, it steers through it like before. If a plan sees the wiggle while approaching, it drops the plan. When it can't yet see what comes after a bend, it waits, driving straight along the line.
  - *Missed a clear corner (grey circle).* The straight-on check (`cont`) was hitting thin tile seams (Black below × floor was 0.75) and the corner's own outer edge. It now only counts line-wide black (opened mask), samples 35–70 mm past the apex and needs 3 hits.
  - *Green crossings:* the corner logic stays off for 300 mm after any green square is seen, and it never acts at a T or crossing (`branch`: black also going the other way).
  - The page's "corners" counter was blank; that's fixed.
  - New sim fields: `f_zigzag` and `f_corner_diag`. Everything passes.

## Update 2026-12-26 (evening): two real problems from Mohamed's videos (16:42 and 16:43)
**What was seen, and why** (videos + run logs `line_20261226_164256` and `_164330`):
- *Drove 70 cm beside the line after a green turn (video 1).* Speed 12 with "Least power that moves it" 32: `_drive` lifted both tracks to 32 separately, so the steering difference was gone (32/32 in 49 of 54 pictures where the line was > 6 deg off).
- *Real turning of the tracks, measured from the logs* (difference left - right in real % -> deg/s): below ~20 almost nothing (1.5), 30 -> 11, one track stopped (60) -> 24, on the spot with 32/-32 -> 35, TURN -> 85. Forward ~163 mm/s at 59 % real. Battery was low (10.8 V), which makes it worse.
- *Turned ~60 mm late at the green square and at the next corner (video 1).* The learned speed was 20-29 % too low, so it drove too far. "Learn turn point" blamed Turn after crossing and moved it -10 -> -45.
- *Went round an obstacle that wasn't there (video 1).* Noise of the depth camera: 2 pictures, 36 mm wide, 47 mm ahead. Such ghosts are in many logs (41-60 mm ahead, 8-54 mm wide); one stayed at 41-43 mm while the robot drove 34 cm.
- *Lost the line in the octagon and followed the word "Checkpoint" (video 2).* Two 45 deg bends 15 cm apart, each below Corner above (55). It steered at a point 33 cm ahead because the camera sees nothing of the last ~19 cm, so it cut the bend, turned too slowly and the line slid out of the picture. Then it accepted printed letters as the line.
- *ERR UNKNOWN_OR_BAD_ARGS / ERR CRC in the page log:* not the line program. Cause and proposed fix: `hwtest-firmware.md`, "Damaged serial lines".

**Changed (`pi/line.py`, `pi/linevision.py`; no firmware change):**
1. `_bitten`: when Least power swallows the steering, it stops one track from 6 deg off until 2 deg. Also while holding a heading (`_drive_hold`). Nothing changes when Least power is 0.
2. New setting `path_mem` (toggle "Remember line" in Line > Seeing, default on): the middle of the line is kept in odometry coordinates (distance + gyro) and it steers at the point of it `near_mm` (170) from the turning centre, not 33 cm ahead. More than `near_pivot_deg` (35) off = on the spot until 12. When the line leaves the picture sideways it follows the remembered part, then turns to that side (`_corner(side)`). Only active when the camera's own aiming point is farther away than near_mm.
3. `solidity()`: share of a black piece as wide as the tape. Real pictures: line 0.69-0.97, letters and tile seams 0-0.47. Letters are not picked up as a new line. A piece that doesn't continue the remembered line is ignored too.
4. Obstacles: >= 60 mm wide and >= 40 points = 2 pictures as before. Smaller: only if it really comes closer while driving (4 pictures, 25 mm). The log now shows the number of points, and `obst_small` for ignored ones.
5. Speed learning: also from bends, also while driving up to a green crossing or corner, over 0.2-0.5 s and only while driving evenly (log: `speed_learn`).
6. After a turn with no line ahead it backs up 12 cm and looks (the red strip or the end of the line can lie in the blind 19 cm). If a line was in view straight ahead just before a corner turn (short step in the line, 8 cm in `f_corners`), it turns back to that one instead of driving on blind.
7. Small ones: corner headings are re-measured together with the angles while approaching; "stuck in a turn" no longer triggers when the steering changes side; when it turns to find a line that left the picture, a piece in the middle counts only if it is clearly tape (solid 0.9), further out from 0.65 (printed letters reach 0.83).
- Not changed: how far Least power may raise itself. A limit was offered, Mohamed hasn't answered.

**Tests (simulator only, not on the real robot yet):** new fields `f_octagon` (video 2) and `f_mat` (video 1, with ghost obstacles and print). `tests/line/real-robot/` runs them with his settings of Dec 26 and the measured turning of the tracks.
- 24 fields, three robot setups, before and after. No field got worse over repeated runs (single runs vary by a few cm).
  - `real` (his settings, turning as measured): 19 of 24 finished before, 22 after. `f_octagon` 135 mm off the line at most and lost once -> 49-69 mm, in 1 of 4 runs of the final version 129 mm and lost for a moment, all finished. `f_mat` stopped, lost -> finished, 28-47 mm. `f_curves` stopped, lost 10 times -> finished in all runs.
  - `cam` (real camera place, default settings): 22 -> 23 of 24. `f_curves` in repeats 0 of 4 -> 4 of 4.
  - `old` (the simulator's own camera): same as before. `f_mat` fails there often with both programs (0 of 5 -> 2 of 5).
  - Not finished: `f_silver` in every setup (stops after the silver strip, as before), `f_obst_white` with `real` (see Open).
- Thinking time per picture on the laptop: 6.8 -> 9.2 ms, max 16 ms. Not measured on the Pi.
- Page: button looked at in phone and laptop size, no console errors.
**Open:**
- Real robot test. Charge the battery first. Set Turn after crossing back to -10 (or let it learn).
- `f_obst` / `f_obst_white` with his values: Past obstacle 380 mm is too short for the real robot (known since Dec 20, needs about 580), it hits the block while turning back. Same with the old program.
- `f_wall`: the simulated robot has only 10 mm of room at that corner, so it touches the wall in some runs, old and new program alike.
- A curve that leads straight into a corner is still cut sometimes (`f_curves`).
- His mat has a grey printed square that could pass for the silver strip (evac = try).

## Update 2026-12-26 (night): purple point, red edge of the mat, every run recorded

In the robot folder since 26 Dec, evening. Simulated only; Mohamed still has to run `update_pi.bat` and test it.

- **Purple point:** the first picture of a run was stored with the wrong gyro heading (0 or the last run's), so the remembered line was twisted from the start. Seen in the logs of 17:42 to 17:45: the target jumped at the second picture. Fixed in `line.py` (`_run`, `_odo`). The simulator missed it because its gyro started at 0.
- **Driving slowly**, the newest remembered points were dropped at every picture, a hole grew and the target slid back towards the robot. Fixed in `_mem_update`.
- **False goal:** 5 of 7 runs stopped at the red printed edge of the mat. A red strip now counts only when it lies across the line, 40 degrees or more (`linevision.py` `_across`). Checked on the 3 real goal pictures we have: old rule sees a goal in all 3, new rule in none. Real goal strips: only simulated.
- **Recording:** `record.py` writes `logs/line_<date>/rec.mjpg` (camera + map with the purple point, 8 pictures a second, about 12 MB a minute) and `settings.json`. Watch: page, Line, Seeing, "Run logs and pictures", "watch the run" (`/logs/line_<date>/play`). Switch: "Record runs". All recordings together 2 GB (`rec_max_mb`), then the oldest recording goes; it stops when less than 1.5 GB of the card is free. Csv files and pictures are never deleted for it. The csv has a battery column `vb`. `line.py` keeps the newest 400 csv files (30 before).
- **Cost:** recording took 2.2 ms a picture on the laptop, less than 2 % of one core. Not measured on the Pi. It runs in its own low-priority thread and leaves pictures out when there is no time.
- **Tested:** 22 of 25 fields with move_min 0 (as on the robot) and with 32. At 0 the old version does 20. f_obst, f_obst_white and f_silver fail in both versions (f_obst sometimes finished before). With the simulator's default settings (`cam`) 24 of 25. The 80 mm step in f_corners is sometimes left up to 146 mm wide, in the old version too.
- **Open:** run 174556 (lost at the second 45 degree bend, weak turning at 10.5 V) is not reproduced yet.

## Update 2026-12-26 (late evening): full check of the line program

In the robot folder. Simulated only, never on the real robot. The old files: ask, or take them from an older backup; only `line.py`, `linevision.py` and `simfield.py` changed.

1. **Speed was reckoned wrongly.** From his logs of Dec 26 (69 pieces, about 10.8 V): 46 % real power drives 66 mm/s, 50 % 118, 59 % about 160. The program expected 138 at 46 %. At speed 12 it thought it had driven twice as far, so it turned too early at corners and green squares and moved the remembered line (purple point) too fast. `_flow` now takes off the 35 % that only overcomes the drag (`drag_pct`) and counts the battery voltage (`_volt`). The program still corrects itself while driving (`speed_learn`).
2. **Obstacles.** With "Past obstacle" 380 the robot turned back while its nose (250 mm ahead of the turning centre) was still beside the block. `_way_round` now works out the way: front + distance + depth (as deep as wide, 120 to 200 mm) + half the width + 40 mm. Normal block: about 600 mm. The sliders are the least it drives. The block's sides are measured lower down too, because with the tilted camera only one side was visible.
3. **Evacuation zone, exit.** It took the line it came in on as the exit and drove back to the start. That line is ignored now, and the 12 looks around are counted from the way in, so errors don't add up. The zone itself (walls, victims, exit) is still the first version and needs its own design.
4. **A turn that runs out of time** (weak battery) was taken as finished. The rest is now turned once more with more power (`turn_again`).
5. **Stuck uphill** raises only `ramp_up_speed`, not `move_min`, which would make it fast and hard to steer on the flat. Ramps are not in the simulator: only the logic was tested (`t_ramp.py`).
6. **Cut a step in the line:** it turned away to look for a line it already saw. When nothing is there after 100 degrees it turns back to the line seen before (`_corner`).

**Tested**, all 27 fields, move_min 0 as on the robot, turn point -10: low battery 22 finished before, 26 after. Full battery 24 before, 25 after. Simulator's own robot 24 of 25 before, 26 of 27 after. `f_silver` can't finish (no exit, no goal). `f_curves` repeated: low battery 5 of 10 before, 8 of 10 after; full battery 7 of 10 before and after.

**Open**
- `f_curves` with a full battery: 7 of 10. `f_corners`: the 80 mm step is sometimes left up to 150 mm wide.
- Tried and left out: stopping the inner track sooner when move_min is 0 (`_bitten` with the track minimum). It halves the distance to the line in most fields, but with a full battery it lost the line once in each of 3 octagon runs.
- Limit for `move_min`: done, see the next section.
- Ramps, seesaw and speed bumps can't be simulated.

## Update 2026-12-26 (about 20:30): green squares it drove past, limit of 45 %

In the robot folder. From the first real test of the full check version (runs 20:12:56 and 20:13:31, "much much much better", one missed square). Changed: `line.py`, `linevision.py`, `simfield.py`.

1. **Square right after a green turn** (20:12:56, 6.2 s): the next crossing was only 250 mm further. Squares were ignored until the robot had driven 150 mm, by then this one was too close to be seen. Now it counts where the crossing is: only crossings less than `green_ignore_mm` from the turn are ignored (`_squares`).
2. **Two greens on the mat** (20:12:56, 7.5 s and the dead end at 20:13:31, 18 s): the printed squares are darker and bluer (hue 74 to 83, saturation 250) than the taped ones (hue 52 to 68) the robot was taught (41 to 70). They counted as black line. Now every strong green counts too (`_is_green`: hue 38 to 88, saturation from 120), next to the taught one. The taught values stay as they are.
3. **"Least power that moves it" goes up by itself to 45 % at most** (Mohamed's decision, Dec 26). Stuck three times in a row there, it stops and says so. A higher value he sets himself is kept. Setting `move_min_top`.

**Tested:** the new version sees all three missed crossings in his recorded pictures, and no false square on the mat. New field `f_near2`: 0 of 3 before, 3 of 3 after. All 28 fields: 27 finish with a low and with a full battery (`f_silver` can't). The limit only as logic and in the simulator. Not on the real robot yet.

**Seen in the logs:** at 20:12:37 it raised "Least power that moves it" from 0 to 31 % and saved it, so later runs drove at 31 instead of speed 12. "Turn after crossing" was still -45 and learned -40. A green shoe beside the mat was taken for a square once the robot had left the mat.

## Update 2026-12-26 (about 22:00): the runs of 20:28 to 20:39, corners near false green, 45 degree bends

In the robot folder. Changed: `line.py`, `linevision.py`. Only checked on his recordings and in the simulator, not on the real robot. The version before is `new10` (20:27).

**What the runs show.** Least power 0 and Turn after crossing -10 were set as asked (the robot learned -15). At 20:38:27 both green squares it had missed before were taken.

1. **20:38:27, lost at the left 90 degree corner of the octagon.** The green he taught again at about 20:36 reaches hue 98. The bright floor (hue 90 to 107) counted as green in 106 of 259 pictures, and near green squares no corner is planned. Green now stops at hue 88 (`GREEN_TOP`), whatever is taught: 2 of 259. No need to teach again.
2. **After a T crossing** it took the RoboCup logo behind it for the line and turned 11 degrees short. While it crosses, a line piece more than 12 degrees off the known direction is ignored (`_steer_stem`).
3. **20:39:10, second 45 degree bend of the octagon missed.** It steered through and swung wide until the line left the picture. A clear bend between two straight pieces is now driven like a corner from 36 degrees on (`bend_deg`): up to the bend, turn with the gyro, and the piece behind it is remembered until the camera sees it. Zigzags and round curves are still steered. When the line has left the picture sideways it turns nearly on the spot (`near_spin_deg` 24, replaces `near_pivot_deg`).
4. **Full battery:** the speed was reckoned about 10 % too low (`_flow`), so it turned a little late.
5. **Setting, not program:** "Black below x floor" 0.81 and "Black max brightness" 177 make grey print, seams and creases count as black. In the search at 20:39 it stopped at something false. Recommended: back to 0.59 and 152.

**Tested** with his settings (move_min 0, speed 11), simulated:
- Octagon 12 of 12 runs, at most 55 mm beside the line (low and full battery). `f_edge` 12 of 12.
- `f_curves`, full battery: 1 of 8 before, 8 of 8 after. `f_zigzag` 8 of 8.
- All 28 fields once: full battery 25 finished before, 26 after. Low battery 27 before, 26 after. Simulator's own robot 25 before, 26 after. `f_silver` can't finish.
- Failed once in those series: `f_near2` (full battery) and `f_wall` (low battery, stuck at the wall). Repeated 15 times each: new version 15 and 15, old version 14 and 15. So both can still fail now and then.
- Green squares of 20:12 and 20:13: replayed, no difference.

**Open**
- At speeds above his (12 with least power 31, or the simulator's own robot) the octagon is sometimes left 150 to 240 mm wide.
- `f_obst_wide` with the simulator's own robot still gets stuck in some runs, as before.

## Update 2026-12-26 (about 23:30): octagon with the 90 degree turn, way driven measured on the floor

In the robot folder. Changed: `line.py`, `linevision.py`, `simfield.py`. Checked on his recordings and in the simulator, not on the real robot yet. The version before (22:00) was running in his four runs of 22:18 to 22:22, with Black below x floor 0.59 and Black max brightness 156.

**What the runs show**
- Good: the green turns it saw were all driven, also two close together, and the dead end with two greens (not checked picture by picture for missed squares). At speed 19 the 90 degree left corner was taken.
- **22:19:04, speed 11:** the robot reckoned its way from the motor power (its encoders weren't switched on yet, see the next section). It really drove about 75 to 80 % of that, and after the second octagon turn it thought it drove 79 mm but did 12: at speed 11 it hardly starts rolling after standing. So it turned too early, stood about 9 cm beside the line and missed the 90 degree corner.
- **22:19:52, speed 19:** the distance was right, but the program dropped the second 45 degree bend from its plan (a rule from 22:00, meant against a false reading).

**What is new**
1. **Way driven, measured in the camera pictures** (`FloorMotion` in `linevision.py`, `_floor_motion` in `line.py`): edges on the floor (tape, print, seams) come closer, the gyro gives the turn. When the floor shows nothing clear it uses the motor power as before, times the average it measured. Not used past obstacles. Setting `floor_odo`. Cost: about 3 ms a picture on the laptop, not measured on the Pi.
2. **More power when it drives slower than it should**, or not at all. Up to command 45 at most, his limit. It goes away again when the speed is right. "Least power that moves it" isn't changed by it.
3. **Octagon:** the second bend stays in the plan. After each 45 degree turn it looks whether the line bends again in the 17 cm the camera can't see (`_bend_ahead`). Two bends the same way are turned 45 degrees each.
4. **A clear corner beside the way it drives** is driven to and taken (`aim`).
5. **Nothing in view behind a bend:** it backs up, then looks 40 degrees to both sides before it drives on straight.
6. The csv has two new columns: `slip` (real way / reckoned way) and `boost` (extra power).

**Tested**
- His recordings: the way measured on the floor fits what is seen in the pictures. In both octagon runs the new program plans both 45 degree bends, and the 90 degree corner in the picture where it was missed.
- New field `f_octa90` (his octagon with the 90 degree corner 135 mm behind it).
- Simulated robot that is slow and sticks (`SPD=35,4 STICK=50`), 5 fields, speed 11 and 19: 59 of 60 runs finish, 50 of 60 before. `f_octa90`: at most 64 mm beside the line, 115 before.
- All 29 fields once: 28 finish with a full and with a low battery (before 26 of 28 each). `f_silver` can't finish. Simulator's own robot: 26 of 29; `f_edge` failed there and was fixed afterwards (point 5), then 10 of 10.

**Open**
- `f_corners` at speed 19 on the slow robot: 1 of 6 runs lost the line. The simulator's own robot leaves the octagon up to 160 mm wide in some runs.
- Watch `slip` and `boost` in the next real runs.

## Update 2026-12-27 (night): track encoders, and it remembers the line it came along

In the robot folder. Changed: `line.py`, `linevision.py`, `simfield.py` (field `f_loop`), firmware `config.h` and `motors.cpp`. Checked in the simulator and on his recordings, not on the real robot yet.

**The track motors do have encoders.** The older notes said "no encoders". That was wrong: the firmware told the Yahboom board "motor type 4 = without encoder", so it never counted.
- Motors: JGB3865-520R45-12 (12 V, 1:45, 150 rpm, Hall encoder), Yahboom type 1.
- Mohamed's test on the robot, Dec 26, 23:43, with the command `YBTYPE 1`: M1 (left track) counts, the piston on M4 still moves both ways, **M2 (right track) stays at 0**. The firmware reads M2 exactly like M1, so it's the cable, the plug or the motor. He checks it on Dec 27.
- Length of a count: 17 teeth x 10 mm track pitch (chassis model) = 170 mm per turn, 11 lines x 4 x 45 = 1980 counts per turn, so 0.0859 mm (`enc_mm`). Calculated, not measured on the robot.
- Firmware: `YB_MOTOR_TYPE` 1, the two tracks are read every 40 ms (M3 and M4 every 0.4 s), 100 ms wait after the type is written (the board saves it first).

**How the line program uses them** (`_encoders` in `line.py`, setting `enc_odo`)
1. It finds out by itself which encoders count and in which direction.
2. In the first 15 cm of driving it compares the counts with the motor power and the floor pictures. A board that counts 2, 4 or 8 times more or less is noticed and corrected. The encoders measure the way only after that.
3. Between two readings it goes on by the motor power. The floor pictures now only correct slowly how many mm a count is.
4. Only one encoder counts: the other track is reckoned from this one and the gyro (since Dec 27, afternoon, see the next section; before that from its motor power). None counts: as before (motor power and floor pictures).
5. A cable that comes off during a run is noticed after 0.7 s of driving (0.7 to 4 s in the tests, turning on the spot doesn't count). One that loses more than 40 % of its counts is noticed after 10 cm straight on. Both at 0 with full power for 1.2 s: the motor power reckons the way.
6. The csv has two new columns: `ev` (speed by the encoders, mm/s) and `enc` (the four counters). `slip` shows the correction of the count length while encoders are used. The event `encoders` says which ones count and how long a count is.

**It remembers the line it came along** (setting `own_way`)
1. The last 1.5 m of the line it has passed stay in memory with their direction (`trail`).
2. A line in view that leads back along it is not taken. A crossing over its own way is no problem, the direction is different. After two greens the memory starts anew, because then the way back is right.
3. Line lost: first back to the last place where it surely was on the line (`_back_to_line`), then it looks all round.
4. Turned round by something (hand, bump): it notices, turns back and goes on.
5. After a turn it knows that it hasn't seen the 17 cm in front of it. If the line seems to end right there, it backs up and looks (`_stub`, `_gap`). That was the reason why it sometimes drove over the red strip in the simulator.

**Tested**
Simulator with the measured behaviour of his robot, speed 15, Least power 0. Before = the version of 23:30.

| Test | Before | Now |
|---|---|---|
| 29 fields, battery 12 V / 10.8 V, both encoders | 28 / 28 finish | 28 / 28 |
| 29 fields, only M1 counts / none counts | - / 28 | 28 / 28 |
| 29 fields, slow robot with stiff tracks | 25 | 28 |
| 29 fields, the simulator's own robot | 26 | 26 |
| Turned round by 120 to 180 degrees during the run, 36 runs | 33 finish | 36 finish, 0 drive back |
| `f_curves` at 12 V, 10 runs | 10 | 10 |
| Crosses its own line (new field `f_loop`), 9 runs | 3 of 3 | 9 finish |
| Encoder loses counts or comes off during the run (one or both), 30 runs | - | 30 finish |
| Count 4x or 2x too long or too short, or 15 to 20 % wrong, 42 runs | - | 42 finish |

- `f_silver` has no goal and can't finish, so 28 is the best possible.
- `f_near2` (two greens 250 mm apart) with the simulator's own robot: 3 of 10 before, 4 of 10 now. With his settings 10 of 10. It fails when the robot stands 4 cm beside the line after the first turn: the second square is then outside the picture.
- Worst error of the way in 300 mm: 13 to 37 mm with both encoders, 23 to 59 with one, 40 to 69 with none.
- His 19 recordings of Dec 26 (22:18 to 22:54), `own.py`: no false alarm. Test of the test: with the memory kept on purpose over a U-turn it recognises its own line in 6 of 8 runs.
- None of the recordings shows "line lost, then drove back". It drove back only after two greens, and there it was right. So the real proof is still open.

**Open**
- On straight lines the simulated robot still swings up to 4 or 5 cm beside the line, before and now: small steering corrections hardly turn the tracks. Look at it in his next recordings.
- M2 cable. Do both count, and up or down? Are the tracks as fast as before with type 1?
- Real length of a count: read `slip` and the event `encoders` in the first real log, then set `enc_mm`.
- Octagon with the 90 degree corner on the real robot, then a run in which he turns the robot round by hand.

## Update 2026-12-27 (afternoon): M1 encoder only, right track from M1 + gyro

In the robot folder. Changed: `line.py` only. Simulated, not on the real robot yet.

**Decided by Mohamed:** the M2 encoder stays as it is. The right motor reads 0 in the M1 socket too, so the fault is in that motor or its cable, not in the board or the firmware. The robot drives with M1 only. **M1 counts down when the left track drives forward and up when it drives backwards.** The program needs no setting for that: it learns the direction in the first 5 mm and uses it for backwards too. Turns on the spot are done by the STM32 with the gyro, their counts are not used as way.

**What is new**
1. Right track = left track minus what the turning explains (`_enc_other`): straight on both go equally far, in a right turn the right one less. Way of the middle = M1 - angle x half track width.
2. Half track width: the tracks are 78 mm from the middle (chassis model), but they scrub sideways, so they run further in a turn. Start value `enc_half_mm` 110 is a guess. Each turn on the spot of 30 to 150 degrees measures it (M1 counts / gyro angle), event `enc_half` in the csv. Kept until the server restarts.
3. The camera checks it: where the floor shows something, it compares the way in the pictures with "M1 + gyro" and with the old "M1 + motor power" and moves the trust to the better one. Column `gy` in the csv: 1 = all gyro, 0 = all motor power. Starts at 1.
4. The right track is never reckoned against its motor or much faster than its power. If the robot turns faster than its motors can do it (by hand, a bump), the gyro isn't used for the way.

**Limits**
- If the left track slips, M1 counts way that isn't there. The camera corrects it only when the robot stands almost still, and only where the floor shows something. With 60 % slip over 300 mm the simulated way was up to 420 mm too long, but all 6 runs finished. An extra slip detector was tried and left out: false alarms in normal driving.
- If M1 comes off, the motor power reckons the way as before.

**Tested** (simulator, only M1 counts and forward = minus, 11.3 V, speed 15). Before = the version of 01:31. Nobody has measured yet how much the real tracks slip in curves, so two simulated robots: "grip" = the tracks run exactly as fast as the robot moves and turns, "slip" = each track runs at the speed of its motor power and slides.

| Test | Before | Now |
|---|---|---|
| 30 fields, grip | 29 finish | 29 |
| 30 fields, slip | 29 | 29 |
| 30 fields, both encoders, 10.8 V | - | 29 |
| Worst error of the way in 300 mm, grip: middle / largest of the 30 fields | 91 / 262 mm | 42 / 112 mm |
| The same, slip | 34 / 59 mm | 70 / 128 mm |
| Turned round by 120 to 180 degrees during the run, grip, 36 runs | 34 finish, 2 drive back | 35 finish, 2 drive back |

- `f_silver` has no goal and can't finish, so 29 is the best possible.
- With M1 only the distance is better if the tracks grip and worse if they slide. "Grip" is the more likely one on the flat floor: he saw the tracks slip only on ramps. The first real log decides.
- Driving backwards: in 23 pieces the way fits the real one, mostly within 10 % (worst 26 %).
- The first version of the protection against turning by hand also cut in during sharp steering and made the way worse. Corrected and tested again: it stays quiet in normal driving.

**Open**
- First real run with M1: read `enc_half`, `gy`, `slip` and the event `encoders`, then set `enc_half_mm` and `enc_mm`.
- Octagon with the 90 degree corner on the real robot.

## Update 2026-12-29: calibration has its own page
Black, red and silver can be calibrated too, the red hue and the silver limits are settings now (`red_h`, `silver_hi`, `silver_s`, start values = the old fixed ones). The search itself sees exactly the same as before on 1032 recorded pictures. See `calibration.md`.

## Update 2026-12-30: octagon with the 90 degree corner, first real runs with the encoder

Real runs of Dec 29, 23:53 (78 s) and 23:55 (104 s), battery 11.3 V, speed 15. Changed after them: `line.py` (the function `_corner`) and two new fields in `simfield.py`. In the robot folder, the change itself is only simulated.

**What the real robot did**
- Coming from the 90 degree corner into the octagon: right all 4 times. Green turns (2) and dead ends (6): all right.
- The other way round (octagon first, then the 90 degree corner right behind it): both 45 degree bends right, then the line lost, all 4 times.
- Why: that corner comes about 14 cm after the last bend. The nose is over it by then, so the camera never sees it (it leaves the picture on the right during the bend). The robot knew that and turned right to look for the line, but took the first thing it saw: the dashed line of another part of the course, 25 to 28 cm ahead. It stopped turning after 28 degrees instead of 90.

**What is new**
1. While it turns to find a lost line, a piece that begins more than 6 cm behind the lower edge of the picture isn't taken any more. The line it was on has to come in near the robot. It turns on; with nothing better up to 105 degrees it looks on the other side, and only then takes the far piece. Log: "that line begins only .. mm ahead: another one, turning on".
2. During that turn it no longer expects the line where it saw a scrap of it last.

**Tested** (simulator, M1 only). New fields: `f_octa90b` = that place of his mat with the dashed line and the zigzag behind it, `f_octa90c` = the same with the corner to the left.

| Test | Before | Now |
|---|---|---|
| `f_octa90b`: stays on the line | 8 of 14 | 24 of 24 |
| `f_octa90c`: finishes / gets lost on the way | 4 of 5 / 9 times | 24 of 24 / never |
| All 32 fields, 2 runs each | 31 finish | 31 finish (f_silver has no goal) |
| `f_curves`, 30 runs | 30 finish, lost twice | 30 finish, never lost |

- On his recorded pictures of the 4 mistakes the new rule refuses the dashed line in every picture.
- `f_curves` "drives back along its own way" (seen by the calibration work): not seen in 60 runs here, old or new version. Cause unknown, keep an eye on it.

**Runs of 00:25:07 and 00:25:59 (still the old program, battery 11.0 V)**
- 00:25:07: the same mistake at the corner behind the octagon (5 of 5 now).
- "Turn after crossing" ran away. It started at 25. The first green turn came about 45 mm too late, but the straight piece in view was too short to be measured, so nothing was learned. Before the second one the mat had a wave: it turned 74 mm too early, and the value went from 25 to 70. At 00:25:59 it drove about 6 cm too far before the green turn, and he stopped it.
- Now one turn moves the value by 10 mm at most, never beyond 40 mm by itself, and quickly back from a value beyond that. Short straight pieces (from 25 mm, straight ahead) count too, so "too late" is noticed as well as "too early".
- Tested: 11 fields with greens and corners, start values -10 (22 of 22 finish), 25 (20 of 22) and 70 (20 of 20 without `f_near2`), the same as before.
- **The value on his Pi must be set to 0 by hand**, 70 is saved there. Two greens 25 cm apart (`f_near2`, he has that on his mat) need it right: at 25 the simulated robot always misses the second one, at 10 once in 4 runs, before and now.
- In the simulator the way after a corner still runs up to 4 or 5 cm beside the line.

**Measured on the real robot**
- M1 works in line following: minus forward, no dropouts. The gyro + M1 way is trusted almost all the time (`gy` 0.76 to 1).
- Half track width when turning: 105 mm on average of 16 turns (88 to 121). `enc_half_mm` is 105 now (was a guess of 110). A saved 110 in the Pi's config does no harm, it is measured again in the first turn.
- Way: the pictures say 4 to 7 % less than the counts (18 approaches, 0.86 to 1.09, so not exact). `enc_mm` stays 0.0859 until it is measured with 1 m on the Drive page.
- "Turn after crossing" learned -15 -> 0 -> 25 mm in the second run. From the turns: between -20 and 40 mm, so not exact; 0 is a good start.
- He changed Steering P from 3.1 to 1.5 between the runs: fewer swaps left/right (1.8 instead of 2.9 per second), same mean angle to the line. In the simulator both finish the same fields.

**Open**
- `update_pi.bat`, then drive the octagon in both directions again.
- 1 m by hand with Drive > Encoders, then set `enc_mm`.

## Update 2026-12-30 (night): line map, one way of driving for every bend

**On the real robot (00:42, 00:59, 01:00, the program before this change):** octagon with the 90 degree corner right 3 of 3 times, dead ends and corners right.

**His question:** why 45 degrees at the octagon and 90 at a corner, and is there something better than "corner or zigzag"? The octagon bends really are 45 degrees. The weak point was the decision itself: every bend had to be sorted into "corner: stop and turn" or "zigzag: steer through", and about 1 time in 15 it sorted wrong.

**(Tried on the real robot on Dec 30, 21:03: it drove badly and is off by default since Dec 31, see the last section.)**

**What it does (`line_map`):** the robot keeps the line as a map of bend points on the floor (`self.way`, from the camera, the way driven and the gyro). It drives along the piece it is on up to its bend point and turns there as much as the line does (from `map_turn_deg` 24 degrees on the spot, less is steered). No decision about the kind of bend is needed.
- A bend is kept as it was measured when more of it was in view. At the right edge of the picture a bend looks much flatter than it is (the camera sits left).
- After a turn, if the next piece isn't in view: 55 mm back, then a look right and left from the bend.
- A line straight ahead behind a known bend is not taken (half square: the line goes on behind it).
- A known bend in front of the red or silver strip is driven first. Without that it skipped the last zigzag bend and stopped 9 cm beside the line.
- Code: `_way_*`, `_track`, `_map_turn` in `line.py`. `linevision.py` was not changed.

**Way back:** Line > Seeing > "Line map" off = the way of driving that passed the octagon (tested: same results). The complete old files are in `tests/line/real-robot/way-back-2026-12-30`.

**Tested (simulator only)**, camera place and settings of the robot from that night (`NOW=1`). mm = biggest distance beside the line.

| Test | Before | Now |
|---|---|---|
| All 34 fields, 2 runs each | 65 of 68 finish | 66 of 68 (`f_silver` has no goal) |
| Half squares 10 and 15 cm (`f_half`) | 94 to 115 mm, cuts across | 14 of 14, 47 to 114 mm (mostly about 70), drives round |
| Zigzag | 40 mm, 20 s | 9 of 9, 18 to 46 mm, 37 s |
| Corners, battery 10.5 V | 138 to 150 mm | 25 to 42 mm |
| Pointed corner from his 00:42 run (`f_sharp`), 10.5 V | 80 to 103 mm | 29 to 33 mm |
| Battery 10.5 V, slipping tracks, M1 dies, no encoder, turns 20 % slower (87 runs) | 83 finish | 86 finish |

- The 87 runs were done just before the red strip change; zigzag, half squares, both red fields and all 34 fields were repeated after it.
- On his recorded pictures the map finds the octagon bends, corners and zigzag steps.
- With the old camera place (`cam_y` 136) `f_curves` swings more than before: up to 165 mm instead of 74, all finish.

**Price:** slower in zigzags, because it stops and turns at every bend.

**Open**
- Not driven on the real robot yet: `update_pi.bat`, then octagon, half square, zigzag with a hand near STOP.
- M1 dying in the middle of a run: both versions swing 20 to 40 cm at the next corners, then find the line again.
- 00:42: after the robot was off the mat it twice took a straight line for "the line I came along" (heading 141 degrees different). Not fixed.
- 1 m by hand with Drive > Encoders for `enc_mm`.
- New in `tests/line/real-robot`: `NOW=1` in `runf.py`, `mapreplay.py` (the map on recorded pictures), `evl.py`, `pics.py`.

## Update 2026-12-30 (afternoon): interactive settings guide brought up to date

**What Mohamed asked:** the guide must show all the new line following features.

**Where it lives (keep the three the same):** `pi/static/guide.html` (the robot serves it at `/guide`), `code/page-sources/settings-guide.html` in the pack, and the online copy (link in START-HERE).

**New in it**
- "What's new" list, each point marked "Seen on the robot" or "Not proven yet". Change the mark there (`NEWS` in the page) when a real run proves something.
- Steering playground with Line map and Remember line on or off, new courses: octagon + 90 degree corner and half square.
- New parts: Calibrate page (is the line straight enough, ruler check, driven distance), Learn turn point, Least power, lost line, silver strip, distance from the encoder.
- Obstacles: the drawing uses the way the robot really works out (`_way_round`), with the nose at Robot front.
- All settings: switches and colours added, robot values from the run of Dec 30, 01:00 (`cam_y_mm` 83, no longer 136). On the robot it shows the values it reads from it.
- Line map, Remember line, Corners, Least power, red brightness and the silver values can be sent to the robot from the guide.

**Tested:** laptop size (dark) and phone size (light), all sliders at both ends, all buttons, all 6 courses with Line map on and off, sending 5 settings to the simulated robot (`server.py --sim`). Not opened on the real robot yet: needs `update_pi.bat`.

**Found while drawing it, not changed in the program**
- Going round an obstacle, the last turn back onto the line can touch it: `_way_round` leaves 140 mm behind the block, but the robot's back corner reaches 161 mm (97 mm to the side, 129 mm back). About 2 cm too little for a block as deep as wide. Calculated from the CAD sizes, not seen on the robot. The "Obstacle: past" slider ends at 600 and can't fix it. Idea: 40 mm more room in `_way_round`. Mohamed decides.

## Update 2026-12-31: Line map failed on the real robot, why

**Mohamed:** with Line map on almost everything went wrong, with it off it "worked perfectly fine". 14 runs of Dec 30, 21:03 to 22:52: 5 with Line map on, 9 with it off.

**What went wrong:** the same zigzag 3 of 3 times. After two quick turns the map lay 45 to 70 mm beside the real line. It joined the two with a bend that doesn't exist, turned about 65 degrees left on the spot and looked at the carpet. From there it also missed the green square.

**Why:** the real robot doesn't stay in place when it turns on the spot. Measured with the camera, floor picture before and after each turn laid on top of each other (`creep.py`, 28 turns of 24 to 58 degrees):

| Turn | Moved to the turn side | Moved ahead | Left track, mm per radian |
|---|---|---|---|
| right, 42 degrees on average (21 turns) | 41 mm | 15 mm | 108 |
| left, 46 degrees on average (7 turns) | 21 mm | 17 mm | 55 |

So it turns round a point 30 to 40 mm to the turn side and 15 to 45 mm behind the middle (the second part may also be a camera position that is a bit off). The map took these turns as "exactly on the spot". The old way of driving isn't hurt, because it looks for the line again after every turn.

**Why the simulator didn't show it:** it turned exactly on the spot. New in `runf.py`: `PIV=35,-30`. With it Line map gets worse there too (zigzag 90 mm beside the line instead of 20 to 40). It isn't exact yet: with `PIV` the old way of driving also fails sometimes at `f_octa90b`, which the real robot passed 3 of 3 times.

**Not the cause:** Turn after crossing (30, 0, -5, 35, 35 in the bad runs). It moves around a lot by itself: 35 down to 5 the same evening.

**Changed:** `line_map` is off by default. The switch stays on the page. The settings guide says leave it off. Checked in the simulator: 10 of 10 runs finish. The way of driving itself wasn't touched.

**Rule from now on:** a new way of driving stays off by default until it was right on the real robot, and line tests are run with `PIV=35,-30` too.

**Open**
- If Line map is ever tried again: take the measured movement into the map, and move the map onto the line instead of inventing a bend when both run side by side.
- 1 m by hand with Drive > Encoders (`enc_mm` learned 0.08827 that evening, calculated 0.0859).

## Update 2026-12-31 (evening): the normal way of driving made more reliable

**Mohamed asked:** is there a better algorithm than the one we have, and can the faults that could happen be corrected from the runs so far? Answer: the present way (Line map off) is the right one, because it looks for the line again after every bend. It is improved step by step. All runs in `rl4` to `rl7` were searched for faults and near misses (`nearmiss.py`).

**Found on the real robot and fixed** (`line.py`, `linevision.py`)

| Fault | Seen | Fix |
|---|---|---|
| Way driven too short, up to 20 % | The correction factor of the encoder crept from 1.02 to 0.80 in one evening. The same piece of the mat still gave 5602 to 6019 counts. The floor pictures see too little way under the LED light | The factor stays within 0.97 and 1.03. This is probably also why Turn after crossing moved around so much |
| Way corrected twice after a turn | 26 to 53 mm back, about 10 times. The tracks need 0.2 to 0.5 s until they roll, the encoder and the floor picture both took that off | The way stands until the encoder counts, and the floor picture leaves such small differences to the encoder |
| Green speck on the carpet taken for a square | Run 21:05, 31.8 s, turned left off the mat | A square counts only if it touches the robot's line or lies within 100 mm of it |
| Half square taken for a corner | Run 21:55, 20.0 s, turned at the wrong place and missed two green squares behind it | While driving up to a corner it checks again: line bends back right behind it, or green squares there, then it isn't a corner |
| Last corner of the octagon: took the dashed line | Run 22:31, 74.8 s, and two runs of Dec 29 | Right after a planned 45 degree bend (200 mm) the line has to come in from the turning side. In 10 real passes it lay 58 to 79 mm out on that side, the dashed line at -18 and -20 mm |

**Checked on the recordings:** replayed, the new version decides right at the 5 places. No real green square is left out in 21 runs, and of about 80 recorded corners only the wrong one is seen as a half square.

**Simulator** (35 fields, robot that slides sideways, late tracks, M1 encoder only; `results-2026-12-31`)

| Field | Before | Now |
|---|---|---|
| Octagon beside the dashed line (`f_octa90b`) | line missed in 4 of 15 runs | 28 of 28 clean |
| Two half squares (`f_half`) | 9 of 10 finish, lost 13 times | 10 of 10, lost 4 times |
| The rest | | the same |

- The pointed corner (`f_sharp`) with the idealised robot goes wrong now and then in both versions (before 29 of 30, now 27 of 30 finish). None of the new rules acted in those runs. With the robot that slides: before 24 of 25, now 28 of 28.
- `f_octa90c`, an invented field (octagon, then the corner to the other side), still goes wrong often in both versions.
- `f_silver` can't finish, it has no exit.
- A first form of the last fix made curves worse (line lost in 2 of 22 runs). It is limited to right after a bend now: 20 of 20.
- New field `f_halfdead`: a half square, then a dead end 17 cm behind it, as in the run of 21:55.

**Not run on the real robot yet.** Way back: `tests/line/real-robot/way-back-2026-12-31` holds `line.py`, `linevision.py` and `simfield.py` from before.

**Test on the robot:** octagon with the 90 degree corner, half squares, green squares, one long run. Turn after crossing needs a few green turns to settle again, because the measured way is longer now.

**Seen, not changed**
- It dithers 2 to 3 s at a T without green at the end of the dashed line (doesn't happen in the competition).
- It stands about 2 s before a turn at a dead end.
- After it was off the mat, it once took the right line for the one it came along (run 00:42).
