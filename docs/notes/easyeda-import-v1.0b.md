# EasyEDA Pro import — STM32 SHIELD BOARD v1.0b (2026-11-24)

Project in EasyEDA: "STM32 SHIELD BOARD v1.0b" (imported from "STM32 SHIELD BOARD v1.0b - EasyEDA Pro import.zip", PWR_FLAGs removed).
Import settings: Import Document, "Associate footprint automatically" OFF, 3D auto ON.

## Fixes made in EasyEDA
- Design rule viaSize was imported swapped (outer 0.3 / inner 0.5) -> set outer min 0.5 / default 0.6, drill min 0.3 / default 0.3.
- Track width max 2.54 -> 5 mm (3 mm SRV/MOT power tracks).
- Deleted 4 KiCad teardrops (J15 pin2, J19 pin2, J20 pin2, J30 pin1): EasyEDA imports the teardrop OUTLINE, not KiCad's clipped fill, leaving 0.02 mm to the neighbouring pad (short risk). Tracks still connect.
- Assigned 3D models via Tools > 3D Model Manager for all parts (LEDs in real colours; ICs/C5 rotated so pin 1 / polarity match; JST, KF128, KF301, USB-C, buzzer, DIP).
- Through-hole models seated on the board with Z offsets (EasyEDA puts the pin tips on the surface by default): JST XH -3.4 mm, KF128 2.54 -3.7, KF301 5.0 -3.5, buzzer -3.5, DIP switch -3.2, USB-C -1.05. SMD models need 0.

## Not assembled by JLC ("Add into BOM" = No) — solder by hand
- Nucleo headers CN7, CN8, CN9, CN10 (3D models scaled to ~0.05 % so they are invisible; EasyEDA has no "unbind 3D model").
- All 34 screw terminals: 32x KF128-2.54 (J1, J2, J9-J38 range) + J44, J45 (KF301-5.0).
- DIP switch SW1.
- Still assembled by JLC: all SMD parts, the 7 JST XH connectors, USB-C J39, buzzer BZ1.

## Final DRC: 5 items, all acceptable
- 1 Netlist "error": only net renames (+5V -> power_+5V etc.). Do NOT apply Import Changes.
- 4 pour-to-fine-pitch-pad gaps 0.117-0.142 mm (same as KiCad, within JLC 0.1 mm).

## DFM
Design > Check DFM only opens jlcdfm.com, which needs the Gerber zip uploaded (Export > PCB Fabrication File (Gerber)).

## BOM check
All assembled parts have LCSC codes; TPs/logos have none (not assembled). BOM "Value" column is garbled by EasyEDA; JLC uses Comment + LCSC Part, which are correct.

Old project "STM32 SHIELD BOARD v1.0" has a broken schematic (merged power nets) — delete it.
