HTFMORT ARM v15 - FUSION SCRIPT

RUN IT
1. Unzip. Keep the folder name HTFMORT_arm_v15 (it must match the file names).
2. Fusion: Utilities > Scripts and Add-Ins (Shift+S) > "+" > add from this computer > pick the folder HTFMORT_arm_v15.
3. Select HTFMORT_arm_v15 > Run. Leave Fusion alone until the bar finishes (about 185 features).
4. The last window says "All 7 parts match the tested model" if everything is right.
New design: the shoulder shaft is at 0,0,0. Robot design: answer Yes to put the arm at its place (chassis file coordinates).

CHANGE IT
Modify > Change Parameters: holes, inserts, nuts, piston length, servo and horn sizes, clearances, wall thicknesses.
Every sketch and extrude has a name in the timeline (one group per part).
REF_... = simple copies of the bought parts, only to check the fit. Don't print them.
Print: right-click a component > Save As Mesh.

PRINT
Ready to print, already turned: HTFMORT_arm_v15_print_1_no_supports.3mf and HTFMORT_arm_v15_print_2_with_supports.3mf
(base and claws: switch supports on, type tree). Bambu A1, PLA Silk+, 0.2 mm layers, 4 walls, 25 % infill.
Positions, if you export the parts yourself:
arm_base            standing on its foot, supports only for the 40 mm wide servo window
arm_1_spine         flat side (servo side) down
arm_2_cover         flat outside down
arm_3_carriage      as modelled, plate down
arm_3b_slide_rail   flat, lying on its long side
arm_4 / arm_5 claws as before, with supports

SCREWS
Base on the old mounts 5x M3x8     from above, into the inserts of the old round arm mounts (they stay on the deck)
Shoulder centre        1x M3x8     spine + metal horn + servo shaft, through the big hole in the cover
Horn arm               2x M3x8     through the slot of the spine
Rear bracket, side     1x M4x20    from the cover side, nut in the spine
Front bracket, side    1x M4x20    nut in the inner cheek of the carriage
Bracket bases          2x M3x6     LOW head (max 2.7 mm high), into inserts
40 kg servo            4x M4x10    from behind, nuts in the front of the base
Cover                  5x M3x8     into inserts
Slide rail             2x M3x8     into inserts
Claw centre            2x M2x6     claw + horn + servo shaft (M2x8 is too long, it hits the bottom of the thread)
Claw horn arm          4x M2x8     from below, nuts on top of the claw
Claw servo ears        4x M2x6     from below, nuts on top of the plate
M3 heat-set inserts    9           6 in the spine, 3 in the carriage

ASSEMBLY ORDER
1. Inserts and nuts. FIRST screw the base onto the old arm mounts (5x M3x8), THEN push the 40 kg servo in from behind (4x M4x10).
   With the servo in place you can't reach two of the five base screws any more.
2. Both U brackets with their M3 base screws. Metal horn into the spine.
3. Claw servos into the carriage from below. Cables up through the middle hole.
4. Slide rail through the guide of the spine, then onto the carriage.
5. Piston into both brackets, cable gland UP. Cover on, then the two M4x20.
6. Set the shoulder servo to its middle position, push the arm on, M3x8 in the centre.
7. Cables: zip ties in the slots of the spine. Leave a loop for the 50 mm piston travel and one at the shoulder.
