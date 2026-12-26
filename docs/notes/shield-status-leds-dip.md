# STM32 Shield – status LEDs + mode DIP switch (direct GPIO, order version v1.2)

The 6 status LEDs and the 4-way DIP switch connect straight to STM32 pins. There is no I/O expander. Every screw terminal is still fitted, but the 10 terminal pins listed below are dedicated: never wire anything else to them.

## Pin map
| Signal | STM32 pin | Header pin | Shared terminal | Part |
|---|---|---|---|---|
| LED_RUN (green, 1 k) | PC9 | CN8.4 | J10.4 | D6 |
| LED_PI (blue, 100 Ω) | PC10 | CN8.6 | J10.3 | D7 |
| LED_LINE (yellow, 1 k) | PC11 | CN8.8 | J10.2 | D8 |
| LED_VICTIM (white, 100 Ω) | PC12 | CN8.10 | J10.1 | D9 |
| LED_ERR (red, 1 k) | PD2 | CN8.12 | J24.3 | D10 |
| LED_BAT (red, 1 k) | PG2 | CN8.14 | J24.2 | D11 |
| SW_1 | PA15 | CN7.9 | J37.5 | SW1-1 |
| SW_2 | PB12 | CN7.7 | J37.4 | SW1-2 |
| SW_3 | PB13 | CN7.5 | J37.3 | SW1-3 |
| SW_4 | PC6 | CN7.1 | J37.1 | SW1-4 |

- LEDs: set the pin HIGH, then `pinMode(pin, OUTPUT)`. LOW turns an LED on (active LOW). Never use a pull-up on an LED pin.
- Switches: use `pinMode(pin, INPUT_PULLUP)`. ON reads LOW.
- PB13 is Ethernet TXD1 on the Nucleo-144. It's fine as a switch input while Ethernet isn't used. PA15 is JTDI, which is fine with SWD debugging.

## Assembly (JLC Economic)
- Marked do-not-populate / left out of the position file (hand-soldered or kept off the assembly list): J3, J4, J5, J6, J7, J8, J40 (JST), SW1 (DIP), U3 + C8 + C9 (LGA IMU). Also BZ1, the screw terminals and the CN headers, as before.

## Pre-order fixes done (2026-11-19)
- The 4 LED-strip vias on single-layer corners (they caused via-dangling warnings) were replaced by 3 vias at the actual top/bottom layer change, with a 1.5 mm top-layer overlap at (100.6, 53.8–57.1).
- All silkscreen text strokes are now at least 0.15 mm. The D11 reference is hidden, and the "MODE" label moved off the QR logo.
- Added "SHIELD v1.2 2026-11" and "JLCJLCJLCJLC" (order-number spot, choose "specify location" at JLC) near (110, 124–128).
- Added 13 extra GND stitching vias.
- Stale zone fills were stripped: press B (refill) before DRC and before plotting Gerbers.
- Known leftover warnings: the J39 USB-C outline extends past the board edge (intentional overhang, so exclude those in DRC).
