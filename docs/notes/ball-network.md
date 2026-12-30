# Ball network "BallNet" (Dec 29, 2026)

**State: trained and built in, measured on recorded pictures and in the simulator only. Not yet on the real robot.**

## Why
Mohamed wanted balls found much better, with "YOLO or something better". The old way (circles + 3D bumps) took
patterns of the carpet for balls and missed real ones.

## What was decided and why
| Way | Result |
|---|---|
| YOLO26n on the Pi | about 65 to 140 ms per picture (640 px, Ultralytics' own table for the Pi 5), licence AGPL, "only retrained" was not enough for the 2025 committee |
| YOLO nano on the OAK-D Lite itself | possible (YOLOv8n 416 px: 31 pictures/s, Luxonis table), but needs a converter for its chip and shares the camera's chip with the depth |
| **Own tiny network on the Pi (taken)** | 353,521 numbers, 1.4 MB, runs with the OpenCV that is on the Pi already, nothing to install, easy to explain |

## Rules
- Final 2027 rules (read as a summary, not word for word): trained networks are not mentioned. The robot must be mainly the team's own work (4.2.1), no ready
  parts that solve a whole task (4.2.3), name other people's work (1.4.4), say which AI tools were used and how (1.4.6), explain the robot (4.4.4).
- June 2025, committee in the forum: YOLO only if the team understands it, and just retraining on own pictures is not enough "development".
- Italian 2027 rules: not found. **Ask the Italian organisers, and the committee if in doubt.**
- For the documentation: name "Evacuation Zone" by the team Overengineering (CC BY 4.0) and Claude.

## How it works
Picture 320 x 240 -> 40 x 30 cells -> per cell: silver?, black?, centre, size. In `pi/vision.py` (`BallNet`,
`Detector._ai_check`), model `pi/models/ballnet.onnx`. After it, geometry checks: touches the floor, 25 to 120 mm,
not flat. The depth of a mirror ball is only used if it agrees with the geometry. The robot's own blue dome is not taken
for a ball. A new ball needs "AI must be sure" (0.5), a ball that is already a target only 0.6 x that.
Page: Rescue > Detection > **Who looks**: AI / Classic / Both. If the model can't be loaded, the classic way works and the page says it.
Line following is not touched: the network only runs when balls are looked for.

## Training
2896 real pictures by Overengineering + 15,200 computer-made ones (silver balls calculated as mirrors, matt ones too, carpet and
arm cut out of our own first recording). 24 rounds + 8 rounds with matt and near balls. All programs: `tests/ball-network` in the pack.

## Measured (same pictures for both)
| | Classic (before) | BallNet |
|---|---|---|
| 215 real pictures, 662 silver and black balls: found | 309 (47 %) | 608 (92 %) |
| ... false balls | 229 | 7 |
| Own camera, 40 pictures with the blue ball on the carpet: found | 26 | 40 |
| ... false balls in 55 pictures | 197 | 0 |
| Time per picture on the training computer | 95 to 125 ms with depth | about 10 ms |

Honest limits: the 215 pictures come from another robot's camera, without depth, which is unfair to the classic way (it uses
depth). The carpet and the arm in the training come from the first own recording, so that number is a bit flattering.
In the simulator BallNet sees the silver ball at 1.3 m only after driving closer, classic saw it from the start.
There is no own picture of a silver or black ball yet. The time on the Pi is not measured, the page shows it.

## Tests
- Ball collecting, whole server with the simulated robot, 3 balls: BallNet 11 of 11 runs got all three (51 to 69 s). Classic, same
  simulator: 5 of 8 runs got all three (52 to 63 s), in 3 runs it stayed at the first ball and closed the claw again and again
  without getting it. In two more short runs the same: the ball lay just outside the claw. Not studied further, classic had
  several runs at once on the computer.
- Line following before / after, simulator: f_curves, f_cross_L, f_cross_R, f_cross_S, f_dead, f_gap, f_obst, f_tour, f_silver,
  f_octa90: all finish with 0 hits, same times. No line file was changed.
- Web page: 1366 x 768 and 390 x 844, no script errors, nothing wider than the screen, the choice is saved.
- Found by the tests and fixed: the first network lost a matt silver ball close to the claw, so 8 more rounds with matt and near balls.

## To do on the robot (Mohamed)
1. `update_pi.bat` (no firmware upload).
2. Rescue > Detection: press Defaults, then Save (the old settings on the Pi wanted 10 pictures in a row and ignored small balls).
3. Silver and black ball on a white floor: does it circle them, with the right name? Read the ms next to "Sphere detection".
4. Press Record (60 s), move the balls around, also near the claw. Copy `pi/snapshots` to the laptop: the network gets trained with them.
   The training goes on from `tests/ball-network/ball2.pt`.
5. Teach the pickup spot again (the network places the centre a little differently), then Aim, Approach, Collect.
