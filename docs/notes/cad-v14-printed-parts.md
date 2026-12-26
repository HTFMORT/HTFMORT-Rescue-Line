# RoboCup robot — printed parts v14 (2026-11-14, rev b)

All parts are exported in the chassis frame (upper deck top Z = 140.2295, middle deck top Z = 98.1215, front = −Y, centreline X = 9). Deliverables: `robot_v14_print_parts.zip`, `robot_v14_full_assembly_step.zip`.

## Style rules used
- 45° corners and haunches everywhere, no round posts, no hexagon holes, supports aligned with the deck axes.
- Every support bolts to an existing deck hole or slot: M3 heat-set insert in the foot (Ø4.85 × 3.2 mm, then Ø4.2 to 7 mm), M3 screw from under the deck.
- M2 boards use captive nuts: Ø2.5 hole, pocket 4.4 mm across flats × 2.0 mm, side-entry slot.

## Part list
| Part | Replaces | Fasteners |
|---|---|---|
| arm_rail_side, arm_rail_rear | arm_leg_L0, L1_L2, L3, L4 | deck bolts (−12.72,−102.28) (−12.72,−92.28) (−34.86,−61.72) (−48.46,−62.0); 5 top inserts unchanged |
| cam_rail_side, cam_rail_rear | cam_leg_M1, M2_M3, M4, M5_M6 | deck bolts (29,−126.4) (30.69,−102.28) (30.69,−92.28) (66.37,−62) (74.37,−62); 6 top inserts unchanged |
| arm_base | v13 arm base | the user's own edited version (wider plate/gusset windows) + 7.5 × 3.6 mm cable notch at the rear end of the servo window; shoulder servo 4 × M4 through bolts with captive nuts (7.3 AF) |
| cam_mast (rev b, braced) | v3 mast | v3 geometry kept (same holes, the printed tray fits) + hollow 5 mm "A" frame tying the two blades together (X 61–79.6) and a hollow gusset outside the inner blade (X 34–58.5); pivot hole Ø3.5 → Ø3.3; ≥1.5 mm clearance to tray, camera and servo over 35–60° tilt; 18.6 → 29.0 cm³ |
| arm_1…5 (spine, cover, carriage, shells) | arm 50 mm version | shells rebuilt for the real ES08MA horn stack (horn top 30 mm above servo bottom); carriage servo windows +0.35 mm and ear reliefs; M2 Ø2.5, nuts 4.4 AF; spine tab raised 31.5 → 33.5 (rev b) so the roof over the horn-arm pocket is 2.5 mm instead of 0.5 mm |
| driver_rail_front / rear | 4 driver legs | Yahboom holes are Ø2.5, 58 × 49 mm: M2 × 8 + captive nuts; deck bolts (−27.52, 32.67) (30.47, 32.67) (−27.52, 81.68) (30.47, 81.68) |
| pi_rail_front, pi_pedestal_rear_left / right | 4 Pi legs | bare Pi 5, M2 × 8 + captive nuts; deck bolts (−12.52,−62.36) (30.47,−62.36) (−12.52,−13.36) (30.47,−13.36) |
| relay_rail_front / rear | new | relay 46 × 34 mm M3 holes centred on X = 9, board bottom Z = 152.3; front rail on deck slot Y = 74.64, rear rail on the panel base plate slot Y = 106.64, bolts at X = −21 and 39 |
| pca9685_beam_left / right | previous beams | nut pockets widened to 4.4 AF, holes Ø2.5 |
| stm32_plate_bridge, stm32_rail_front / rear | — | unchanged |

Pi and Yahboom boards now sit 12 mm above the middle deck (was 10 mm).

## Print orientation (A1, PLA Silk+)
- Rails, arm_base, cam_mast: flat side down as installed, no supports (mast rev b has only ~160 mm² of short bridges).
- Cover: flat, no supports.
- Spine: standing on its long bottom edge; supports needed (~1200 mm² overhang).
- Carriage: bottom face down; supports needed (~550 mm²).
- Claw shells: split-plane rim down, tree supports inside the dome (~1700 mm²).

## Checks run on v14 rev b
- Every printed part against every other part, the reference hardware and all 409 chassis solids: no interference.
- Arm swept from pick (48.6°) through carry to stow (−90°), piston at 0 and 50 mm, claw open and closed: clear of everything. Tightest gaps: 0.8 mm to the deck front edge at the steepest pick pose, 1.8 mm to the floor at pick with 25 mm extension, 15.2 mm to the braced camera mast.
- Arm self-collision (all poses) clear; shoulder hub hole Ø16 verified open.
- All 29 deck bolts land on an open hole or slot.
- Thin-wall scan: no walls under 0.8 mm left on arm parts.

## Open items
- Power-rail shelves: the user's own modified version was not available; the v13 shelves overlap the rails by 0.6–0.9 cm³ and were left untouched.
- Pi 5 mount assumes a bare board, not the red case base.
- Relay height assumed 17.5 mm above its PCB; relay sits behind the display window of the control panel.
- 40 kg shoulder servo assumed to match the DS3235 footprint (ear holes 49.5 × 10 mm).
- Camera tilt still rides on the ES08MA micro servo's gear backlash; friction washer at the pivot recommended.

## Speaker placement study (2026-12-19, on the v14 assembly)
Method: whole assembly voxelised at 2 mm, plus keep-outs for things not in the model (Pi 5 ports/cooler/GPIO wires and cable room at both ends, Yahboom parts and wires, power-rail wiring), 2 mm clearance; boxes tested for a free sound path to the outside. Not in the model: battery, buck converters, wiring looms, display, LED strip, so every spot must be checked on the real robot.
- **A (recommended):** behind the middle deck's rear edge, under the upper deck's rear overhang, directly below the control panel, facing backwards. Free in the model: X −44..62, Y 121..138, Z 60..137 (≈106 × 17 × 77 mm), open below and behind. Hang it from the two existing Ø5.4 holes at (−25.1, 132.0) and (43.0, 132.0), 68 mm apart, which go through both the upper deck and panel_base (longer bolts shared with the panel). Fits the Adafruit enclosed speaker (70 × 30 × 17) or a Visaton BF 32 in a flat printed box (~80 wide × 17 deep × 45 tall).
- **B / D (backups):** over the left track in front of (B: X −90..−64, Y −124..−84) or behind (D: X −90..−64, Y 78..118) the left power-rail shelf, Z ≈ 102–138; track top at Z ≈ 94, so only ~8 mm clearance; need a bracket (outside the upper deck footprint).
- **C (blocked):** front-right over the track: camera servo and mast above it.
- Middle-tier centre and the upper deck have no room (Pi, Yahboom, pillars, arm, camera, STM32 plate, panel).
- IMU is an LSM6DSOX (no magnetometer), so the speaker magnet can sit anywhere.
