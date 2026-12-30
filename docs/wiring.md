# Wiring and pinout

Pin tables in this file were read from the KiCad board file of the shield v1.0b.

## Power

```mermaid
flowchart LR
  BAT["Battery 3S<br/>11.1 V"] --> SW["Main switch"] --> RAIL["12 V rail"]
  RAIL --> B1["Converter 1<br/>5.2 V"]
  RAIL --> R1["Relay 1"] --> J44["Shield J44<br/>current sensor"] --> YB["Motor driver"]
  RAIL --> R2["Relay 2"] --> B2["Converter 2<br/>6 V"] --> J45["Shield J45<br/>current sensor"] --> PCA["PCA9685 V+"]
  RAIL --> J9["Shield J9<br/>battery voltage"]
  B1 --> PI["Raspberry Pi 5"]
  B1 --> J2["Shield J2"]
  USB["USB-C J39<br/>for the bench"] --> MUX["Power switch U4"]
  J2 --> MUX --> S5["5 V on the shield"] --> NUC["Nucleo E5V"]
  J2 --> LED["LED strip J5"]
```

- The converter comes first. If it drops below about 4.7 V, the shield switches to USB-C by itself.
- The Pi gets its 5 V straight from the converter, not through the shield.
- **Nucleo:** a wire goes from J22 pin 5 of the shield to CN11 pin 6 (E5V) of the Nucleo, and jumper JP2 is on EXT.
- Motor current must not flow back through a thin signal ground. Give the motor driver its own thick ground wire.

<img src="../media/images/board_power_inputs.jpg" alt="The two 5 V inputs of the shield" width="100%">

## Connectors of the shield

| Connector | Goes to | Pins |
|---|---|---|
| J2, screw terminal | Converter 1 | 1: +5.2 V, 2: GND |
| J9, screw terminal | Battery, only to measure it | 1: battery +, 2: GND |
| J44, screw terminal | Motor current | 1: in, 2: out |
| J45, screw terminal | Servo current | 1: in, 2: out |
| J22, screw terminal | Spare supply | 1 to 3: Nucleo pins, 4: 3.3 V, 5: 5 V, to Nucleo E5V |
| J39, USB-C | Bench supply | power only, no data |
| J3, JST XH 4 | Motor driver | 1: not connected, 2: SCL2, 3: SDA2, 4: GND |
| J4, JST XH 14 | Screen | see below |
| J5, JST XH 3 | LED strip | 1: +5 V, 2: data, 3: GND |
| J6, JST XH 4 | Relay module | 1: GND, 2: IN1, 3: IN2, 4: +5 V |
| J7, JST XH 5 | PCA9685 | 1: GND, 2: OE, 3: SCL, 4: SDA, 5: 3.3 V |
| J8, JST XH 3 | Raspberry Pi | 1: GND, 2: from the Pi (TX, pin 8), 3: to the Pi (RX, pin 10) |
| J40, JST XH 4 | Spare I2C | 1: GND, 2: 3.3 V, 3: SDA, 4: SCL |

The other screw terminals bring out free pins of the Nucleo. They are only soldered when needed.

**Check the direction of J2 and J9 before you solder.** In the board file they are placed the wrong way round. The wire openings must face the edge of the board.

### Screen cable (J4)

The numbers run the other way on the screen, so a straight cable leaves it dark.

| J4 | Signal | Screen pin |
|---|---|---|
| 14 | +5 V | 1 VCC |
| 13 | GND | 2 GND |
| 12 | CS | 3 CS |
| 11 | RESET | 4 RESET |
| 10 | DC | 5 DC |
| 9 | MOSI | 6 SDI |
| 8 | SCK | 7 SCK |
| 7 | Backlight | 8 LED |
| 6 | MISO | 9 SDO |
| 5 | SCK | 10 T_CLK |
| 4 | T_CS | 11 T_CS |
| 3 | MOSI | 12 T_DIN |
| 2 | MISO | 13 T_DO |
| 1 | T_IRQ | 14 T_IRQ |

## STM32 pins

| Function | Pin | Note |
|---|---|---|
| I2C 1, SCL / SDA | PB8 / PB9 | 400 kHz, 2.2 k pull-ups: PCA9685 0x40, INA226 motors 0x41, INA226 servos 0x44, EEPROM 0x50, gyro LSM6DSOX 0x6A |
| I2C 2, SCL / SDA | PF1 / PF0 | 100 kHz, motor driver 0x26 |
| Raspberry Pi, TX / RX | PD5 / PD6 | USART2, 921600 baud |
| Screen SPI, SCK / MOSI / MISO | PA5 / PB5 / PA6 | SPI1, shared with the touch chip |
| Screen CS, DC, RESET, backlight | PA4, PD14, PD15, PB4 | |
| Touch CS, IRQ | PF3, PB15 | |
| LED strip data | PE15 | through the 74AHCT125 to 5 V |
| Relay 1 motors, relay 2 servos | PE8, PE7 | LOW = on, through the 74AHCT125 |
| Servo enable (OE) | PE12 | LOW = on |
| Buzzer | PE10 | through Q1 |
| Battery voltage | PA3 | 100 k / 27 k |
| Power source | PG3 | HIGH = converter, LOW = USB-C |
| Gyro interrupt, current alert | PC7, PD11 | |
| Button A, start / stop | PC8 | LOW = pressed |
| Status LEDs run, Pi, line, victim, error, battery | PC9, PC10, PC11, PC12, PD2, PG2 | LOW = on |
| Mode switches 1 to 4 | PA15, PB12, PB13, PC6 | LOW = on, internal pull-up |

## Motor and servo channels

| Channel | Moves |
|---|---|
| Motor M1 / M2 | left / right track |
| Motor M4 | arm piston |
| Servo 1 | shoulder (channel 0 before the servo was replaced) |
| Servo 3 | camera tilt |
| Servo 4 / 7 | right / left claw |

The servo channels can be changed on the page under **Workshop > Servos > Channels**, the STM32 remembers them.

## Speaker (on the Raspberry Pi)

| MAX98357A | Raspberry Pi pin |
|---|---|
| VIN | 2 (5 V) |
| GND | 6 |
| BCLK | 12 (GPIO18) |
| LRC | 35 (GPIO19) |
| DIN | 40 (GPIO21) |

The speaker goes only between the + and - outputs of the amplifier, never to ground. Solder the wires to the amplifier: loose plugs cost us an evening of silence.
