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
