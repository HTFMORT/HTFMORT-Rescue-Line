# STM32 shield board v1.0b

<img src="../../media/images/board_assembled.jpg" alt="The assembled shield board" width="100%">

A shield for the STM32 Nucleo-H753ZI (Nucleo-144, connectors CN7 to CN10) that carries everything a rescue robot needs.

- 87.6 x 151 mm, two copper layers, 118 nets
- Two 5 V inputs, converter and USB-C, with automatic change-over (TPS2116), fuses and surge protection
- Two current and voltage sensors (INA226 with 5 milliohm shunts), one for the motors and one for the servos
- Gyro and accelerometer (LSM6DSOX), 32 KB memory (24LC256)
- Level shifter to 5 V for the LED strip and the relays (74AHCT125)
- Locking JST XH plugs for screen, servo board, motor driver, relays, LED strip and Raspberry Pi
- Buzzer, nine status LEDs, four mode switches
- Free Nucleo pins on screw terminals

## Files

| File | What it is |
|---|---|
| [`STM32_SHIELD_v1.0b_schematic.pdf`](STM32_SHIELD_v1.0b_schematic.pdf) | Schematic |
| [`kicad/`](kicad) | KiCad 10 project, matches the final board |
| [`gerber/`](gerber) | Gerber and drill files. **Order with these**, not with files plotted from KiCad |
| [`bom/bom_assembled_by_jlcpcb.csv`](bom/bom_assembled_by_jlcpcb.csv) | 72 parts placed by the factory, with LCSC numbers |
| [`bom/bom_soldered_by_hand.csv`](bom/bom_soldered_by_hand.csv) | Headers, buzzer and screw terminals |

The board was designed in KiCad and finished in EasyEDA Pro. The Gerbers come from the EasyEDA project.

Pinout and connectors: [`docs/wiring.md`](../../docs/wiring.md). What was checked before ordering: [manufacturing report](../../docs/notes/dfm-report-v1.0b.md).

## Before you order or solder

- **J2 and J9 point the wrong way in the board file.** Solder them with the wire openings to the edge of the board, like J22.
- On the robot only J2, J9, J22, J44 and J45 are fitted. The other screw terminals bring out spare pins.
- The converter voltage must stay below 5.3 V.

## Ideas for the next version

- Turn J2 and J9 in the board file.
- 4.7 k pull-up resistors on the second I2C bus (SCL2, SDA2).

| | |
|---|---|
| <img src="../../media/images/board_current_sensing.jpg" alt="Current sensing"> | <img src="../../media/images/board_status_leds.jpg" alt="Status lights and mode switches"> |
| <img src="../../media/images/board_pi_link.jpg" alt="Raspberry Pi connector"> | <img src="../../media/images/board_motor_driver_link.jpg" alt="Motor driver connector"> |

Licence: [CERN-OHL-P 2.0](../../licenses/CERN-OHL-P-2.0.txt)
