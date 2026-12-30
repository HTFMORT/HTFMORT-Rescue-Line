# The 3D robot of the web page and the touch screen

How `robot.bin`, `robot_top.png`, `robot_menu.png` and the robot pictures in `firmware/src/ui_art.c` are made from the CAD parts. Version 18, December 30, 2026: arm v15 on the old base, camera support v15, blue claws, side plates, front face.

| Step | File | Makes |
|---|---|---|
| 1 | `whole_robot.py` | the whole robot as STEP, collision check, pictures (CadQuery) |
| 2 | `tess.py`, `tess2.py`, `tess3.py` | triangles of all parts, one list (`tess18.pkl`) |
| 3 | `pack18.py` | `robot.bin`: fewer triangles, colours, moving groups (arm, slide, claws, camera), pivots |
| 4 | `frames.py`, `topweb.py` | 48 pictures all around and one from above, taken from the page's own 3D view |
| 5 | `screen_pictures.py <old ui_art.c> <new ui_art.c>` | swaps only the robot pictures in `ui_art.c`, icons stay |
| 6 | `menu.cpp` | the menu picture, built with `../touch-screen/build.sh` |

`robot3d.src.js` is the source of `pi/static/game/robot3d.js` (bundled with esbuild and three.js). Colours of the parts are at the top.

The CAD models of the bought parts are not in this repository, so steps 1 and 2 only run where they are. Paths have to be changed first. New part: add its name to the colour and group tables in `pack18.py`.
