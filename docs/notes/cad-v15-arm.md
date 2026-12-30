# Robot arm v15 (Dec 22, 2026)

**Status Dec 30, 2026: printed and mounted on the robot** (photo). It sits on the old v14 base with the 20 kg shoulder servo; the claw shells are the blue ones. Not seen yet: the arm lifting and grabbing with the new parts.
- After the change: teach all arm poses and the pickup spot again, measure min and max of the shoulder.
- All robot models show this arm now: whole robot v18, web page, touch screen, pictures.

Delivered as a **Fusion 360 script** (`HTFMORT_arm_v15.zip`), not STL/STEP: Mohamed wants to be able to modify the whole design. It builds sketches, extrudes and about 55 user parameters. Tested against a stand-in for the Fusion API.

Kinematics are the same as v14 (pivot, reach, hinge positions, claw centre), so taught poses stay valid. Arm frame: origin = shoulder shaft, X along the arm, Y across (piston at +15.8), Z up. In chassis coordinates: rotate -90 deg about Z, then move (-16.85, -125, 176.2).

## Changes from v14
- Shoulder: one M3x8 centre screw clamps spine + 40 kg metal horn + servo shaft (v14 had an open 16 mm hole there).
- Both piston U brackets are now also held by an M4x20 through their side holes, with captive nuts. Rear bracket turned base-down so the centre screw stays reachable.
- Claws: M2x6 centre screw clamps claw + horn + servo shaft (v14 hole was wider than the screw head), plus two M2x8 through the horn arm.
- Claw servos go in from below, 40 kg servo from behind: cables never pass through a closed hole. Cable hole 9.5 x 3.9 between the claw servos, zip-tie slots on the spine, space for the piston cable gland (gland up).
- Separate slide rail (new part); 38 mm still guided at full extension (was 20).
- More plastic at the two front deck screws of the base (was 0.3 mm). The v14 base still fits the new spine, but keeps the old servo cable problem.

## Checked
- No interference between parts and hardware at piston 0/25/50 and claws 0/20/45 deg.
- Whole arm against the v14 robot model: clear from -90 to +50 deg shoulder, piston 0-50, claws open and closed. At 55 deg the spine touches the chassis.

## To check on the real parts
- 40 kg horn top height (6.0 mm assumed, `horn_top`), ES08MA horn top (8.0 above the arm centre line, `claw_horn_top`), ES08MA centre screw M2 with about 2.9 mm of thread.

## Second check, December 27, 2026
Kept as it is. The base stands on the old arm mounts (round or rails), all five holes line up. Order matters: base onto the mounts first (5x M3x8), then the 40 kg servo from behind, because the servo covers two of those screws.
- Arm swept from -90 to +55 degrees over the round mounts and the new camera support: nothing touches, smallest gap 3.3 mm (4.3 mm at 50).
- Calculated with the servo at its limit (4 Nm): the new base moves half as much as the v14 base, highest stress 11 instead of 20 MPa. Printed part only, not measured.
- Two print files, already turned: one without supports, one with (base and claws).

## Third check, December 27, 2026: photos and videos of the v14 arm
What was wrong on the robot: the horn was held by one screw at its tip, so the spine lifted off the horn at the servo shaft and the whole arm swung sideways. The claws were also held by one screw each, the front bracket nut cut into the spine, and tape held the cables.
- Already solved in v15: centre screws at the shoulder and in both claws, and the spine is shorter at the front.
- Mistake found in v15: the guide asked for two screws in the horn arm. Its holes are only 4 mm apart, so two screw heads don't fit, and the seat had a 1 mm step. Now one M3x8 on a flat seat.
- More plastic around the five cover inserts, the slide rail screws and the front bracket nut. Slots for zip ties on carriage and base.
- The old v14 base with its servo can stay on the robot: the new arm passes it from -90 to +50 degrees with at least 2.1 mm.
- Open: the U bracket's height (drawing 9.0 mm from the base to the hole, the photo looks more like 10). Measure before printing spine, rail and carriage. `bracket_h` works from 9 to 11.
- Not known: how much play the 40 kg servo's own shaft has. That part of the wobble stays.

## Assembly guide (Dec 28, 2026)
`assembly_guide/HTFMORT_arm_v15_assembly_guide.pdf` in the arm folder: 13 picture pages, drawn from the CAD parts. The order was tested in the model: every part slides in freely and a key reaches every screw. Not tried with real parts yet.
- Order: inserts and nuts, metal horn, U brackets, piston from the front, cover, claw servos, slide rail, carriage, onto the robot, claws, cables.
- **Camera tilt to 68 before the arm goes on.** With the camera at 90 (50 degrees down) the arm cover hits the camera tray while it is pushed onto the shaft.
- Shoulder servo at 90 = arm about 20 degrees down, the middle of its travel (-90 to +50).
