# Bill of materials

## Electronics

| Part | Quantity | Kit or own | Job |
|---|---|---|---|
| STM32 Nucleo-H753ZI | 1 | bought board | Motors, servos, sensors, screen, lights |
| Shield board v1.0b | 1 | **own design** | Connects everything to the Nucleo, see [`hardware/pcb`](../hardware/pcb) |
| Raspberry Pi 5, 4 GB, with active cooler | 1 | bought board | Camera, line following, web page, sound |
| Luxonis OAK-D Lite, auto-focus version | 1 | bought camera | Colour and depth picture |
| Yahboom 4-channel motor driver (I2C) | 1 | bought board | Two tracks and the arm piston |
| PCA9685 16-channel servo board | 1 | bought board | Servo signals |
| 2-channel relay module, 5 V, 38 x 51 mm | 1 | bought board | Switches motor and servo power |
| 2.8" screen, ILI9341 with XPT2046 touch, SPI | 1 | bought module | Face and menu |
| MAX98357A I2S amplifier | 1 | bought board | Sound |
| Visaton BF 32 speaker | 1 | bought part | Sound |
| WS2812B COB LED strip, 160 LEDs/m, 5 V | 120 LEDs | bought part | Light on the floor and effects |

## Power

| Part | Quantity | Note |
|---|---|---|
| Zeee 3S LiPo, 11.1 V, 8000 mAh, T plug | 1 | Use a balance charger, never leave it alone while charging |
| Adjustable step-down converter, 5.2 V | 1 | Pi, shield and LED strip. The one on the robot is rated 200 W, 15 A |
| Adjustable step-down converter, 6 V | 1 | Only for the servos |
| Power rail with M4 screws, 112 mm | 1 | GND  distribution |
| Perfboard 20 x 80 mm with screw terminals | 1 | Distribution of the smaller voltages |
| Main switch, arm switch, 2 push buttons | 1 each | In the control panel |

## Mechanics

| Part | Quantity | Kit or own | Note |
|---|---|---|---|
| Hiwonder tracked metal chassis with two motors | 1 | bought chassis | |
| Upper and middle deck, brass standoffs | 1 set | bought with the chassis | |
| Linear actuator, 12 V, 50 mm stroke, 50 N, 15 mm/s | 1 | bought part | Extends the arm |
| Servo in DS32xx size, 180 degrees, with metal horn | 1 | bought part | Shoulder. The robot has a 20 kg one now, the 40 kg one before it burned |
| ES08MA II micro servo | 3 | bought part | Two claw halves, camera tilt |
| Printed parts | see [`hardware/cad`](../hardware/cad) | **own design** | PLA, printed on a Bambu Lab A1 |
| M2 screws with nuts, M3 screws with heat-set inserts, M4 screws with nuts | assorted | bought parts | |

Prices are missing here on purpose: they change with the shop and the day.
