# Line following with the real robot's behaviour (Dec 26, 2026)

Runs one simulated field without a page. Needs Python with numpy, opencv and aiohttp. Give it a **copy** of the `pi` folder: it writes logs there.

- `python runf.py <pi copy> <field> <case> <out folder>`: case `real` = Mohamed's settings of Dec 26 (`robot_config.json`, only the line settings) and tracks that hardly turn, as measured in his logs. `cam` = real camera place, default settings. `old` = the simulator's own camera. Writes a picture of the driven path, the log and the events. `OVER='{"path_mem":false}'` changes settings, `TLIM=60` = time limit.
- `python batch.py <pi copy> <out> real "" 5`: all fields, 5 at once. **Not more than 10 at once** on the laptop: with too little computer time the camera pictures come late and the results are wrong ("no camera pictures").
- `python rep.py <pi copy> real f_octagon,f_mat 3 5`: the same field several times. Results differ a little from run to run.
- `python cmp.py old.txt new.txt`: compares two batch outputs.
- `python t_obst.py <pi copy>`: ghost obstacles against real ones.

Fields that copy his videos: `f_mat` (16:42, green turn, crossing, corner, ghosts) and `f_octagon` (16:43, 45 degree bends, "Checkpoint").

Added in the evening of Dec 26:
- `runf.py` starts the gyro at 121.7 degrees and counts the other way, like the real robot (`YAW0`, `YSIGN`). With 0 and 1 it is as before: a wrong heading at the start of a run stayed hidden that way. `TURNK=0.6` = tracks that turn even less (weak battery).
- Field `f_edge`: the red printed edge of his mat beside the line (video 17:44).
- `chk.py <logs/line_...>`: checks a recording (pictures a second, gaps). `t_room.py <pi copy>`: the size limit deletes only recordings, the oldest first. `cost.py`: computer time of a recording. `realred.py`: the red rule on real pictures.
- `results-2026-12-26`: all fields, `f6` = saved version (mm0 / mm32 = move_min 0 / 32), `h_real` and `n5_mm0` = the version before.

Added with the full check (Dec 26, late evening):
- Speed of the simulated robot is now the measured one: `SPD=35,6.5` (35 % only overcomes the drag, then 6.5 mm/s per %). Before: `28,5.2`, too fast at low power. `VBAT=12.3` = full battery (standard 10.8, as in his logs). `speedfit.py` measures it from the logs in `rl*` folders next to it.
- `touch` in the results: pictures in which the real outline (nose 250 mm ahead of the turning centre, 200 mm wide) lies over a block. `hits` only counts a small circle and misses most collisions.
- `FAILTURN=1`: the first turn runs out of time at 35 degrees. `t_ramp.py <pi copy>`: stuck uphill against stuck on the flat.
- New fields: `f_obst_wide` (wide block beside a wall), `f_exit` (evacuation zone without walls or victims, exit on the right). `f_silver` has no exit and no goal: it can't finish.
- Results differ from run to run. One run per field is not proof: `f_curves` finished once and then failed 9 of 10. Repeat with `rep.py`.
- `results-2026-12-26`: `b6` = before the full check, `h8` = after it (low / full battery, cam = the simulator's own robot).

Added with the green square fix (Dec 26, about 20:30):
- `rl3`: two real runs (20:12:56 and 20:13:31) with recording, settings and csv. `frames.py <run> <from s> <to s> <every n> out.jpg` makes a sheet of pictures. `replay.py <run> ...` sends the recorded camera pictures through two versions of `linevision.py` (folders `new8`, `new10`: change the names in it) and lists where they see different squares.
- New field `f_near2`: a second green right 250 mm after the first, in the darker green. Before the fix 0 of 3, after 3 of 3.
- `results-2026-12-26/i10_*`: all 28 fields after the fix.

Added with the 45 degree bends (Dec 26, about 22:00):
- `rl4`: the real runs of 20:38:27 and 20:39:10. `fetch.py <newer than, e.g. 20261226_203910> <folder>` gets new runs from the robot (reading only). `ev.py <folder> <run>` lists the events of a real run, `evs.py` and `sh.py` those of a simulated one. `bends.py <run> <from s> <to s>` shows the bends seen in a recording. `RL=rl4` chooses the recordings for `frames.py`, `replay.py` and `bends.py`; the version folders are named in the scripts.
- `results-2026-12-26/q12_*`: all 28 fields after it (low / full battery, cam = the simulator's own robot), `j10` = full battery before.

Added with the measured way (Dec 26, about 23:30):
- `rl5`: the real runs of 22:19:04 and 22:19:52. `vo2.py <pi> <run> <from s> <to s> [every s]`: way driven measured on the floor against the reckoned one. `plan.py <pi> <run> <from> <to>`: which corners the program would plan in a recording. Both with `RL=rl5`.
- `runf.py`: `SPD=35,4` = slower robot, `STICK=50` = it needs that much real power to start rolling. The csv has a column `true` (way really driven in the simulator). `tru.py <csv> [lines]` and `trueall.py <folder>` compare it with what the robot thinks.
- Field `f_octa90`. `results-2026-12-26/u13_*`: all 29 fields (low / full battery, cam).

Added with the encoders and the remembered line (Dec 27, 2026, night):
- `runf.py` simulates the track encoders. `ENC=both|left|right|none` (standard both), `ENCMS=40` = how often the firmware reads them (since Dec 27; standard 100 = before), `ESCALE=0.5` = a count is really half as long, `ESLIP=0.9` = the tracks slip 10 %, `ENCDIE=500,right` = that cable comes off after 500 mm (`left`, `right`, `both`), `ENCLOSE=right,0.3` = it loses all but 30 % of its counts.
- `KICK=600,150`: something turns the robot round by 150 degrees after 600 mm. `back` in the results = mm driven back along its own route (450 in `f_dead` is right: dead end with two greens).
- `many.py <pi copy> <n> <workers> <fields> name:ENV=val;ENV=val ...`: every field n times in several situations, with totals. `SPEED`, `CASE` and `OVER` can stand there too. `cmpm.py old.txt[,old2.txt] new.txt` shows only what differs.
- `own.py <pi copy>` with `RL=<folder of recordings>`: would the program call the line in a recording its own way? `KEEP=1` = test of the test: the memory isn't cleared at a U-turn, so there must be alarms.
- `way.py <csv ...>`: way thought against way really driven. `at.py <pi copy> <field> x y deg`: what the camera sees at a place. `rows.py <csv> <from s> <to s>`: all rows of a run. `backs.py <csv ...>`: runs that drove back.
- A trap: a mistake in the simulator's step (an exception in its thread) looks like "the robot doesn't start". Check with the old version first.
- `results-2026-12-27`: before = version of 23:30, now = with encoders and remembered line. In `before_none_slow_cam.txt` the slow part is wrong (that trap), use `before_slow.txt`.
- Added on Dec 27, afternoon (only M1 counts): `ENCNEG=1` = M1 counts down driving forward, as on the robot. `ENCGRIP=1` = the tracks run exactly as fast as the robot moves and turns (without it: at the speed of their motor power, sliding). `EHALF=0.115` = half track width that fits the turns (m). `SLIPAT=500,300,0.4` = from 500 mm on the tracks slip for 300 mm, 40 % arrives. Use `ENC=left;ENCNEG=1;ENCMS=40;VBAT=11.3` for his robot, with and without `ENCGRIP=1`. Results `m1only_*`: m18g and kk18 = before, m19f and kk19 = now.
- Added on Dec 30: fields `f_octa90b` (his mat: octagon, the 90 degree corner right behind it, a dashed line beside the course) and `f_octa90c` (corner to the left). `encfit.py rl6 235328 235550` = mm per count from real approaches, `realnear.py <pi copy>` (RL=folder with the recordings) = which line pieces the search takes in the recorded pictures, `pose.py <pi copy> <field> x y deg,deg.. <cfg json>` = what the camera sees at a place, `sheet.py out.jpg run:t ...` = picture sheet. `rl6` = csv and settings of the runs of Dec 29 (videos are on the Pi). `results-2026-12-30`: before / after, 32 fields.

Added on Dec 31, evening (5 faults of the normal way of driving):
- `nearmiss.py <rl/run> ...`: near misses in recorded runs. `takes.py`, `takes2.py`: every "sharp bend" turn on the real robot and where the line lay when it took it. `laps.py`: the same piece of the mat in encoder counts.
- `odorep.py`, `mkrep.py`, `halfrep.py`, `memrep.py`: play recordings through a version of the program (way driven, green squares, half squares, memory after a bend). How to call them is in the first line of each file.
- `cmp3.py old.txt new.txt`: compares two outputs of `many.py`.
- The robot that behaves most like the real one: `many.py <pi copy> 3 10 <fields> "s:NOW=1;PIV=35,-30;STICK=49;ENC=left;EHALF=0.0815;OFFSET=-35"`.
- One bad run in 3 proves nothing: repeat doubtful fields 10 to 20 times.
