# HTFMORT hardware-test firmware + Pi panel (v0.3.2 + Pi panel 2026-12-15)

Package: `HTFMORT_hwtest` (firmware/ = PlatformIO, pi/ = web panel + camera). Builds clean on `platform = ststm32 @ 20.1.0` (STM32duino 3.x: the hardware serial class is `Uart`, not `HardwareSerial`). Laptop project: `<robot folder>` (folder renamed: °/parentheses in the path broke the linker map file). Pi: `~/htfmort/pi` on pi@<robot>, page on port 8080.

## Bring-up status (2026-12-13)
Everything works: Pi page, UART link, relays, servos, LEDs, tracks, piston.
- Yahboom bus: re-soldered I2C2 worked on 2026-12-13, but the laptop's `config.h` (2026-12-15) still has `YB_WIRE Wire` = I2C1 (J40 "I2C SPARE"), i.e. on the main bus with PCA9685, both INA226, IMU and EEPROM. Both buses on one Yahboom = conflict, so only one cable at a time. To move it: `#define YB_WIRE Wire2` + cable on J3.
- Yahboom I2C pull-ups go to 3.3 V on its own board (not 10 k to 5 V as assumed in the shield design). Shield v1.1: add 4.7 k pull-up footprints on SDA2/SCL2. Since 2026-12-15 the STM32's internal pull-ups (~40 k) are on for PF0/PF1 (set after every `Wire2.begin()`, also after a bus recovery): keeps the lines high when the Yahboom is unpowered; too weak alone for 100 kHz.
- Channel map verified with the raw sliders: M1 + = left track forward, M2 + = right track forward, piston on **M4**. No inverts. Re-checked 2026-12-14: pad right = turns right.
- Piston "not moving" (twice) was a loose wire.
- Servo channels: shoulder CH1 (CH0 until Dec 28, 2026; can be changed on the page, see the last section), camera tilt CH3, claw L CH7, claw R CH4. Poses saved on the Pi: shoulder pick 164° / carry 103°, claw L open 174° / closed 83°, claw R open 60° / closed 130°, camera tilt 35°.

## I2C crashes while turning (2026-12-14, full battery)
Symptom: manual spin turns → lag + every I2C device lost; once the robot kept spinning until DISARM, and after re-ARM only a full power cycle helped. Reading: motor current/noise (Yahboom on long J40 jumper wires, sharing I2C1 at 400 kHz) glitches the bus, a chip holds SDA low, every transaction times out (100 ms each → lag), and the Yahboom keeps its last PWM because the stop never arrives.
Firmware 0.3.2 (user: "now it works really good", 2026-12-15):
- `bus.cpp`: 3 errors in a row on a bus (≥ 300 ms apart) → `Bus::recover()`: `end()`, clock SCL up to 18× until SDA is released, STOP, `begin()` + clock again. Counters `fix1`/`fix2` in telemetry `err`.
- I2C1 runs at 100 kHz when `YB_WIRE` is `Wire` (400 kHz otherwise).
- `-DI2C_TIMEOUT_TICK=25` in platformio.ini (25 ms per failed transaction instead of 100 ms).
- `main.cpp` motor watchdog: Yahboom goes offline while a motor output ≠ 0 → stop, motor relay 1 OFF, beep, `EVT {"err":...}`; re-ARM to continue.
Hardware to check: thick common GND between the Yahboom power and the shield (motor current must not return through the I2C GND wire), short SDA/SCL twisted with GND and away from motor wires, back to I2C2 (J3, own bus) once its joint is good.

## Firmware modules (basis for the rescue-line code)
- `config.h` – every pin, address, channel map, servo calibration, limits. (The user edited config.h and motors.cpp on the laptop after 2026-12-13 18:26; later packages leave both files alone.)
- `bus` – I2C1 (Wire, PB9/PB8, 400 kHz or 100 kHz with the Yahboom on it) + I2C2 (`Wire2(PF0, PF1)` 100 kHz, internal pull-ups), error counters, stuck-bus recovery.
- `motors` – Yahboom 0x26: PWM reg 0x07 (4 × int16 big-endian, full scale `YB_PWM_MAX` 3600), encoder totals 0x20..0x27. On coming online it writes motor type `YB_MOTOR_TYPE` 1 (520 motor with encoder, since Dec 27, 2026; before that 4 = without encoder, so nothing ever counted; reg 0x01, 2 bytes), waits 100 ms, and then the dead zone `YB_DEADZONE` 0 (reg 0x02). Tracks get `TRACK_MIN_PCT` 40 output shaping (1 % asked → 40 % sent, 100 % → 100 %); piston is linear. Ramp 400 %/s, dead-man 400 ms. Only talks to the Yahboom when relay 1 is on and the INA U5 bus is > 6 V. Offline after 3 failed writes.
- `servos` – own PCA9685 driver (prescale 121 → 50 Hz, OE PE12), channels start full-off, per-channel `SERVO_CAL` (500–2500 µs default), 240 °/s speed limit.
- `leds` – 120 WS2812B on PE15, sent by `strip.cpp` (DMA; Adafruit NeoPixel only as a fallback). Modes off/solid/breathe/rainbow/chase/police/scanner + (UI 1.0) confetti/strobe/fire/ocean/heart/disco/sparkle, animation speed 0.2–4×. Current estimate mA = Σ(R+G+B after brightness)/255 × `LED_MA_PER_CHANNEL` 8.33; above `LED_CURRENT_LIMIT_MA` 2500 all LEDs are scaled down. Status LEDs active LOW, buzzer on PE10.
- `power` – relays PE8 (motors) / PE7 (servos) active LOW, INA226 0x41/0x44, battery PA3 ×127/27 (BAT LED at 11.1 V, blink + beep at 10.5 V), PSRC PG3.
- `imu` – LSM6DSOX 0x6A, 104 Hz, yaw integration (wraps ±180°).
- `comms` – text protocol on Pi UART (USART2 PD6 RX / PD5 TX, 921600) and ST-LINK USB (115200).
- `main.cpp`: `service()` = everything except drawing the screen (comms, motors + watchdog, IMU, servos, power, button, status LEDs, show, strip). `loop()` = `service()` + `Ui::loop()`; the touch calibration calls `service()` while it waits.

## Protocol
`[@seq ]CMD args[*CS]\n`, replies `OK[ @seq][ data]` / `ERR[ @seq] reason`, pushed `TEL {json}` and `EVT {json}`. Commands: PING INFO STATUS TELEM SCAN HELP ARM RELAY STOP ESTOP DRIVE PISTON MOTOR SERVO SERVOUS RELAX LED LEDMODE LEDBRI LEDN SLED BEEP IMUZERO YBTYPE YBDZ TRKMIN, plus (UI 1.0) `PARTY <mood|off>`, `JACKPOT [spins] [power%]`, (0.3.1) `TOUCHCAL`. Pi → STM32 lines without reply: `IMG <frame> <part> <parts> <bytes> <base64>` (camera preview, ≤900 raw bytes per part) and `VIS <balls> <state> <near_cm> <colour> <cam_fps> <msg>`. STM32 → Pi screen events: `EVT {"ui":"cam","on":1|0}` (keep-alive every 1 s), `{"ui":"collect"}`, `{"ui":"abort"}`, `{"estop":1,"from":"screen"}`; (0.3.2) `{"err":"motor driver lost while driving: ..."}`. Telemetry `err`: `i2c1`, `i2c2`, `fix1`, `fix2`, `crc`.

## Touch screen (UI 1.0.0, 2026-12-14)
- Hardware: 2.8" ILI9341 + XPT2046 on SPI1 (PA5/PB5/PA6), CS PA4, DC PD14, RST PD15, backlight PB4 (TIM3 PWM), T_CS PF3, T_IRQ PB15. Own driver (`display.cpp`, SPI write ~40 MHz, touch 2 MHz, MADCTL 0x28 / 0xE8 when turned 180°). 3-point affine touch calibration; settings struct in the 24LC256 at 0x7F00, magic "HTF1".
- Shield connector **J4** (JST-XH 14) is numbered opposite to the screen header: J4 pin 14 +5V → screen pin 1 VCC, J4 13 GND → 2 GND, 12 CS → 3, 11 RESET → 4, 10 DC → 5, 9 MOSI → 6 SDI, 8 SCK → 7, 7 LED-CONTROL (PB4) → 8 LED, 6 MISO → 9 SDO, 5 SCK → 10 T_CLK, 4 T_CS → 11, 3 MOSI → 12 T_DIN, 2 MISO → 13 T_DO, 1 T_IRQ → 14. A straight 1:1 cable leaves the screen unpowered.
- First flash (2026-12-14): screen completely dark (not even backlight); wiring not yet checked. Calibration gives up after 30 s without a tap (per point); retry from System > Calibrate touch or `TOUCHCAL`.
- LVGL 9.2.2 (RGB565, 192 KB pool, Montserrat 12/14/16/20/28/48, TJPGD on), partial buffers 2 × 320×40. Build: RAM 74 % (386 KB), flash 24 %.
- Pages: Dashboard, Drive (hold-drag pad: same mixing as the web page, `PAD_TURN_PCT` 70 in ui_config.h), Arm, Camera (192×144 JPEG preview ~4 fps), Party (9 moods), System; slot machine overlay with jackpot 360s.

## Pi panel
`pi/server.py` (aiohttp + pyserial from apt), websocket bridge, PING keep-alive, STOP when the last page closes, `--sim` (fake STM32 + simulated camera world), `--no-camera`, `--config`, `--fake-camera`. Run with `~/htf-venv/bin/python server.py` (venv made by `install_camera.sh`: depthai 3.13.0 + opencv-python-headless + numpy). Pi 5 on the GPIO 5 V buck: `usb_max_current_enable=1` in /boot/firmware/config.txt if the OAK drops out.
- Drive card (2026-12-15): "Max speed" = driving straight, new "Turn power" slider (default 70, config `drive.turn_pct`) = pure left/right; in between blend from Turn power to Max speed × turn_scale; pad dead zone 0.12; a track asked < 6 % stays still (else TRACK_MIN makes it jump to 40 % real). Reason: at Max speed 50 a full right drag sent only ±35 % (61 % real) and the tracks did not spin.
- Record button (camera card, 2026-12-15): 4 frames/s, max 60 s, to `pi/snapshots/rec_<time>/`: `NNNN_raw.jpg` (q92), `NNNN_depth.png` (16-bit mm), `frames.jsonl` (candidates with verdicts, tracks, floor, collect state, track outputs), `meta.json` (K, camera, detector params, pickup). Refuses with < 1 GB free. ~1–1.5 MB/s.
- Copy back to the laptop (PowerShell on the laptop, not in the SSH session): `scp -r pi@<robot>:~/htfmort/pi/snapshots pi@<robot>:~/htfmort/pi/logs <robot folder>\pi` (no trailing `\"`: bash and Windows both treat it as an escaped quote).

### Camera + sphere collect
- `camera.py`: OAK-D Lite, colour 640×480 @ 20 fps + stereo depth aligned to colour (v3: Camera nodes + StereoDepth `inputAlignTo` + Sync, extended disparity, LR check; v2 fallback).
- `vision.py`: shape (Hough ALT + colour-channel pass, radial-gradient outline check) + 3D (RANSAC floor plane, bumps 12–160 mm) merged; ball-on-floor checks; Ignore zones; tracker (smoothing 0.6, gate 0.8 r + 30 px, a lost track stays 2 frames, new tracks need `confirm` 3 frames); `render(..., size)` for the screen preview.
- `LockFollower` (2026-12-15): for the LOCKED track only (id from the panel's overlay info). Each real detection stores a BGR patch 2.4 r wide; a frame without a matching detection → `matchTemplate` (TM_CCOEFF_NORMED) around the predicted spot (reach `follow_px` 70 + 1.5 r), scales 0.9/1.0/1.12, half resolution when the patch ≥ 32 px; score ≥ `follow_min` 0.6 → sighting with src "follow" (miss 0, Z from depth if any); patch refreshed from matches ≥ 0.8 every ≥ 0.5 s. ~2–4 ms/frame on the Pi. Params `follow`, `follow_min`, `follow_px` in vision DEFAULTS.
- `collect.py`: aim / approach / collect by visual servoing to a taught pickup spot (Pi: u 0.699, v 0.6945, 227 mm, diam 54); turn/creep pulses that learn their length; grab sequence from `config.json`. Since 2026-12-14: start checks (telemetry, Yahboom, motor rail ≥ 9 V), pulse records (answers, output %, current) to explain "no turn/move"; `_look()` waits ≥ 3 new frames for a fresh sighting; ball gone after a turn → up to 5 turn-back steps; overshoot → −10 % power. 2026-12-15: far drive never below the creep power (no stall stop-and-go); far drive keeps going 0.35 s (`far_coast_s`) through drop-outs; per-run CSV trace in `pi/logs/collect_*.csv` (newest 30); `pulse_pct_min` 30 (server bumps a saved lower value to 30); a longest pulse moving < `weak_u` 0.03 → +10 % power.

### Findings from the 2026-12-15 recordings (red patterned carpet, dark blue 54 mm ball, evening light)
- The Pi's detector settings had been changed on the page: `min_r_px` 29 (balls beyond ~45 cm invisible), `confirm` 10, `alt_quality` 0.75, `grad_votes` 24, `min_cover_3d` 0.2, `max_cands` 20, `max_r_px` 120 — presumably to hide circles found in the carpet swirls. Told the user to press Defaults + Save.
- Depth has no data for close objects on the RIGHT side of the image: disparity is computed from the right mono camera, a close point near the right edge needs a match outside the left image (d ≈ 450·75/Z px: ~13 % of the width at 40 cm, ~26 % at 20 cm). The pickup spot (u 0.70) sits at its edge, so the last ~20 cm of every approach has no depth and the 3D detector goes blind there.
- Frames are very dark: ball pixels L ≈ 0–1 (LAB, 8 bit), carpet ≈ 55; the ball merges with its own shadow, so the circle finders rarely get a full outline near the claw.
- The robot's own dark dome + claw (top right) produce false circles → candidate for a fixed Ignore zone.
- Offline replay (real Detector + Tracker + LockFollower on the recorded frames): rec 18:09 frames 124–186 at 4 fps: locked ball kept in every frame (27 frames only by the follower), visually checked on the ball; rec 18:12 every 4th frame (1 fps): 22/25 frames tracked with defaults + follower, 0/25 with the Pi's settings (never confirmed). Server `--sim` end-to-end approach with the follower: done, no errors.
- Collect log 18:13: robot at 20–30 % turn power barely moved the ball (0.01–0.08 per 300 ms), false "left the view" (new track id + confirm 10) kept lowering power to 10 % → timeout. Fixed by the floor 30 % and the weak-pulse rule.

## Open items
- Real-robot check of the LockFollower + detector Defaults; then decide on an Ignore zone for the robot's dome/claw.
- Real victims: since Dec 29, 2026 a trained network looks for the balls (`ball-network.md`); the circles + 3D bumps described above are now the "Classic" choice. Recordings of silver + black balls on a white floor are still needed for the next training.
- Depth blind strip near the claw: options are distance from floor geometry (camera 190 mm high, 25° down) or a left-camera depth reference; not changed yet.
- I2C under motor load: check common GND / wiring; move the Yahboom back to I2C2 when possible.
- Screen: check J4 cable order, then calibration, orientation, touch accuracy, SPI speed, preview fps.
- A chip reset by a voltage dip (IMU, PCA9685) is not re-initialised after a bus recovery yet.
- Settle `TRACK_MIN_PCT` after driving tests. Set real LED count; calibrate `LED_MA_PER_CHANNEL`. Servo safe angle limits.

## Firmware of Dec 26, 2026 (screen 2.4)
- New: `beat.h` / `beat.cpp` (lines `FM` `FK` `FV`), Music tab (lines `MU`), LED layer in `leds.cpp`. Telemetry: `"scr":6`, `"mr"` (list of songs), `"dn"` (dance), `led.mus` (average colour while the strip follows a song). Details: `screen-face.md`, `touch-screen-ui-v2.md`, `music-speaker-war-tabs.md`.
- `config.h`, `motors.cpp`, `ui_config.h` and `platformio.ini` were not touched.

## Damaged serial lines: ERR UNKNOWN_OR_BAD_ARGS, ERR CRC (found and fixed 2026-12-26, simulated only, not on the robot yet)
- **Seen:** page log 17:07, about 3 per second, with some ERR CRC in between.
- **Cause (from the code, not measured on the wire):** `strip.show()` (Adafruit NeoPixel) switches all interrupts off while it sends the colours. 120 LEDs x 24 bits x 1.25 us = 3.6 ms, 30 times a second while an effect or the music lights run = about 11 % of the time. At 921600 baud up to ~330 bytes from the Pi are lost in one refresh. `Leds::update(allowShow)` only checks that nothing is waiting at that moment, so a line that is half received or starts during the refresh is still cut. A cut display line (FB, FG, VIS, LN, MU ...) has no beginning any more = UNKNOWN; a cut command fails its checksum = CRC.
- **In a line run it doesn't happen:** the strip is steady white then and isn't refreshed. 22 real run logs of Dec 26: 3643 control steps, 10 of them took 0.19-0.42 s (a lost DRIVE costs 0.2 s).
- **Where it matters:** moving lights or music on while something moves. DRIVE and STOP from the page are repeated or stopped by the 400 ms deadman. **ESTOP is sent once, without waiting for an answer (`fire`)**: with moving lights roughly 1 in 10 can get lost. A 360 or a TURN is not covered by the deadman. Button A on the robot works without the Pi.
- The same refresh also made the STM32 clock run up to 10 % slow (it borrows SysTick), so beats announced ahead came late.
- **Fix in the firmware (`strip.h` / `strip.cpp`):** the colours are sent by DMA. A table in D2 SRAM1 (0x30000000), 3 steps a bit at 2.4 MHz, TIM2 update request -> DMA1 stream 0 -> GPIOE BSRR. No interrupt is switched off any more. PE15 stays, no wire changes. TIM2, DMA1 stream 0 and that RAM belong to the strip now: don't use them for something else.
- **It checks itself:** at the start it measures its own signal on the pin (one almost dark LED). If the signal is wrong, or 3 pictures get lost later, the old Adafruit way takes over. `INFO` has `"strip":[dma 0|1, ns, ns, ns of a bit]`; the page shows it when the mouse is on the firmware version, and writes a red log line if the old way is used.
- UART receive by DMA was rejected: ST errata ES0392 (a DMA stream can lock up with a USART). The 16-byte FIFO of USART2 is on instead.
- **STOP:** the Pi repeats ESTOP every 50 ms until the STM32 says OK (`SerialLink.estop()`, up to 3 s), past the queue of commands. Without an answer the page says NO ANSWER. In the firmware every line that contains `ESTOP*` stops, even a damaged one.
- Telemetry `err.bad` counts unknown lines; "UART bad lines" on the page = `crc` + `bad`. INFO is asked again after every restart of the STM32.
- **Tested in simulation only:** 28 s of music at 921600 baud: about 1250 bytes and 45 lines lost before, 0 after. STOP with an STM32 that is deaf 11 / 30 / 60 % of the time: 60 of 60 arrive (before 59 / 41 / 23). The DMA part ran only on a small model of the chip, never on a real one.
- **To check on the robot:** log clean with music + LEDs on; strip shows the right colours without flicker; mouse on the firmware version says "sent by DMA".

## Firmware screen 2.5 (Dec 26, 2026, evening)
- New `stage.h` / `stage.cpp` (song show), hooks in `face.cpp`, `ui.cpp`, `comms.cpp`, `main.cpp`. Lines `FP` `FY` `FZ` `FI`, telemetry `"scr":7` and `"st":[scene, number]`. RAM 88.9 %, flash 55.1 %. Builds, only simulated. See `song-show.md`.

## Track encoders switched on (Dec 27, 2026, night)
- `config.h`: `YB_MOTOR_TYPE` 1 instead of 4, `YB_ENCODER_MS` 40 instead of 100. `motors.cpp`: the two tracks are read every time, M3 and M4 only every 10th time, so the loop has the same load; 100 ms instead of 20 ms after the type is written, because the board saves it first and a dead zone sent too soon could get lost.
- Tested on the robot on Dec 26 with `YBTYPE 1`: M1 counts, the piston on M4 still moves both ways, M2 stays at 0. Dec 27: the right motor reads 0 in the M1 socket too, so it is that motor or its cable. It stays like that. M1 counts down driving forward.
- Builds (RAM 89.4 %, flash 55.2 %). Not uploaded, Mohamed does that. To check: tracks as fast as before, piston both ways, M1 counts.

## Servo protection and shoulder limits (Dec 27, 2026, night, screen 2.8, only simulated)
- **Why:** the 40 kg shoulder servo burned because it kept pushing against the chassis while Mohamed tested the camera servo.
- **What it does (`guard.h` / `guard.cpp`):** reads the servo rail (INA226 0x44) 20 times a second. Above the limit for about 1.1 s (1 reading in 8 may dip): all servo signals off, 3 beeps, servo commands refused (`ERR RELAXED_BY_THE_PROTECTION`), the reason and the angles of that moment on the page and the screen. **A raised arm drops then.**
- **Second step, added by Claude, not asked for:** if more than 0.5 A still flows 1 s after relaxing, relay 2 cuts the servo power.
- **Moving again:** button "Servos may move again" (page or screen, `GUARD RESET`), or servo power off and on (ARM). Nothing moves by itself. The next command jumps there at once: hands away.
- **Sensor silent:** the servos are not relaxed, but page, screen and error LED say it is NOT protected. After a gap a whole second is needed again.
- **Limits of the idea:** it sees the whole rail, not which servo pushes. A servo that pushes with less than the limit is not noticed: that is what the shoulder min/max is for.
- **Commands:** `GUARD [LIMIT <500..10000 mA> | RESET | ZERO]`, `SHLIM [<min> <max> | CLEAR]`. Telemetry `"sg"` (state, blind, limit, highest 1 s, peak, shoulder limits, reason, every reading since the last telemetry in `ma`).
- **Where it is kept:** limit and shoulder min/max are in the STM32's EEPROM (0x7E00), not in config.json and not in config.h. They stay after a firmware upload.
- **Shoulder limits:** start at 0..180 = not measured. Every way to move the shoulder is clamped (page, screen, collecting, dance). Poses outside are listed on the page and have to be saved again.
- **Guesses, not measured:** limit 2.5 A, 0.5 A after relaxing, "limit about a third above the highest that lasted 1 s". Sellers give 3.1 A at 5 V and 3.9 A at 6.8 V as the stall current of a DS3240, nothing found for 6 V or for the ES08MA II.
- **Log of the current:** `pi/logs/servo_<date>.csv` from ARM to disarm: time, mA, highest 1 s, limit, angle of each servo, what the Pi was doing. `servo_runs.csv` = one line per file. On the page: Workshop, Servos, Current limit, "Current logs". The newest 40 files stay. Code: `ServoLog` in `record.py`.
- **Changed:** `servos`, `power`, `display`, `main`, `comms`, `ui` (firmware), `server.py`, `record.py`, `collect.py`, `dance.py`, page. `config.h`, `motors.cpp`, `ui_config.h`, `platformio.ini` not touched. RAM 89.6 %, flash 55.5 %.
- **Tested in simulation only:** `tests/servo-guard`: the real `guard.cpp`, `servos.cpp` and `power.cpp` on a made-up rail, the screen, the server, the page in phone and laptop size, and the dance tests again.
- **To do on the robot (Mohamed):** upload, `update_pi.bat`, ARM, drive every pose, read "Highest that lasted 1 s", set the limit, measure the shoulder min and max with the new servo. Then see it fire once: hold the arm, limit 0.5 A, close the claws on a ball and wait 2 s (if nothing happens, the claws pull less than 0.5 A).

## Channels of the servos can be changed on the page (Dec 29, 2026, only simulated)
- **Why:** the new shoulder servo is on CH1, not on CH0 any more. Mohamed wants to change every channel himself and press Save, without the code.
- **Where:** page, Workshop > Servos, "Channels". Four fields, "Save channels", "Undo".
- **Who keeps it:** the STM32, in its EEPROM at 0x7D00 (`servomap.h` / `servomap.cpp`), because the touch screen, its party dance and the shoulder limits need the channels without the Pi. `ui_config.h` only has the start values (1, 7, 4, 3) for an empty EEPROM. They stay after a firmware upload.
- **The Pi follows the STM32:** telemetry `"sc":[shoulder, claw L, claw R, camera, state]`, state 0 = the EEPROM can't be read, 1 = start values, 2 = saved. If `config.json` says something else, `server.py` changes only the `ch` numbers in it and writes that to the log. That is how the Pi gets from 0 to 1 by itself. Never edit `ch` in `config.json` by hand, the STM32 wins.
- **Safety:** saving is refused while the servos have power (ARM on), with two servos on one channel, and if the servo driver or the EEPROM doesn't answer. Saving switches every servo signal off, nothing moves at the next ARM. The shoulder limits go to the new channel, the old one is free. Poses are stored by servo name, so they go along. The last slider angle goes along too. State 0: the arm buttons and the party dance on the touch screen move nothing.
- **Command:** `SVCH [<shoulder> <claw L> <claw R> <camera>]`.
- **Found on the way:** the party on the touch screen (`show.cpp`) and the face (`face.cpp`) had fixed channels too. They use the map now.
- **Changed:** new `servomap`, `guard`, `comms`, `main`, `ui`, `show`, `face`, one line in `ui_config.h`, two comments in `config.h`, `server.py`, page, `classic.html`, `README.md`, the laptop's `pi/config.json` (shoulder 1; `update_pi` never sends that file). RAM 89.6 %, flash 55.6 %, builds. `show.wasm` was not rebuilt: the preview looks the same.
- **Tested in simulation only:** `tests/servo-channels` (real firmware files on simulated chips, touch screen, server, page in Chrome in phone and laptop size), servo-guard and dance tests again.
- **To do on the robot (Mohamed):** firmware upload and `update_pi.bat` (both, any order), look if Channels says CH1, 7, 4, 3, then move the shoulder a little with its slider, hand on STOP. The horn of the new servo may sit differently: check the taught poses and measure the shoulder limits before using Go, Collect or Dance.
- `update_pi.ps1` copies `collect.py` too since Dec 29 (before, the Pi kept an older one).

## Min and max for every servo, current limit for the motors (Dec 29, 2026, only simulated)
- **Why:** Mohamed wants min and max for every servo and a current limit for servos and motors.
- **What can be measured:** one INA226 per rail. 0x44 = all four servos together, 0x41 = both tracks and the piston together. A limit for one single servo or motor is not possible with this board.
- **Min and max:** `SVLIM <0-3> [<min> <max> | CLEAR]`, 0 shoulder, 1 claw L, 2 claw R, 3 camera; at least 5 degrees apart. Enforced in the STM32, so they count for the page, the touch screen, the dance and collecting. `SHLIM` still works for the shoulder. Saving moves nothing.
- **Motor limit:** `GUARD MOTOR <0 | 1000..15000>` (mA), 0 = off, **off as delivered**, so no run is disturbed before he has measured. Above it for about 1 s: tracks and piston stop, only relay 1 goes off, the servos keep their power (the arm doesn't drop), 3 beeps, event with `"mguard":1`, the Pi ends the run, collecting or dance. ARM switches the motors on again; nothing drives on by itself. `GUARD MZERO` = measure again.
- **Telemetry:** `"sl":[[min,max,set] x4]`, `"mg":{"st","bl","lim","held","top","pk","tr"}`.
- **EEPROM:** second record at 0x7C00 (claws, camera, motor limit). The old one at 0x7E00 (servo limit, shoulder) and the channels at 0x7D00 stay as they are.
- **Touch screen:** banner "MOTORS OFF" with the current, a red line in Monitor > Log; during a run the face says it.
- **Changed:** `guard`, `comms`, `main`, `ui`, `server.py`, `dance.py` and `collect.py` (only texts), `update_pi.ps1`, `README.md`, page. `config.h`, `motors.cpp`, `ui_config.h`, `platformio.ini` not touched. RAM 89.7 %, flash 55.7 %, builds.
- **Tested in simulation only:** `tests/workshop` (real firmware files on simulated chips, touch screen, a line run in the server's simulator, the page), servo-guard, servo-channels and the dance stop test again.
- **To do on the robot (Mohamed):** firmware upload and `update_pi.bat`; measure min and max with a hand on STOP; save the positions again; Measure again, a normal run with ramps, then the motor limit about a third above "Highest that lasted 1 s".
- **Open:** real motor currents on ramps and in turns are not known, so there is no suggested number.

## update_pi sends only changed files and tries again (Dec 29, 2026)
- **Why:** on Dec 29 at 02:26 the copy crawled (about 100 kB/s) and ended with "Connection reset". Cause: weak Wi-Fi at the robot (-81 dBm at the Pi, good is -65 or better), no restart, no low voltage. The script sent all 9 MB every time.
- **Now:** it compares the MD5 of the 41 files with the Pi, packs only the different ones into one file, the Pi checks that file and unpacks it when it is complete. A break can't leave a mix of old and new files any more. Every step is tried up to 4 times, a dead connection is noticed after about 15 s. It says when the Wi-Fi is weak. `config.json`, music and logs are not touched, files deleted on the laptop stay on the Pi (as before).
- It uses `%SystemRoot%\System32\tar.exe` on purpose: the `tar` of Git can't open `C:` paths.
- **Tested** against the real Pi over the weak Wi-Fi, in a test folder that is removed again: all files 5.8 MB in 29 s, nothing new 2 s, two changed files 3 s, copy or ssh breaking twice (goes on), copy always breaking (says so, the Pi keeps its old files). The breaks were made by a stand-in `scp` / `ssh`. Not run: the whole script with the restart of the server, Mohamed does that.

## Screen 2.9: positions in the STM32 too (Dec 30, 2026, only simulated)
- **New `poses.h` / `poses.cpp`:** arm up, arm down, claw L open / closed, claw R open / closed, camera on the line. EEPROM 0x7B00. `ui_config.h` only holds the start values now. Used by `ui.cpp`, `show.cpp` (claws and arm in the dance) and `face.cpp`.
- **Commands:** `POSES [<7 degrees, -1 = not saved>]` keeps or shows them, moves nothing. `SLOT <win %> <360s> <power %>`. `TOUCHMIN <100..2000>`.
- **Telemetry:** `"scr":9`, `"po"` = a number made of the positions (`poses_hash` in `server.py` counts it the same way; the Pi sends `POSES` only when it differs), `"sk"` = the slot values. With an older firmware the Pi sends none of the new lines.
- **Lines Pi -> screen:** `CL S <straight> <what is in view: black green red silver> <length of the line in mm or -1> <0 nothing measured | 1 up to a crossing | 2 to its end | 3 to the edge of the view>`, `CL K <0-4> <state> <undo> <when>`, `CL R <0-4> <kind> <text>` (sent twice, shown once), `MU V <list number> <count> <song * 2 + video> ...`, `MU J <0 = Tetris | number + 1> <title>`, `MU L` the same for the lose song (0 = funeral march). `MU X <win with video> <lose with video> <plays now: 1 win, 2 lose>` since `"scr":10`.
- **Events screen -> Pi:** `{"ui":"cam","view":"cal"}`, `{"ui":"cal","do"|"undo"|"bent"}`, `{"ui":"win"}` (jackpot, play the song), `{"ui":"mus","do":"win"}` (choose it); `"lose"` instead of `"win"` for the lose song. `"f":1` = with its video.
- `songs.h` (made by `tools/songs.py`): the jackpot tune is Tetris now, before Jingle Bells. The tunes of the party moods (web page) stay. `config.h`, `motors.cpp`, `platformio.ini` not touched, `ui_config.h` two comments.
- Calibrating or looking at the map from the screen is refused during a run, like on the web page. The loops for the screen sleep during runs and collecting.
