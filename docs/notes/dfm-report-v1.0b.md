# JLCDFM report: STM32 SHIELD BOARD v1.0b

**Date:** 24 Nov 2026
**Files checked:** `Gerber_STM32_SHIELD_BOARD_2026-11-24.zip` (before) and `Gerber_STM32_SHIELD_BOARD_v2_DFMfix.zip` (after). Both are in Downloads.
**Verdict:** ready to order. Part 2 (at the end) adds v3, a cleaned-up copy of the Gerbers. Every red "danger" item still left is either a known JLCDFM false positive or comes from the USB-C connector's own footprint. None of them is a manufacturing defect.

---

## How I analysed it

1. **JLC's own tool.** I uploaded the Gerbers to jlcdfm.com and opened the *Details* list of every red item. Each item shows its location, the two objects involved and the measured value.
2. **An independent check on the Gerber files.** I parsed the exported Gerber and drill files in Python (gerbonara + shapely) and measured, from the real copper:
   - every copper-to-copper gap
   - every annular ring
   - every via-to-pad distance
   - every soldermask dam
   - silkscreen over pads and holes

   For each gap, it checked whether the two pieces of copper are electrically connected (same net) or not. This is how I separated **real problems** from **false alarms**.
3. **Cross-check with the KiCad source.** I looked up the flagged coordinates in the KiCad `.kicad_pcb` to see which component and net each one is.

JLC's limits used (from the [JLCPCB capabilities page](https://jlcpcb.com/capabilities/pcb-capabilities), 1–2 layer, 1 oz):

| Limit | Value |
|---|---|
| Trace width / spacing | 0.10 mm |
| Via (hole / diameter) | 0.15 / 0.25 mm minimum |
| PTH annular ring | 0.18 mm minimum, 0.25 mm recommended |
| SMD pad-to-pad | 0.15 mm |
| Soldermask dam | 0.10 mm (green) |
| Silkscreen to pad | 0.15 mm |

**The most important result:** the smallest gap between copper on **different nets** is **0.117 mm**, at U5. That is above JLC's 0.10 mm. Nothing on the board can short.

---

## Results: before vs after

| JLCDFM check | Before (danger, warning, OK) | After | What it was | Action |
|---|---|---|---|---|
| **Via to pad** | **4**, 0, 0 | **0**, 0, 0 | A GND via overlapping J7 pin 1 (real) | **Fixed** |
| Via placed within a pad | 0, 4, 0 | 0, 0, 0 | Same via | **Fixed** |
| **Soldermask bridge** | **39**, 0, 0 | **0**, 26, 13 | Mask dams of only 0.05 mm between fine-pitch pins (real) | **Fixed** |
| **Solder mask opening exposing trace** | **1**, 99, 0 | **0**, 100, 0 | Mask openings 0.05 mm too large | **Fixed** |
| **Silkscreen to pad** | **22**, 28, 0 | **2**, 20, 28 | Silk lines touching enlarged mask openings | **Mostly fixed** |
| Annular ring | 100, 0, 0 | 100, 0, 0 | False positive (NPTH holes) | No change needed |
| Pad to copper fill ("17, 83, 0" row) | 17, 83, 0 | 17, 83, 0 | Same-net slits | No change needed |
| tht to smd | 10, 17, 31 | 10, 17, 31 | USB-C footprint by design | No change needed |
| Slot width check | 4, 0, 0 | 4, 0, 0 | USB-C shell slots by design | No change needed |
| Silkscreen to hole | 50, 0, 0 | 50, 0, 0 | Silk over tented vias; JLC clips it | No change needed |

(JLCDFM caps most lists at 50 or 100 entries, so "100" means "100 or more".)

---

## The problems I fixed

### 1. Via overlapping J7 pin 1 (Via to pad: 4 → 0)

- **What JLC showed:** a 0.6 mm via at 0 mm distance from a THT pad, reported on both copper layers.
- **What it was:** a GND via at (111.32, −174.80) mm overlapping the top edge of **J7 pin 1** (the JST B5B PCA9685 connector, GND pin).
  - The via's hole reached into the pad's solder-mask opening.
  - When JLC solders J7, solder would be sucked down the via hole ("solder wicking"). That can leave a weak or starved joint on pin 1.
- **Why deleting it is safe:**
  - The track from J7 pin 1 continues on the top layer to a second GND via 1 mm above.
  - J7 pin 1 is itself a through-hole pin connecting both layers.
  - No connection is lost. I confirmed this in the KiCad source: both track segments meet on F.Cu at that point.
- **Fix:** EasyEDA → selected the via (checked in Properties: Center Y −6881.8 mil, GND) → Delete.

### 2. Soldermask bridges on the fine-pitch chips (39 → 0)

- **What JLC showed:** mask dams of 0.05 mm and 0.075 mm, below JLC's 0.10 mm minimum.
- **Where:**
  - IMU **U3** (LSM6DSOX, LGA-14, 0.5 mm pitch)
  - Current sensors **U5, U6** (INA226, MSOP-10, 0.5 mm pitch)
  - Plus a few on U4 (TPS2116) and USB-C J39 that were exactly at 0.10 mm
- **Cause:** every pad had a **0.05 mm solder-mask expansion**. That value came from the KiCad setting `pad_to_mask_clearance 0.05`, which EasyEDA imported.
  - These pins have only 0.15 mm of bare board between them.
  - 0.15 − 2 × 0.05 leaves a 0.05 mm strip of mask, which JLC cannot print.
  - JLC would simply delete the mask between those pins. Solder could then bridge neighbouring pins of the IMU or the INA226 more easily.
- **Fix:** Design → Design Rule → *Solder Mask Expansion* → **Pad, top and bottom: 0.05 → 0 mm**.
  - Vias stay tented at −25.4.
  - The mask dams between those pins are now **0.15 mm** (JLC needs 0.10).
  - An expansion of 0 is KiCad's default, and JLC handles it without issues.
  - I verified the new Gerbers: dams under 0.1 mm went from **42 → 4**. The 4 left are USB-C pins A1/B12 and A4/B9, where the footprint deliberately stacks two same-net pads on top of each other.
- **Side effects:**
  - The same change cleared the "mask exposing trace" danger, where a trace sat 0.01 mm from an oversized opening.
  - It also cleared 20 of the 22 silkscreen-to-pad dangers.

### 3. Gerber export blocked by DRC (fixed earlier)

- EasyEDA's default rule wanted 0.15 mm between copper fills and pads. In 4 spots (around U3 and U5) the board has 0.117–0.142 mm.
- I lowered *safeClearance → Fill Region ↔ SMD/TH pad* to **0.10 mm** (JLC's real limit). Nothing on the board was moved.

---

## The flags that are NOT problems (no change needed)

### Annular ring: 100 danger (false positive)
- Every item shows **0 mm** ring on **r43.31 mil (1.1 mm)** and **r25.59 mil (0.65 mm)** holes.
- These are the **non-plated** holes:
  - 74 × 1.1 mm on the KF128 terminal-block footprints
  - 2 × 0.65 mm USB-C alignment pegs
- EasyEDA exports a copper disc exactly the size of the hole on NPTH holes. The drill removes it completely.
- JLCDFM itself warns: *"The software may misidentify…"*.
- **Real annular rings:**

  | Holes | Ring | JLC requirement |
  |---|---|---|
  | Vias (0.6/0.3) | 0.15 mm | Via minimum 0.15/0.25 |
  | THT pads | 0.198–0.65 mm | PTH ring ≥ 0.18 mm |

### "17, 83, 0" row: pad to copper fill 0.09 mm
- These are slits between a pad and a copper fill **of the same net**. I verified that every gap under 0.1 mm is between connected copper.
- If a slit doesn't fully etch, the pad simply joins its own net's fill. That's electrically harmless.

### tht to smd: 10 danger (USB-C)
- All 10 are the **USB-C J39's own 0.65 mm plastic-peg holes**, 0.61–1.79 mm from the USB-C's own SMD pins.
- JLC's 2 mm alert value is a wave-soldering guideline. This is the manufacturer's footprint for HRO TYPE-C-31-M-12 (C165948), which JLC assembles all the time.

### Slot width: 4 danger (USB-C)
- The 4 plated slots are the USB-C metal shell slots, **0.6 mm wide**, as the HRO datasheet specifies.
- JLCDFM's alert value is 0.61 mm, 0.01 mm above that.

### Silkscreen to hole: 50 / silkscreen to pad: 2 / silkscreen line width: 50 warnings
- Silkscreen crossing tented via holes or pad edges is **automatically clipped by JLC**. The worst case is a tiny bit missing from a letter.
- The line-width warnings are KiCad's standard 0.12 mm footprint outlines. They print fine; 0.15 mm is only JLC's recommended value.

---

## Everything changed in EasyEDA today (project "STM32 SHIELD BOARD v1.0b")

1. Deleted the GND via on J7 pin 1.
2. Solder mask expansion for pads: 0.05 → 0 mm.
3. Fill-region-to-pad clearance rule: 0.15 → 0.10 mm. This is a rule change only; the copper fills were **not** rebuilt.
4. Earlier today:
   - **Not assembled by JLC** (BOM = No, you solder them): all 34 screw terminals, the DIP switch SW1 and the Nucleo headers CN7–CN10.
   - **3D:** all models are seated on the board and the header models are hidden.

> Don't press *Shift+B* (rebuild copper) in EasyEDA before ordering. The current fills are correct; rebuilding would refill them using the relaxed 0.10 mm rule. Also, never apply "Import Changes".

## Before you pay
- Order from EasyEDA (*PCB/SMT One-Click Order*), or upload `Gerber_STM32_SHIELD_BOARD_v2_DFMfix.zip` together with the BOM and pick-and-place files exported from EasyEDA.
- In JLC's **SMT placement preview**, check the pin-1 / polarity rotation of:
  - U1–U6
  - the LEDs
  - D1–D3
  - C5
- Check stock for LSM6DSOXTR (C481766), TPS2116 (C3235557) and INA226 (C49851).

---

# Part 2: v3 "clean" Gerbers (edited copy)

**File:** `Gerber_STM32_SHIELD_BOARD_v3_DFMclean.zip` in Downloads.
**Backup:** `Gerber_STM32_SHIELD_BOARD_v2_DFMfix.zip` is untouched and still valid.

v3 is a copy of the v2 Gerbers, edited directly with a script. The EasyEDA project and all footprints are unchanged, and no pad, track, via or hole moved.

## JLCDFM danger counts

| Check | v2 | v3 |
|---|---|---|
| Annular ring | **100** | **0** |
| tht to smd | **10** | **0** |
| Silkscreen to pad | **2** | **0** |
| Silkscreen to hole | **50** | **0** |
| Pad to copper fill ("17, 83, 0" row) | 17 | 17 (false positive, see below) |
| Slot width | 4 | 4 (USB-C datasheet, see below) |
| Via to pad / Soldermask bridge / Mask exposing trace | 0 | 0 |

## What I changed

### 1. Removed the copper discs on the non-plated holes (Annular ring 100 → 0, THT to SMD 10 → 0)
- EasyEDA puts a copper flash exactly the size of the hole on each NPTH. That's 76 of them: the terminal-block alignment holes and the USB-C pegs.
- I deleted those 76 flashes from the top and bottom copper layers.
- The holes themselves are unchanged in the drill file. The terminal-block footprint is unchanged, as you asked.
- The drill would have removed this copper anyway, so the physical board is identical.

### 2. Bridged 28 tiny same-net slits
- These were gaps under 0.1 mm between a pad and copper of the same net.
- I added small copper fills that close each gap.
- I checked every fill against the KiCad netlist: each one touches only one net (GND, +3.3V, /SDA and so on).
- I skipped one spot because a different net was only 0.117 mm away.

### 3. Clipped silkscreen away from pads and holes (Silk to pad 2 → 0, Silk to hole 50 → 0)
- I added clear areas to the silkscreen layer: 0.14 mm around every pad opening and 0.15 mm around every hole.
- This removes 3.4 mm² out of 717 mm² of silkscreen ink: small bits where text or outlines crossed a via or pad edge.
- JLC does the same clipping automatically at the factory.

## Checks I ran on v3
- **Copper areas:** 280 → 204 on top and 348 → 272 on bottom. The difference is exactly the 76 NPTH discs per layer.
- **Nets:** no two different nets got connected.
- **Spacing:** the smallest gap between different nets is unchanged (0.117 mm top, 0.143 mm bottom).
- **JLC's DFM:** I re-ran JLCDFM on the final file to get the counts above.

## Why the last two red rows stay
- **"17, 83, 0", pad to copper fill 0.09 mm.**
  - JLCDFM treats rounded-rectangle SMD pads (U1, U2, USB-C, U4) as if they had sharp corners, then measures from the corner tip.
  - The real copper clearance at those pads is **0.148 mm** (JLC's minimum is 0.10).
  - I tried pulling the copper fill back from 134 pad corners. That only got the row from 17 to 12, because the rest sit next to tracks, and I didn't want to cut tracks to satisfy a measuring shortcut. I reverted that attempt.
- **Slot width 4.** These are the USB-C shell slots, 0.6 mm wide as the HRO TYPE-C-31-M-12 datasheet specifies; JLCDFM's alert starts at 0.61 mm. Widening them would mean changing the USB-C footprint.

## How to order with v3
1. On jlcpcb.com, start a new order with **Add Gerber file** and upload `Gerber_STM32_SHIELD_BOARD_v3_DFMclean.zip`. Don't use EasyEDA's One-Click Order, because that would regenerate the v2-style files.
2. Turn on **PCB Assembly** and upload the **BOM** and **Pick & Place (CPL)** exported from EasyEDA:
   - Export → Bill of Materials
   - Export → Pick and Place File
   Positions and parts are identical, because v3 didn't move anything.
3. In the placement preview, check pin 1 and polarity on U1–U6, the LEDs, D1–D3 and C5.

If anything about v3 makes you uneasy, order with v2 instead. It's equally manufacturable; it just shows more false-positive reds in JLCDFM.

---

# Part 3: why the remaining rows are orange, and v4

**New file:** `Gerber_STM32_SHIELD_BOARD_v4_silkfix.zip` in Downloads. This is v3 plus silkscreen fixes; the copper is identical to v3.

I re-checked v4 with my connectivity checker: all 118 nets are connected and there are no shorts.

## Why so much is orange: the 0.15 mm boundary

JLCDFM uses these thresholds for most spacing checks:

| Colour | Spacing |
|---|---|
| Red | under 0.10 mm |
| Orange | 0.10 up to and including 0.15 mm |
| Green | over 0.15 mm |

Your board was designed with **0.15 mm** clearances (the KiCad / JLC default), 0.6/0.3 mm vias (0.15 mm annular ring) and 0.5 mm-pitch chips (0.15 mm gaps between pins). So most measurements land exactly on 0.15 mm, and JLCDFM counts that as orange. Orange means "OK but not generous"; it isn't an error. JLC's real manufacturing limit is 0.10 mm.

## Every orange row: cause and what would make it green

| Row (v4 counts: danger, warning, OK) | Measured | Cause | What would make it green | Done / advice |
|---|---|---|---|---|
| Silkscreen to pad | 0,0,50 | | | **Done in v4.** Silkscreen clipped 0.19 mm around pads. |
| Silkscreen to hole | 0,0,50 | | | **Done in v4.** Clipped 0.19 mm around holes. |
| Silkscreen line width | 0,0,50 | | | **Done in v4.** Lines 0.12 and 0.15 → 0.16 mm. |
| Unnamed row "0,100,0" | trace/pad ↔ copper fill 0.15 mm | Copper fill clearance is 0.15 mm | Fill clearance 0.20 mm, then re-pour | **Needs EasyEDA** (see below) |
| "17,83,0" pad ↔ copper fill | 0.09 (red, measurement shortcut) / 0.10–0.15 | Same as above | Same: fill clearance 0.20 mm | **Needs EasyEDA** |
| Solder mask opening exposing trace | 0.12–0.15 mm | Copper fill or tracks within 0.15 mm of a pad's mask opening | The fill part goes away with 0.20 mm fill clearance. The rest is how tracks leave the fine-pitch chips. | Partly fixable in EasyEDA; the rest needs rerouting |
| Annular ring | 0.15 mm (vias 0.6/0.3) | Exactly on the boundary | Vias 0.65/0.3 or 0.6/0.25 | **Not recommended.** At 0.65 mm, about 70 vias per side would end up only 0.125 mm from other copper, so the spacing rows go orange instead. 0.25 mm via holes cost extra at JLC. |
| Pad spacing (22) | 0.15 mm | Pins of the 0.5 mm-pitch chips: IMU, INA226, TPS2116, USB-C | Not possible; the chip's pin pitch sets it | Leave |
| Soldermask bridge (26) | 0.15 mm | Mask strip between those same fine-pitch pins | Not possible without negative mask expansion, which JLCDFM also flags | Leave |
| "0,3,60" pad ↔ line | 3 × 0.10–0.15 mm | Tracks leaving fine-pitch chips | Reroute those 3 tracks | Leave (minor) |
| tht to smd (5) | 2–3 mm | Through-hole pins near SMD parts | Move parts apart (a wave-soldering guideline) | Leave; JLC hand-solders the through-hole parts |
| Soldermask opening with multiple segments (4) | — | USB-C stacked pins A1/B12, A4/B9 | Not possible; that's the footprint design | Leave |
| PTH without pad (50) | — | The non-plated holes now have no copper disc, and JLCDFM lists them under plated holes | Putting the disc back turns Annular ring red again | Leave (harmless) |
| Slot width (4, red) | 0.6 mm | USB-C shell slots per the HRO datasheet | Footprint change | Leave |

## Why the fill clearance has to be changed in EasyEDA, not in the Gerbers

- I tried pulling the copper fill back to 0.20 mm directly in the Gerber files.
- My connectivity check showed it **split 28 nets**: parts of the fill carry real connections through narrow necks.
- I discarded that attempt. A proper re-pour (in EasyEDA or KiCad) rebuilds the necks and thermal spokes correctly, and DRC flags anything that becomes unconnected.

**Steps in EasyEDA (on a project copy):**
1. Design → Design Rule → Copper Zone (copper0/copper1): clearance **0.20 mm**.
2. Set safeClearance "Fill Region / Teardrop" back to 0.15 mm or more.
3. Press **Shift+B** to rebuild all copper.
4. Run DRC and check there are no "unconnected" errors.
5. Export new Gerbers, then re-apply the v4 steps: remove the NPTH discs, bridge the same-net gaps, widen and clip the silkscreen.

I couldn't do this yet: Chrome was maximized over EasyEDA, and I only have view access to Chrome.

---

# Part 4: changes applied in the EasyEDA project, and final Gerbers (v6)

**Backup of the project before these edits:** `BACKUP_STM32 SHIELD BOARD v1.0b_before_DFM_edits.epro2` in Downloads. To restore it, use File → Open Project in EasyEDA.

## Changes now saved in the EasyEDA project "STM32 SHIELD BOARD v1.0b"
1. **Copper pour clearance raised:**
   - Pour to SMD pad and pour to TH pad: **0.25 mm**
   - Pour to track, via, fill/teardrop, other pours and holes: **0.20 mm**
   - Set in Design Rule → safeClearance → "Copper/Plane Zone" row.
2. **All 10 copper pours rebuilt** with Shift+B.
   - EasyEDA DRC: clean (only the harmless net-name item).
   - My own netlist check on the exported Gerbers: all 118 nets connected, no shorts.
3. **Still in place from earlier:**
   - J7 via removed
   - Pad solder mask expansion at 0
   - Screw terminals, DIP switch and Nucleo headers excluded from the BOM
   - 3D models set up

## What EasyEDA can't hold, so it's applied only in the Gerbers
`Gerber_STM32_SHIELD_BOARD_v6_FINAL.zip` = EasyEDA export `..._v6_easyeda_raw.zip` + these script steps:

| Step | Why it isn't in the EasyEDA file |
|---|---|
| Remove the copper disc on the 76 non-plated holes | It would need editing the terminal-block and USB-C footprints, which you asked me not to touch |
| 27 same-net gap bridges | They come from how pads join the pours; each one checked against the KiCad netlist (single net) |
| Silkscreen lines 0.12/0.15 → 0.16 mm | The lines live inside the footprints |
| Silkscreen clipped 0.19 mm around pads and holes | EasyEDA has no automatic silkscreen clipping |

## JLCDFM results, v2 → v6

| Check | v2 | v6 |
|---|---|---|
| Trace/pad ↔ copper fill (unnamed row) | 0,100,0 | **0,0,100 all green** |
| Pad ↔ copper fill row | **17**,83,0 | 0,15,85 |
| Solder mask opening exposing trace | **1**,99,0 | 0,29,21 |
| Pad spacing | 0,24,38 | 0,22,78 |
| Annular ring | **100**,0,0 | 0,100,0 |
| tht to smd | **10**,17,31 | 0,5,47 |
| Via to pad | **4**,0,0 | 0,0,0 |
| Soldermask bridge | **39**,0,0 | 0,26,13 |
| Silkscreen to pad / to hole / line width | **22** / **50** / 0,50 | **all green** |
| Slot width | 4 | 4 (USB-C datasheet, unchanged) |

The orange that's left is set by the parts themselves (0.5 mm-pitch pins, USB-C), by the 0.6/0.3 vias, or by tracks near fine-pitch pads. None of it can be cleared without changing footprints or moving tracks.

## How to order with v6
1. On jlcpcb.com, start an order and upload `Gerber_STM32_SHIELD_BOARD_v6_FINAL.zip`.
2. Turn on PCB Assembly and upload the BOM and Pick & Place files exported from the EasyEDA project. The parts haven't moved, so they match.
3. Check pin 1 and polarity in the placement preview.

Or, for simplicity, order with EasyEDA's One-Click Order. You'd then get the EasyEDA-only version, which looks like `v6_easyeda_raw` in the DFM tool: equally manufacturable, with a few extra false-positive marks (annular ring, silkscreen).
