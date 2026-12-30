# Places for a magnet sensor and a floor sensor (study, Dec 27, 2026)

Asked by Mohamed because the encoder of the right motor (M2) gives 0. **Only a study in the 3D model: nothing bought, printed, moved or tried on the robot.** Backup idea, the octagon test with M1 + gyro comes first. Pictures: `cad/sensor-places/`.

Checked with `Chassis Model Drawing.step` (with the two open side plates Body411 / Body412), whole robot v17 and the printed face. Chassis coordinates: front = -Y, right track = **-X** (his photo of the M2 plug matches the model from behind). The lowest point of the tracks is z 5.84.

## 1. Magnet sensor AS5600: inner end of the right motor's output shaft
- The output shaft (6 mm) goes through the gearbox. In the model its inner end is open: axis y -89.95, z 64.65, end at x -25.5, 0.4 mm inside the bronze bushing. It turns 1:1 with the drive sprocket.
- Magnet 6 x 2.5 mm, magnetised across the diameter, on a non-magnetic spacer 0.8 mm thick (it must not rub on the bushing), 1.5 mm of air, chip facing the gearbox. Datasheet: air 0.5 to 3 mm depending on the magnet, centre within 0.25 mm.
- Module he can get: Hailege AS5600, 2 pieces with magnet. The listing shows no size. Assumed: the usual 23 x 23 mm board, 4 holes about 16 mm apart. **Measure it before the holder is made.**
- Holder on the bottom plate, holes 4.3 mm at (-15, -102.4), (-7, -94.8), (-7, -80.8). In the model nothing touches, 2.8 mm to the motor. It needs slotted holes to centre the sensor.
- Way in: the opening between the front lips, 27 mm high. The printed face covers most of it and has to come off.
- Not chosen: outside on the sprocket screw (needs a long arm around the track, gets hit). Rear wheel: its axle doesn't turn, so an AS5600 doesn't work there. Only small magnets on the wheel plus Hall switches would, with little room (track teeth down to radius 13.6 mm).

### Wiring of the magnet sensor
- **First choice: OUT pin (analog) to PC0.** PC0 = Nucleo A1 = shield **J35 pin 2 (middle)**, not used in `config.h` or the firmware. Three wires: VCC to J22 pin 4 (+3.3 V), GND, OUT. The DIR pin goes to GND on the module. By default OUT gives the angle as 0 to 3.3 V without any setup (PWM would first need I2C).
- J35 is an empty footprint, so a terminal or wire has to be soldered. J22 is already soldered.
- Why not I2C1 / J40: the gyro, PCA9685 and both INA226 share it, and it crashed on Dec 14 with long J40 wires near the motors. A broken analog wire can't stop that bus. Address 0x36 would be free, and I2C1 is pulled up to 3.3 V.
- Other choice without soldering and firmware: I2C of the Raspberry Pi (pins 3 and 5, the programs don't use them). Shortest cable.
- Cable length, estimated: J35 about 20 to 30 cm, J40 about 25 to 35 cm, Pi about 12 to 22 cm (square route through the deck opening, plus a little slack). The direction of the shield on the robot is not in the notes, so J35 and J40 are ranges.
- With OUT on PC0 the STM32 could fill in the M2 count itself. Not written.

## 2. Floor sensor PAA5100JE: under the bottom plate, right of the middle
- Centre (-20, -13.4), on the existing 3.2 mm holes (-27.5, -13.4) and (-12.5, -13.4). Cable through the rectangular opening at (-14.5, -46).
- Heights over the floor in the model: plate 31.8, lens 23.8, lowest edge of the frame 21.8 mm. Datasheet: 15 to 35 mm, tested at 25 mm, viewing angle 42 degrees.
- Calculated with a stiff robot, centre of mass guessed: 25 degree ramp 23.7 to 35.5 mm, 10 mm bump up to 36.1 mm, 3 mm debris 27 mm. So it's out of range for a moment at the foot of a ramp and on a bump (1 to 3 % of the positions). The frame always kept more than 21 mm of room. The rules (2026 draft) allow bumps up to 10 mm, debris 3 mm, steps 3 mm, ramps 25 degrees.
- LED strip 2 runs along the middle under the plate (from the notes), about 12 mm beside the frame. The frame is also a shade, but whether the LED light disturbs the sensor is not known.
- Lens faces down between the tracks: dust and dirt, clean it before runs.
- Wiring: SPI, 3.3 V. The Raspberry Pi's SPI0 isn't used by the programs. SPI1 of the shield belongs to the touch screen.
- Pimoroni's drawing with the screw holes could not be opened (shop blocked it): size 24 x 24.5 x 5 mm from the shops.
- SparkFun OTOS (10 to 27 mm) would have to hang about 7 mm lower: lens 17, frame 15 mm over the floor, up to 29.5 mm at ramps and bumps. Worse fit.

## 3. Can a track motor come out?
- **Yes in the model, but only as a big job.** Straight inwards is not possible: the shaft sticks 15.6 mm through the side plate and there are only 3.3 mm to the other motor.
- Way out: undo the 4 upper and 4 lower screws of the right side plate (y -100, -43.8, 43.5, 91.8 at x -33.8). Then the side with track, suspension and motor moves outwards as one piece, no collision in the model. The upper screws are under the Pi and the motor driver, so the upper deck has to come off too.
- Then the sprocket (centre screw) and 4 M3 motor screws. The suspension plate covers the upper rear one.
- Motor: JGB3865-520R45-12, 12 V, 1:45, 6 mm D shaft.

## Not in the model, to check on the robot
- Wires. His photo of Dec 27, 15:38, shows thick red / black wires in front of the motors and yellow wires near the right gearbox: exactly around place 1. LED strip 1 also bends around the motors at the front.
- Is the inner shaft end really open? Photo through the front opening.
- Real height of the bottom plate over the floor, robot complete with battery (model 32 mm, the springs give way).
- Is the space under the plate free at place 2?
