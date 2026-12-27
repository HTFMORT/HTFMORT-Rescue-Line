# Camera support v15 (built Dec 26, 2026, not printed yet)

Two printed parts instead of five: `cam_frame` (one piece, two cheeks) and `cam_tray` (one piece, no lid). For the OAK-D Lite and the ES08MA servo.

## Files
- Laptop: `hardware/cad/02_camera/v15_new_not_printed_yet`: `HTFMORT_camera_v15_print.3mf`, STL, STEP, Fusion script, `HOW_TO.txt`, `assembly.png`
- Whole robot v17 (arm v15, speaker box v1, camera support v15): a separate archive (it contains the makers' models)
- `3D ROBOT PARTS` is the clean folder for all printed parts.

## Why the old one moved
Measured in his video of Dec 26 (hand held, so only roughly): pushing with a finger moves the front edge of the camera about 2 mm and its right end 1 to 1.5 mm sideways, while the base plate stays still. A stiffness calculation says the plates themselves hardly bend, so most of it is play.
- The two plates of the v3 mast that hold the tilt axis were 21 mm apart, for a camera 91 mm wide. Now 51 mm.
- Servo gears and horn have play and nothing took it out. The centre screw of the horn was missing (not reachable).
- The M4 camera screws were too long and stopped in the thread before clamping.

The calculation gives the new frame 1.6 times the sideways stiffness of the old mast (only the printed part, same material, held at its screws).

## New design
- Left: M4x16 tilt screw with captive nut + brake screw M3x12 with washer in a curved slot. A little friction takes out the play. Never lock it while the servo is powered.
- Right: the horn is screwed to the servo first, then both slide in through a key-shaped window. 2 x M3x10 from the back clamp the horn in the tray.
- Tray: back 4.5 mm, so M4x10 (or M4x8) holds the camera.
- Feet on 5 real deck holes, 5 x M3x8 from below. At least 31 mm of free room under each hole.
- 8 M3 inserts, 2 x M2x8 + nuts for the servo.
- Prints without supports. PLA Silk+, 0.2 mm, 4 walls, 25 %.

## Checked in the model
- Tilt 25 to 75 degrees free, the curved slot is the stop. With the horn put on at 90 that is about 65 to 115 on the servo.
- Manufacturer's camera model in the tray: no overlap, M4 holes within 0.1 mm.
- Both arms (v14, v15) from -90 to +55: smallest gap 7 mm. Nothing touches on the rest of the robot.
- STL and 3MF closed. Fusion script tested only with the stand-in, also with 26 changed sizes.
- Not checked: a real print, the real Fusion. The gear bump of the servo is taken from a photo.

## After mounting
Teach again: both camera poses (`cam_collect`, `cam_line`) and the pickup spot. Set the limits of "Camera tilt" (`cam_tilt` in the Pi's config.json, now 0 to 180) to about 65 and 115, after finding the real ends slowly.

## Measured (chassis coordinates)
- Pivot axis y -94.89, z 178.85, same as before.
- Camera frame (origin on the pivot, Y down from the camera, Z to its back): camera y -41.1 to -13.1, z -10.3 to 7.2, x 21 to 112. M4 holes at x 29 and 104, y -31.6. USB-C in the bottom edge at x 51, z -4.5, straight plug.
- Servo ES08MA: output face x 76.9, ears at x 82.4, ear holes 8.05 and 19.55 mm from the shaft. Horn arm x 70.9 to 72.9, tip 15.5 mm.
- Deck holes used: (30.67, -102.27), (30.67, -92.27), (52.8, -61.72), and the slots at (66.37, -61.72), (74.37, -61.72).

## Second check, December 27, 2026
Kept as it is. The script ran in the real Fusion. The frame stands straight on the deck, screwed from below. All four old camera mounts have to come off: three of them are exactly where the frame stands, and on top of them the camera would sit 12 mm too high. It uses the same deck holes.
- The support covers nothing of the three camera pictures between 25 and 75 degrees.
- Servo ear holes have the same spacing (27.6 mm) as the old printed mast.
