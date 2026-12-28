# Camera support v15 (built Dec 26, 2026, changed Dec 28 and 29)

Status Dec 29, 2026: the first version is printed and on the robot. The tray fits. The frame gets a reprint: the camera often did not turn. Before the reprint there is a 10-minute test with the old parts (`test_before_printing.png`).

## Changed Dec 29: the final hinge
Mohamed asked if it is sure to turn before he prints it. A new check showed that the version of Dec 28 was not safe enough:
- The hinge hole had only about 0.2 mm of air on each side. If the servo sits half a degree crooked, its shaft and the hinge fight each other.
- One million simulated supports with random print errors (loose USB cable, servo at half of its force, normal print): version of Dec 28 turns in about 4 of 10, the new one in about 97 of 100, with the full servo force in all of them. A stiff cable tied short makes it fail. Friction, stiffness and print errors are assumed, so the numbers only compare the versions.
- A second, independent check found: the outer horn screw M3x10 is slightly too short (needs M3x12), the zip-tie slots on the frame lead to a cable that is too short, and the tray can slide on the horn before it is clamped.

New:
- **The servo alone carries and turns the camera.** The left hinge is loose on purpose: hole 11 mm, `hinge_sleeve` 7.6 mm outside, 4.3 hole, 6.3 long + collar 15 x 1.6. It only catches the camera on bumps. If the camera wobbles sideways too much: a thicker sleeve (parameter `sleeve_d`), not a tighter screw.
- M4x16 clamps the sleeve onto the tray, never the frame. No brake screw, no slot for it.
- Servo turned from 35 to 40 degrees and 0.3 mm further out. Left cheek 4.9 thick, 0.8 mm air to the tray, sleeve 0.6 mm longer than needed.
- No zip-tie slots on the frame. USB cable: loose loop of about 15 cm, then the first tie.
- Horn clamp: M3x10 near the camera, M3x12 at the end. Pull the camera away from the servo until the horn tip touches the end of its pocket, then tighten.
- Deck mount as Mohamed asked: 5 x M3x10 **from above**, 5 M3 nuts under the deck. The deck holes are 3.2 to 3.3 mm, so M4 does not go through. The two left deck holes are right under the left cheek: opening in the cheek, screws and L key go in from the side. Easier before the new arm base is on.
- The printed tray stays. The old frame can't be used with the new sleeve.
- Checked: free from 22 to 81 degrees with the real screws, from 25 to 79 with the servo 1 degree crooked and the horn pushed to the side of its pocket. Stiffness at the servo 512 N/mm. Not checked: a real print, the real servo force, the real cable stiffness, the script in the real Fusion.
- Use 68 to 112 on the slider and look for the real ends: the teeth of the servo shaft can shift the numbers by up to 7.

## Dec 28: why it did not turn
Seen in his video of Dec 27: small jerks, the servo whines, sometimes it turns and sometimes not.
- **Design mistake:** the M4 hinge screw and the M3 brake screw press on the frame. The ES08MA has about 16 to 20 N cm at standstill. Calculated (friction 0.3 assumed): M4 done up by hand brakes about 4 times that, the brake screw about 18 times.
- Weight is not the problem: 103 g, 0.9 to 2.2 N cm. It always pulls the same way, so it already takes out the gear play and no brake is needed.
- A stiff USB cable with a short free end can stop the servo too (estimated, not measured).
- The leftover thin bar over the servo window (it broke in printing) carries nothing and can rub on the tray. Removed.

Two printed parts instead of five: `cam_frame` (one piece, two cheeks) and `cam_tray` (one piece, no lid). For the OAK-D Lite and the ES08MA servo.

## Files
- Laptop: `hardware/cad/02_camera/v15_new_not_printed_yet`: `HTFMORT_camera_reprint_frame_and_sleeves.3mf`, `HTFMORT_camera_sleeves_only.3mf`, `HTFMORT_camera_v15_print.3mf` (everything), STL, STEP, Fusion script, `HOW_TO.txt`, `assembly.png`, `whats_new.png`, `test_before_printing.png`
- Whole robot v17 (arm v15, speaker box v1, camera support v15): a separate archive (it contains the makers' models)
- `3D ROBOT PARTS` is the clean folder for all printed parts.

## Why the old one moved
Measured in his video of Dec 26 (hand held, so only roughly): pushing with a finger moves the front edge of the camera about 2 mm and its right end 1 to 1.5 mm sideways, while the base plate stays still. A stiffness calculation says the plates themselves hardly bend, so most of it is play.
- The two plates of the v3 mast that hold the tilt axis were 21 mm apart, for a camera 91 mm wide. Now 51 mm.
- Servo gears and horn have play and nothing took it out. The centre screw of the horn was missing (not reachable).
- The M4 camera screws were too long and stopped in the thread before clamping.

The calculation gives the first v15 frame 1.6 times the sideways stiffness of the old mast (only the printed part, same material, held at its screws).

## New design
- Left: M4x16 with captive nut, loose hinge with a sleeve (see above).
- Right: the horn is screwed to the servo first, then both slide in through a key-shaped window. M3x10 and M3x12 from the back clamp the horn in the tray.
- Tray: back 4.5 mm, so M4x10 (or M4x8) holds the camera.
- Feet on 5 real deck holes, 5 x M3x10 from above + M3 nuts under the deck. At least 31 mm of free room under each hole.
- 2 M3 inserts in the tray (horn clamp), 2 x M2x8 + nuts for the servo.
- Prints without supports. PLA Silk+, 0.2 mm, 4 walls, 25 %.

## Checked in the model
- Tilt 25 to 75 degrees free, then the tray meets the servo. With the horn put on at 90 that is about 65 to 115 on the servo.
- Manufacturer's camera model in the tray: no overlap, M4 holes within 0.1 mm.
- Both arms (v14, v15) from -90 to +55: smallest gap 7 mm. Nothing touches on the rest of the robot.
- STL and 3MF closed. Fusion script tested only with the stand-in, also with 26 changed sizes.
- Not checked: a real print, the real Fusion. The gear bump of the servo is taken from a photo.

## After mounting
Teach again: both camera poses (`cam_collect`, `cam_line`) and the pickup spot. Set the limits of "Camera tilt" (`cam_tilt` in the Pi's config.json, now 0 to 180) to about 68 and 112, after finding the real ends slowly.

## Measured (chassis coordinates)
- Pivot axis y -94.89, z 178.85, same as before.
- Camera frame (origin on the pivot, Y down from the camera, Z to its back): camera y -41.1 to -13.1, z -10.3 to 7.2, x 21 to 112. M4 holes at x 29 and 104, y -31.6. USB-C in the bottom edge at x 51, z -4.5, straight plug.
- Servo ES08MA: output face x 76.9, ears at x 82.4, ear holes 8.05 and 19.55 mm from the shaft. Horn arm x 70.9 to 72.9, tip 15.5 mm.
- Deck holes used: (30.67, -102.27), (30.67, -92.27), (52.8, -61.72), and the slots at (66.37, -61.72), (74.37, -61.72).

## Second check, December 27, 2026
Kept as it is. The script ran in the real Fusion. The frame stands straight on the deck, screwed from below. All four old camera mounts have to come off: three of them are exactly where the frame stands, and on top of them the camera would sit 12 mm too high. It uses the same deck holes.
- The support covers nothing of the three camera pictures between 25 and 75 degrees.
- Servo ear holes have the same spacing (27.6 mm) as the old printed mast.
