# Printed parts

<img src="../../media/images/cad_robot.jpg" alt="The robot in CAD, version 18" width="100%">

- `STEP`: for changing the parts. They are in the coordinates of the chassis, so they appear at their place on the robot. Exceptions: the v14 arm, the old camera tray and mast, the power shelves and the front face have their own zero point.
- `STL`: for printing. Already turned the right way and lying on the bed.
- `Fusion_script`: builds the part in Fusion 360 with sketches and parameters. Open Utilities > Scripts and Add-Ins, press + and pick the folder.

| Folder | What | Supports |
|---|---|---|
| [`01_arm/v15_on_the_robot`](01_arm/v15_on_the_robot) | The arm on the robot since December 30, 2026: 7 parts, Fusion script, ready 3MF, guide with pictures. Only its base is not in use, the old v14 base stayed on the deck | only the two claw shells |
| [`01_arm/v14_older`](01_arm/v14_older) | The arm before. Its base is still in use | spine, carriage and claw shells |
| [`01_arm/deck_rails_for_both`](01_arm/deck_rails_for_both) | Feet of the arm base, fit both arms | no |
| [`02_camera/v14_and_older`](02_camera/v14_and_older) | Camera mast, tray, lid and feet | tray |
| [`02_camera/v15_on_the_robot`](02_camera/v15_on_the_robot) | The camera mount on the robot since December 30, 2026: 2 parts and a hinge sleeve, Fusion script, ready 3MF, instructions with pictures | no |
| [`03_stm32_base`](03_stm32_base) | Plate and two rails under the Nucleo | no |
| [`04_raspberry_pi`](04_raspberry_pi) | Rail and two pedestals | no |
| [`05_motor_driver`](05_motor_driver) | Two rails for the Yahboom driver | no |
| [`06_relays`](06_relays) | Two rails | no |
| [`07_servo_board_pca9685`](07_servo_board_pca9685) | Two beams | no |
| [`08_speaker_box`](08_speaker_box) | Box, cover, nut bar, washers, Fusion script, ready 3MF | no |
| [`09_control_panel`](09_control_panel) | Base and face with the screen | no |
| [`10_power_shelves`](10_power_shelves) | Left: power rail, right: perfboard | no |
| [`11_front_face`](11_front_face) | The face on the front of the middle deck, 3 pieces | no |
| [`12_tools`](12_tools) | Key for the screws of the speaker box, 1 dot = tight, 2 dots = loose | no |

**Print settings:** Bambu Lab A1, PLA Silk+, 0.2 mm layers, 3 walls, 15 % infill, elephant foot compensation 0.15 mm.

**Holes:** M3 heat-set inserts need 4.85 mm for the first 3.2 mm, then 4.2 mm down to 7 mm. M2 screws use nuts in 4.4 mm pockets.

The whole robot (v18) was checked for collisions in CAD. The models of bought parts belong to their makers and are not included, see [THIRD_PARTY.md](../../THIRD_PARTY.md).

| | |
|---|---|
| <img src="../../media/images/cad_camera_support.jpg" alt="Assembly of the new camera mount"> | <img src="../../media/images/cad_speaker_box.jpg" alt="Speaker box under the control panel"> |

Licence: [CERN-OHL-P 2.0](../../licenses/CERN-OHL-P-2.0.txt)
