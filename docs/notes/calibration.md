---
name: calibration
description: Calibrate page (black, green, red, silver, camera position, distance): how it measures, what was tested
---
# Calibrate page (Dec 29, 2026, simulator and recordings only, not on the real robot yet)

**Why:** Mohamed asked what to do when the competition has no straight line, then wanted one tab with every calibration, the preview and the camera views, red too, and the straight line check as an option.

**Answer to his question:** only the camera position needs a straight line, and that stays saved from home. Colours can be calibrated on any piece of the field.

## The page
Own tab "Calibrate" after Line (key 9, so keys 1 to 8 stay as they were). The stage (3D, Top, Side, Map, Camera) travels between Line and Calibrate. On Calibrate the map also paints green and red (`/cam.mjpg?view=cal`). "Preview" is the same switch as on Line. The words Black, Green, Red, Silver light up when the last picture had them.

| Card | Sets | Needs |
|---|---|---|
| Black line | `black_ratio`, `black_max_v` | 6 cm of line, any shape, mostly floor |
| Green squares | `green_h`, `green_s`, `green_v` (measuring unchanged) | one or more squares |
| Red goal strip | `red_h` (new), `red_s`, `red_v` | the strip, no carpet beside it |
| Silver strip | `silver_hi`, `silver_s` (new, start values = the old fixed ones) | straight in front of it, black calibrated first |
| Camera position | tilt, roll, height, turn, side offset | straight line. "Only tilt and height": just floor, the rest stays |
| Driven distance | `enc_mm` | Start here, drive exactly 1 m on Drive, Save |

- Every card: a stamp (when, or "changed by hand since"), old and new values, Undo / Redo, "Set it by hand" with the sliders. Stored in config.json under `calib`. Nothing changes until a button is pressed.
- **Refuse bent lines** (`cal_straight`, standard on): the nearest 25 cm must be straight (4 mm), at least 15 cm in one piece, without a crossing and within 15 degrees. Otherwise nothing is saved. Off: it calibrates and warns.
- **Moved here** from Line: Calibrate green, Calibrate on a straight line, the colour sliders, Camera position. On Line there are buttons "Calibration". Save tilt and Save arm pose stayed on Line > Camera & arm. "Defaults" on Line now also keeps `enc_mm` and `cal_straight`; it still resets the colours.
- Calibrating the camera on a line first moves the camera to the saved run tilt, as before. Nothing else moves.

## The length of the line (Dec 30, his wish)
With Preview on and no run active, the Camera (Detections) and Map pictures show a white line along the middle of the black line in front of the robot, a mark every 5 cm (numbers every 10 cm) and its length: "to the crossing", "to its end" or "in view" (it goes on out of the picture).
- Use: ruler on the line, compare. The length comes from the saved camera position, so if it is wrong, that is wrong: 10 % too much height showed 23.4 cm instead of 21.6. Tick "0" is where the line comes into view.
- `linevision.py` `ruler(bgr, K, seq)`: own finer map (2 mm, 640 mm far, the normal one ends at 486), the same line as the run sees, straight pieces with real corners. Only for the pictures: the run never uses it. It takes at most a quarter of the time, so the drawing can lag a little on the Pi.
- `vision.line_length()`: `{"mm", "to"}` (crossing, end, view) or None, for the touch screen. Not to be asked during a run.
- The run: 30 fields before and after, 29 finish both times, old and new `linevision.py` the same on 1032 recorded pictures.
- Tested, simulator: 17 shapes with known lengths, all within 6 mm (`tests/calibrate/ruler.py`). Drawn on all 1032 recorded pictures: follows bends and zigzags. The true lengths there are not known, so the real ruler test is open. Off the mat it can measure the carpet's pattern, like the line search itself.

## How it measures (`linevision.py`: `calibrate_black`, `_red`, `_silver`, `_floor`, `_straight`)
- Black: finds pieces as thick as the tape. The limit is halfway between tape and floor, so the line keeps its real width. The highest brightness follows from the brightest floor in view.
- Red: limit between the strip and the reddest floor. The hue range only gets wider than the standard, never narrower.
- Silver: tries the settings with the search of the real run and takes the middle of those that find a band as deep as the tape.
- Server: ops `calibrate` {what} and `cal_undo` {what}. The old ops still work. Simulator only: `SIMPOSE x y degrees` puts the robot somewhere on a field.

## Tested
- Old and new `linevision.py` on 1032 recorded pictures: exactly the same, so line following doesn't change until he calibrates.
- Black calibrated on one picture of a recording gives 0.49 to 0.61 (his own: 0.59) and finds the line in the whole recording about as often as his values (49 to 52 against 49, 59 against 60, 43 against 43, 109 to 111 against 113 pictures).
- Straight line check on his recordings: straight pieces accepted, zigzags, bends and crossings refused.
- Simulated fields before and after: 29 of 30 finish both times (`f_silver` has no goal). Single runs swing a lot. Repeats: `f_curves` 11x each, `f_cross_R` and `f_side2_L` 3x each: all finished. On `f_curves` the robot drove back along its own way in 1 of 11 runs before and 3 of 11 after. Checked why: every live picture of 4 fields through old and new code from the same state: 0 of 1825 differ, so it is not from this change. The driving back itself is an old weakness, still open.
- Page: `tests/calibrate/page.py`, phone and laptop size, every button, no console errors.

## Open
- Length of the line against a real ruler on the mat.
- First try on the real robot, in the light of the field.
- Silver was only measured in the simulator: there is no recording with a real silver strip. Real tape shines differently from every side.
- Red was measured on the red edge of his mat. Try it with real goal tape.
- `enc_mm` still has the calculated 0.0859 until he drives the measured metre.
