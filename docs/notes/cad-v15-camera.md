# Camera support v15 (built Dec 26, 2026, changed Dec 28 and 29)

**Status Dec 30, 2026: printed, on the robot, and it works** (Mohamed: "worked very well", video). The camera turns with the servo every time.
- It has a small wiggle when he pushes it with a finger. He keeps it like that and decides later if it ever becomes a problem.
- He thinks the M4 screw is not tight enough. By design that screw only clamps the sleeve to the tray, the hinge itself is loose on purpose. If the wiggle has to go: print a thicker sleeve (`sleeve_d`), don't squeeze the hinge, or the servo gets stuck again.
- Still to do after the change: teach both camera poses and the pickup spot again, set min and max of the camera tilt.
- The camera support is in all robot models now: whole robot v18, web page, touch screen, pictures.

## Changed Dec 29, the version that is on the robot: horn screwed on, like on the claws
Mohamed: "This idea didn't really work well because the horn kept slipping, i like the horn idea you did on the claw arm servos".
- **Design mistake found:** the ears of the servo were 1.7 mm too far from the servo bottom in the camera model (18.5 instead of 16.75 mm, manufacturer drawing). His own measurement of Nov 7 (servo bottom to top of the horn = 30 mm) was in the notes, and the claws use it correctly. So the horn pocket of the old tray was about 1.3 mm too shallow: the tray pushed the horn off the shaft and was pressed against the left wall. This probably explains a good part of "sometimes it turns, sometimes not".
- Horn lies flat in the tray, 2 x M2x8 through its first and last hole (7.5 and 13.5 mm from the middle, opened to 2 mm), nuts on the other side.
- The small screw from the servo bag holds the horn on the shaft. It goes in from the left, through the hinge hole and the tray (screwdriver max 4.5 mm), only while the USB plug is out.
- Everything on the servo side is measured from the ears: `horn_top` 13.25, `horn_face` 12.6. **Measure before printing:** ears to top of the horn 12.7 to 13.8 mm.
- Left ear smaller, no insert, hole 5.2 for the screwdriver. Sleeve 1.0 mm longer than needed. More room next to the servo ears.
- The frame is the same as in the version before (11 mm hole on the left). Old frame and old tray don't fit any more.
- Checked: free from 22 to 81 degrees. Between 25 and 75 nothing touches with the servo 1 degree crooked and the horn 0.3 mm too high or too low. Every part can be pushed in and every screw reached. Not checked in the model: the cable stiffness.
- Limits: find the slider number where the camera looks 50 degrees down, then minus 22 and plus 22. The teeth of the shaft shift the numbers.
- Guide with pictures: `assembly_guide/HTFMORT_camera_assembly_guide.pdf`.

## Changed Dec 29, before that: the loose hinge
- **The servo alone carries and turns the camera.** The left hinge is loose on purpose: hole 11 mm, `hinge_sleeve` 7.6 mm outside. It only catches the camera on bumps. If the camera wobbles sideways too much: a thicker sleeve (parameter `sleeve_d`), not a tighter screw. Reason: a servo that sits half a degree crooked fights against a tight hinge.
- M4x16 clamps the sleeve onto the tray, never the frame. No brake screw, no slot for it, no zip-tie slots, no bar over the servo.
- USB cable: loose loop of about 15 cm, then the first tie. A stiff cable tied short can stop the servo (estimated).
- Deck mount as Mohamed asked: 5 x M3x10 **from above**, 5 M3 nuts under the deck. The deck holes are 3.2 to 3.3 mm, so M4 does not go through. The two left deck holes are right under the left cheek: opening in the cheek, screws and L key go in from the side. Easier before the new arm base is on.

## Dec 28: first look at "it doesn't always turn"
- The M4 hinge screw and the M3 brake screw pressed on the frame, many times harder than the small servo can push (calculated, friction 0.3 assumed).
- Weight is not the problem: about 100 g, 0.9 to 2.2 N cm. The ES08MA has about 16 to 20 N cm at standstill.

Two printed parts instead of five: `cam_frame` (one piece, two cheeks) and `cam_tray` (one piece, no lid). For the OAK-D Lite and the ES08MA servo.

## Files
- Laptop: `hardware\cad\02_camera\v15_on_the_robot`: `HTFMORT_camera_v15_print.3mf` (everything), `HTFMORT_camera_tray_and_sleeves.3mf`, `HTFMORT_camera_reprint_frame_and_sleeves.3mf`, `HTFMORT_camera_sleeves_only.3mf`, STL, STEP, Fusion script, `HOW_TO.txt`, `assembly.png`, `whats_new.png`, `test_before_printing.png`, `assembly_guide` (pictures of every step)
- Whole robot v18 (arm v15 on the old base, speaker box v1, camera support v15, side plates, front face): `3D ROBOT PARTS\00_whole_robot` (not on GitHub: it contains the makers' models)
- `3D ROBOT PARTS` is the clean folder for all printed parts.

## Why the old one moved
Measured in his video of Dec 26 (hand held, so only roughly): pushing with a finger moves the front edge of the camera about 2 mm and its right end 1 to 1.5 mm sideways, while the base plate stays still. A stiffness calculation says the plates themselves hardly bend, so most of it is play.
- The two plates of the v3 mast that hold the tilt axis were 21 mm apart, for a camera 91 mm wide. Now 51 mm.
- Servo gears and horn have play and nothing took it out. The centre screw of the horn was missing (not reachable).
- The M4 camera screws were too long and stopped in the thread before clamping.

The calculation gives the first v15 frame 1.6 times the sideways stiffness of the old mast (only the printed part, same material, held at its screws).

## New design
- Left: M4x16 with captive nut, loose hinge with a sleeve (see above).
- Right: the horn is screwed into the tray, the servo slides into it from outside (see above).
- Tray: back 4.5 mm, so M4x10 (or M4x8) holds the camera.
- Feet on 5 real deck holes, 5 x M3x10 from above + M3 nuts under the deck. At least 31 mm of free room under each hole.
- No inserts any more. 2 x M2x8 + nuts for the horn, 2 x M2x8 + nuts for the servo.
- Prints without supports. PLA Silk+, 0.2 mm, 4 walls, 25 %.

## Checked in the model
- Tilt 25 to 75 degrees free, then the tray meets the servo.
- Manufacturer's camera model in the tray: no overlap, M4 holes within 0.1 mm.
- Both arms (v14, v15) from -90 to +55: smallest gap 7 mm. Nothing touches on the rest of the robot.
- STL and 3MF closed. Fusion script tested only with the stand-in, also with 26 changed sizes.
- The gear bump of the servo is taken from a photo.

## After mounting
Teach again: both camera poses (`cam_collect`, `cam_line`) and the pickup spot. Set the limits of "Camera tilt" (`cam_tilt` in the Pi's config.json, now 0 to 180) as described above.

## Measured (chassis coordinates)
- Pivot axis y -94.89, z 178.85, same as before.
- Camera frame (origin on the pivot, Y down from the camera, Z to its back): camera y -41.1 to -13.1, z -10.3 to 7.2, x 21 to 112. M4 holes at x 29 and 104, y -31.6. USB-C in the bottom edge at x 51, z -4.5, straight plug.
- Servo ES08MA, measured from its bottom: ears 15 to 16.75, body top 19.65, gear head 24, top of the horn 30. Hub of the horn 4 high, arm 2 thick, holes at 7.5 / 10.5 / 13.5, tip 15.5 mm. Ear holes 8.05 and 19.55 mm from the shaft. In the frame the ears lie at x 82.7.
- Deck holes used: (30.67, -102.27), (30.67, -92.27), (52.8, -61.72), and the slots at (66.37, -61.72), (74.37, -61.72).

## Second check, December 27, 2026
Kept as it is. The script ran in the real Fusion. The frame stands straight on the deck, screwed from below. All four old camera mounts have to come off: three of them are exactly where the frame stands, and on top of them the camera would sit 12 mm too high. It uses the same deck holes.
- The support covers nothing of the three camera pictures between 25 and 75 degrees.
- Servo ear holes have the same spacing (27.6 mm) as the old printed mast.
