# Touch screen UI 2.0 (Dec 22, 2026)

Same style as the web page (see robot-page-game-ui.md). Mohamed uses the screen mostly to monitor and analyse, not to control: the Drive page (pad, max speed, piston) is gone.

- Always on top: battery, Pi CPU, STM32 temperature (tap = its chart), ARM, STOP.
- Robot: 3D turntable (48 pre-rendered views, drag to turn; stops while the robot moves), currents, Pi temperature and memory, module status, web address, RUN, last log line.
- Line: live floor map with the robot from above at the same scale (0.35 px/mm, grid 100 mm), RUN, state, counters of the run.
- Monitor: Power, Heat (last 2 min, 1 point/s; battery = lowest and current = highest value of that second, so short dips show), Motion (pitch/roll, yaw, track outputs, switches, button A, encoders), Log (last 24 events: arm, faults, I2C errors and repairs, battery low, run start/end with result, green, corner, lost, obstacle). The log is lost at power off.
- Rescue: camera, GET, ABORT; Arm tab: servo angles read only + 5 pose buttons.
- Arcade: Slot, Party, Jackpot settings, Music (since 2.4). Tools: Status, Lights, Screen (brightness, turn 180, calibrate).

Technical
- `ui.cpp` rewritten; generated files `ui_art.c/.h` (robot pictures, icons) and `ui_font_cp*.c` (Chakra Petch). `config.h`, `motors.cpp`, `ui_config.h` not changed. Touch calibration is kept (same EEPROM settings).
- New Pi -> STM32 lines: `PI <cpu> <temp x10> <mem MB> <total MB> <fan|-1> <5V low|-1>` every 1 s, `LN <on> <t x10> <mm> <tilt x10> <green> <corners> <turns> <gaps> <lost> <obstacles>` every 0.5 s. Sent only if telemetry has `"scr":2`, so older firmware is not disturbed. `EVT {"ui":"cam","on":1,"view":"line"|"balls"}` picks the picture; the Line page switches the line preview on by itself and off again.
- Build: RAM 74 %, flash 50 %. LVGL pool: at most 110 of 182 KB in the 32-bit simulator.
- Checked in the simulator only (12,000 random taps, no errors), not yet on the robot.
- Package: HTFMORT_screen.zip (contains the new web page too). Its `platformio.ini` and `src/comms.cpp` are too old, see below; the laptop has the right ones.

Upload fails with "Verify Failed" (fixed Dec 22, 2026)
- This firmware is the first one over 1 MB (1,058,416 bytes). The H753's 2 MB flash is two 1 MB banks, and PlatformIO's `nucleo_h753zi` board uses OpenOCD's single-bank target, so everything above 0x08100000 is not written and the check fails.
- Fix in `firmware/platformio.ini`, already on the laptop: `upload_flags =` with the two lines `-c` and `set DUAL_BANK 1`. Keep it in every future package. After the fix the new firmware ran on the robot.

STM32 temperature showed 4785 degC (Dec 22, 2026)
- ST's macro `__LL_ADC_CALC_VREFANALOG_VOLTAGE` compares a 12-bit reading with the 16-bit factory value on the H7: the supply comes out 16 times too big. Don't use it.
- Fix in `chipTemp10()` in `src/comms.cpp` (own maths with the factory values, readings outside -40..150 degC skipped). Compiled and copied to the laptop; the value on the robot was not confirmed yet when this was written.

Music tab in Arcade (screen 2.4, Dec 26, 2026)
- Fourth tab: title, time, bpm and a small equalizer (real bands), previous / play / next / stop, volume, "LEDs", the list (own songs first, then the tunes, 3 per page, up / down). It controls the speaker on the Pi, not the buzzer; the Party tab keeps the buzzer songs.
- Pi -> STM32: `MU S <0 stop|1 play|2 pause> <position s> <length s> <volume> <flags: 1 = LEDs, 2 = speaker found> <number | -1> <title>` every second and on a change. `MU E <revision> <count> <number> <1 own | 0 tune> <title>` = the list, only when telemetry `"mr"` is not the Pi's revision.
- STM32 -> Pi: `EVT {"ui":"mus","do":"play|next|prev|stop|vol|leds|song","v":..,"r":revision}`. A tap on an old list is refused.
- Without the Pi: "Waiting for the Raspberry Pi". With old Pi files: "Run update_pi.bat on the laptop". Without a sound card: "No speaker found".
- Letters the font doesn't have are sent without accent; long titles end with "...".
- LVGL memory with all pages built: 119 KB of 181 KB at most in 2700 random taps. Not on the real screen yet.
