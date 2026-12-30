# Dance: tracks, arm and claws on the beat (Dec 26, 2026)

Mohamed: "a dance button that moves the motors ON BEAT", then "the arm and claws too", "now and then only if it is turned on with the tracks, otherwise it goes with the beat normally". Page: Music > Dance. Two buttons (Tracks, Arm + claws), How wild 1 to 5, Earlier / Later. Only Pi files: `pi/dance.py`, `static/game/dance.js`, small hooks in `server.py`, `app.js`, `index.html`, `game.css`, `update_pi.ps1` (copies `dance.py` too). No firmware change. **Only simulated.**

## When it may move
Armed by hand, a song is heard (robot speaker or this device) and a button was pressed after that. It never sends ARM, it is off after every restart, nothing but the sliders is saved (`dance`: wild, shift).
It ends by itself: STOP, disarm, relay off, the button on the robot, any command by hand, song over / paused / changed, a run or ball collecting starts (the dance is ended first), the page that started it is gone (2.5 s without a call; the last page closed: at once), no data from the STM32 (0.8 s), robot tilted more than 20 degrees, battery under 10.7 V. Under 11.1 V only the gentlest level. Below that: the firmware's dead-man, 0.4 s.

## Moves
- Planned for the whole song from its beats: rock, sway, twist, stutter, shimmy, and from level 2 a full turn (gyro ends it, one way, then the other). Pairs add up to zero; the gyro corrects the direction. Forward and back isn't measured (written before the track encoders were switched on, Dec 27).
- Tracks 45 to 70 % real power. They stand at least 0.07 s before they go the other way (gears, motor driver, supply). Commands go out 0.10 s early, for the arm 0.14 s: guesses, the slider moves both.
- Shoulder: from the taught Carry 4 to 14 degrees UP and back, never below Carry, one bar of 8 it rests. Claws between 12 % and 52 % of the way to open, never pressed shut. Piston not used: 15 mm/s is too slow.
- Both on: the arm joins in 1 bar of 4, the shoulder in 1 of 8, and then the tracks stand still, so both never pull at the same time.
- Arm needs the 4 taught poses on the Pi and a known position (Carry and Open pressed once after arming): without it the first command would be a jump. Refused after a caught ball until the claws are open.
- Servo current: gentler above 1.8 A on average, arm off above 4.5 A or under 5.0 V. These numbers are guesses, not measured.
- **STOP cuts the servo power too, so the arm goes loose and can sink.** Switching the dance off with its button keeps the power and brings the arm slowly to Carry.

## Checked (simulated)
- `tests/dance/t_stop.py`: all ways to end it, tracks stand 0 to 0.1 s after STOP or disarm, nothing sent after it; it stays off after arming again.
- `tests/dance/t_moves.py`: 5 speeds of music, 3 levels, on a robot that turns as slowly as the real one: moves start on the beat, no reversal without a pause (70 ms or more), shoulder 89 to 103 degrees, about 65 degrees a second. In 2.5 minutes it ends up 6 to 28 cm away, 54 cm if one track is 15 % weaker.
- Page: phone and laptop, no errors.

## Open: the real robot decides
- First Arm + claws alone, tracks off, Gentle, hands away. Then Tracks, Gentle, 1 m free all round. Does it sit on the beat (Earlier / Later), how far does it wander, servo current and warmth after a whole song.

## Servo protection (Dec 27, 2026)
- The dance now stops its arm at 4.5 A or at the limit of the firmware's protection, whichever is lower, so it ends gently before the protection drops the arm. It keeps inside the shoulder limits and doesn't start while the servos are relaxed. If the protection fires, the dance is off. `t_stop.py` and `t_moves.py` run again: fine. See `hwtest-firmware.md`, last section.
