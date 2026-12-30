# Robot arm v15 (Dec 22, 2026, changed Dec 27, on the robot since Dec 30)

**Status Dec 30, 2026: printed and mounted on the robot** (photo, confirmed by Mohamed). White arm, blue claws, on the old v14 base with the 20 kg shoulder servo on CH1. Not seen yet: the arm lifting and grabbing with the new parts.
- To do: teach the arm positions and the pickup spot again, measure min and max of the shoulder and both claws.
- All robot models show this arm now: whole robot v18, web page, touch screen, pictures.

Fusion 360 script plus STL, STEP and 3MF. Laptop: `hardware\cad\01_arm\v15_on_the_robot`. Guide: `HOW_TO.txt`, pictures: `assembly_guide`. About 55 user parameters. The script is tested against a stand-in for the Fusion API.

Kinematics are the same as v14 (pivot, reach, hinge positions, claw centre). The horns may sit a tooth differently, so teach the poses again anyway. Arm frame: origin = shoulder shaft, X along the arm, Y across (piston at +15.8), Z up. In chassis coordinates: rotate -90 deg about Z, then move (-16.85, -125, 176.2).

## Assembly guide (Dec 28, 2026)
`assembly_guide\HTFMORT_arm_v15_assembly_guide.pdf`: 13 picture pages, drawn from the CAD parts, plus one PNG per step. The order was tested in the model: every part slides in freely and a key reaches every screw.
- Order: inserts and nuts, metal horn, U brackets, piston from the front, cover, claw servos, slide rail, carriage, onto the robot, claws, cables.
- **Camera tilt to 68 before the arm goes on.** With the camera at 90 (50 degrees down) the arm cover hits the camera tray while it is pushed onto the shaft.
- Shoulder servo at 90 = arm about 20 degrees down, the middle of its travel (-90 to +50).

## Decision, Dec 27, 2026
Mohamed: "Keep the mount on the upper deck as it is so i don't have to remove anything from the deck." The old round arm mounts stay. The old white v14 base stays too: the new arm fits on it.

## What the photos and videos of the v14 arm showed (Dec 27)
- The metal horn was held by one screw at its tip. The spine lifts off the horn at the servo shaft and the whole arm swings sideways. v15: centre screw M3x8 through spine + horn + shaft.
- Each claw was held by one screw, no centre screw. v15: centre screw M2x6 plus two M2x8.
- The front bracket nut cut into the end of the spine. v15: the spine ends 16 mm earlier.
- Tape held cables and plugs. v15: zip-tie slots on spine, carriage (new) and base (new).

## Other changes from v14
- Both piston U brackets are also held by an M4x20 through their side holes, with captive nuts.
- Claw servos go in from below, the shoulder servo from behind: cables never pass through a closed hole.
- Separate slide rail (new part): 38 mm still guided at full extension (was 20).

## Changed in v15 on Dec 27
- Horn arm: ONE M3x8, not two (the holes are 4 mm apart, two heads don't fit), on a flat seat, with an M3 nut behind the horn if the hole has no thread.
- More plastic: five cover inserts, slide rail screws (was 0.3 mm), front bracket nut.
- Zip-tie slots: two on the carriage behind the claw servos, three pairs on the base.

## Good to know for a reprint
- **U bracket height:** outside of its base to the middle of the side hole. Drawing says 9.0 mm, his photo looks more like 10. It decides spine, slide rail and carriage. Parameter `bracket_h`, tested from 9 to 11. The printed parts were made for 9.0.
- M2x6 in the claw servo shaft: about 3 mm of thread expected.
- Play in the shoulder servo's own shaft is unknown, that part of the wobble would stay. If it's too much: a second support on the other side, with a pin in the 7.2 mm hole of the cover, which is exactly on the shoulder axis.

## Checked in the model
- Arm swept from -90 to +50 deg, piston 0 to 50, claws open and closed, over the round mounts and next to camera support v15: nothing touches, smallest gap to them 4.3 mm at 50 deg. At 55 deg the spine touches the chassis.
- On the old base at least 2.1 mm, on the new base 1.3 mm.
- Whole robot v18 (Dec 30), arm level: arm and camera support touch nothing.
- Bracket base screws M3x6 need a low head (max 2.7 mm) if the bracket is 9.0 mm.
- With the new base: base onto the mounts first (5x M3x8), then the servo from behind. Two of the base screws are behind the servo.
- Calculated with the servo at its limit (4 Nm): the new base moves half as much as the v14 base, highest stress 11 instead of 20 MPa (printed part only, not measured).

## Print files
1. `HTFMORT_arm_v15_print_1_no_supports.3mf`: spine, slide rail, cover, carriage
2. `HTFMORT_arm_v15_print_2_with_supports.3mf`: claws
3. `HTFMORT_arm_v15_print_3_base_only_if_needed.3mf`: base, with supports (not needed, the old base stayed)
