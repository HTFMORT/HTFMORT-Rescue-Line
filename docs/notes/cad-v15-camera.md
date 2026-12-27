# Camera support v15 (built Dec 26, 2026, changed Dec 28)

Status Dec 28, 2026: the first version is printed and on the robot. The tray fits. The frame gets a reprint: the camera often did not turn.

## Changed Dec 28: why it did not turn, and the fix
Seen in his video of Dec 27: small jerks, the servo whines, sometimes it turns and sometimes not.
- **My design mistake:** the M4 hinge screw and the M3 brake screw press on the frame. The ES08MA has about 16 to 20 N cm at standstill. Calculated (friction 0.3 assumed): M4 done up by hand brakes about 4 times that, the brake screw about 18 times, and from "touches" to "too tight" is less than one degree of screw turn.
- Weight is not the problem: 103 g, 0.9 to 2.2 N cm. It always pulls the same way, so it already takes out the gear play and no brake is needed.
- A stiff USB cable with a short free end can stop the servo too (estimated, not measured). Leave a loose loop of about 15 cm.
- The leftover thin bar over the servo window (it broke in printing) carries nothing and can rub on the tray from about 25 degrees if it stands 1 to 2 mm too high. Removed.

New:
- `hinge_sleeve`, a small printed tube with a collar (outside 6.75, hole 4.3, 5.95 long + collar 11.6 x 1.6). M4x16 clamps it onto the tray, the frame turns freely around it (hole 7.2). The screw can be tight.
- No brake screw and no slot for it. The insert in the left ear of the tray is not used any more.
- Deck mount as Mohamed asked: 5 x M3x10 **from above**, 5 M3 nuts under the deck. The deck holes are 3.2 to 3.3 mm, so M4 does not go through. Three screws stand free at the back. The two left deck holes are right under the left cheek, so the cheek has an opening there: screws and L key go in from the side.
- Room checked for the heads, a 2.5 mm L key (18 mm short arm) and the nuts, also with the camera mounted. The two left screws are easier before the new arm base is on.
- The printed tray stays. The old frame can stay too: drill its hinge hole to 7 mm, cut the bar off, use the sleeve.
- Checked: 25 to 75 degrees in half-degree steps with the real screws, also with every printed wall 0.1 mm too thick, nothing touches. Sideways stiffness at the hinge 250 N/mm (first version 532), at the servo 506 (573): a push of 5 N moves the hinge about 0.02 mm. Not checked: a real print of the new frame.
- Use 68 to 112 on the slider: from 72 degrees on, tray and servo are only 0.1 to 0.35 mm apart.

Two printed parts instead of five: `cam_frame` (one piece, two cheeks) and `cam_tray` (one piece, no lid). For the OAK-D Lite and the ES08MA servo.

## Files
- Laptop: `hardware/cad/02_camera/v15_new_not_printed_yet`: `HTFMORT_camera_reprint_frame_and_sleeves.3mf`, `HTFMORT_camera_sleeves_only.3mf`, `HTFMORT_camera_v15_print.3mf` (everything), STL, STEP, Fusion script, `HOW_TO.txt`, `assembly.png`, `whats_new.png`
- Whole robot v17 (arm v15, speaker box v1, camera support v15): a separate archive (it contains the makers' models)
- `3D ROBOT PARTS` is the clean folder for all printed parts.

## Why the old one moved
Measured in his video of Dec 26 (hand held, so only roughly): pushing with a finger moves the front edge of the camera about 2 mm and its right end 1 to 1.5 mm sideways, while the base plate stays still. A stiffness calculation says the plates themselves hardly bend, so most of it is play.
- The two plates of the v3 mast that hold the tilt axis were 21 mm apart, for a camera 91 mm wide. Now 51 mm.
- Servo gears and horn have play and nothing took it out. The centre screw of the horn was missing (not reachable).
- The M4 camera screws were too long and stopped in the thread before clamping.

The calculation gives the new frame 1.6 times the sideways stiffness of the old mast (only the printed part, same material, held at its screws).

## New design
- Left: M4x16 with captive nut, turning on the hinge sleeve (see above).
- Right: the horn is screwed to the servo first, then both slide in through a key-shaped window. 2 x M3x10 from the back clamp the horn in the tray.
- Tray: back 4.5 mm, so M4x10 (or M4x8) holds the camera.
- Feet on 5 real deck holes, 5 x M3x10 from above + M3 nuts under the deck. At least 31 mm of free room under each hole.
- 2 M3 inserts in the tray (horn clamp), 2 x M2x8 + nuts for the servo.
- Prints without supports. PLA Silk+, 0.2 mm, 4 walls, 25 %.

## Checked in the model
- Tilt 25 to 75 degrees free, then the tray meets the frame or the servo. With the horn put on at 90 that is about 65 to 115 on the servo.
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
