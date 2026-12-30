# Software overview

## Who does what

| STM32 (`firmware/`) | Raspberry Pi (`pi/`) |
|---|---|
| Motors with soft start and a dead-man switch | Camera, floor map, line following |
| Servos with a speed limit | Finding and collecting balls |
| Turns closed by the gyro | Web page and settings |
| Battery, currents, temperature | Speaker, music, beat detection |
| Touch screen, face, LED strip, buzzer | What the face reacts to |

## Safety

- After switching on, both relays are off. Only ARM turns them on.
- No motor command for 0.4 s: the motors stop.
- The motor driver disappears from the bus while a motor is on: relay 1 goes off.
- STOP works on the web page (also space bar and Esc), on the touch screen and, during a run, with button A on the robot.
- The Pi repeats STOP every 50 ms until the STM32 confirms it.
- The LED strip never takes more than 2.5 A.
- More than the set current on the servo rail for about a second: all servos let go (a raised arm drops), three beeps, and the page says why. Tested in the simulator only.

## Firmware modules

| File | Job |
|---|---|
| `config.h` | Every pin, address, channel and limit |
| `main.cpp` | The loop, motor watchdog |
| `comms.cpp` | Commands and telemetry on both serial ports |
| `motors.cpp`, `turn.cpp` | Tracks and piston, turns with the gyro |
| `servos.cpp`, `power.cpp`, `imu.cpp`, `bus.cpp` | Servos, relays and measurements, gyro, I2C with repair of a stuck bus |
| `guard.cpp` | Lets the servos go or stops the motors when the current is too high, minimum and maximum of every servo |
| `servomap.cpp`, `poses.cpp` | Which servo is on which channel, the saved arm and camera positions (both in the EEPROM) |
| `leds.cpp`, `lights.cpp`, `strip.cpp` | LED effects, lights on the beat, sending colours by DMA |
| `display.cpp`, `ui.cpp` | Screen driver, menu pages (LVGL) |
| `face.cpp`, `beat.cpp`, `stage.cpp` | Face, dancing, song shows |

## Raspberry Pi modules

| File | Job |
|---|---|
| `server.py` | Web server, link to the STM32, settings, simulator (`--sim`) |
| `camera.py` | OAK-D Lite, or a virtual camera |
| `linevision.py`, `line.py` | Seeing the line, driving along it |
| `vision.py`, `collect.py` | Seeing balls (BallNet or the older way), picking them up |
| `see.py` | What the face notices |
| `audio.py`, `beats.py`, `dance.py`, `shows.py` | Sound, beat, dance moves, lyrics |
| `record.py` | Records every run |
| `simfield.py` | Virtual competition fields |

## Serial protocol

Plain text, one command per line, the same on both ports of the STM32. You can type commands in the serial monitor.

```
request   [@number ]COMMAND values[*checksum]
answer    OK[ @number][ data]     or     ERR[ @number] reason
pushed    TEL {json}   telemetry          EVT {json}   something happened
```

The checksum is the XOR of all characters before `*`, as two hexadecimal digits.

| Command | Meaning |
|---|---|
| `PING`, `INFO`, `STATUS`, `SCAN`, `HELP` | Link test, versions, one telemetry line, I2C scan, list of commands |
| `TELEM <ms>` | How often telemetry is sent, 0 = off |
| `ARM <0/1>`, `RELAY <1/2> <0/1>` | Power for motors and servos |
| `STOP`, `ESTOP` | Motors off, or motors and both relays off |
| `DRIVE <left> <right>` | Tracks, -100 to 100 %, repeat at least every 0.4 s |
| `TURN <degrees> [max] [min]` | Turn on the spot with the gyro, + = right |
| `PISTON <%>`, `MOTOR <1-4> <%>` | Piston, single motor channel |
| `SERVO <channel> <degrees>`, `RELAX <channel>` | Move or release a servo |
| `SVCH`, `SVLIM`, `POSES` | Channels of the servos, their minimum and maximum, saved positions |
| `GUARD LIMIT <mA>`, `GUARD MOTOR <mA>`, `GUARD RESET` | Current limits, let the servos move again |
| `LED <r> <g> <b>`, `LEDMODE <name>`, `LEDBRI <0-255>` | LED strip |
| `BEEP <Hz> <ms>`, `IMUZERO` | Buzzer, calibrate the gyro |

The lines for the face and the shows are described in the [notes](notes/screen-face.md) and at the top of `firmware/include/stage.h`.
