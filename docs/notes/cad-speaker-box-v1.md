# Speaker + amplifier box v1 (Dec 23, 2026)

Closed box under the screen for the **Visaton BF 32** and the **MAX98357A** amplifier (2-pack). Placement "A" of the study in `cad-v14-printed-parts.md`. Delivered as `HTFMORT_speaker_v1.zip` (Fusion script, STEP in chassis coordinates, ready 3MF, README, assembly picture), `HTFMORT_speaker_v1_print.3mf`, and `HTFMORT_robot_v16_full_assembly_step.zip` (= v14 robot + arm v15 + this box).

**Status Dec 24, 00:00:** printed in white and assembled by Mohamed, amplifier wired, nut bar lies in its place on the panel base. Hanging it was not possible with his screwdriver, see "Mounting tool".

## Parts
- `speaker_box`: X −44..62, Y 122..144, Z 84..130 (pads up to the deck at 138.2). Closed chamber about 42 cm³ behind the speaker, separate amplifier bay on the +X side (left, seen from behind). Prints with the front wall on the bed, no supports.
- `speaker_cover`: 3 mm, Y 144..147, V grille (48 % open), speaker screwed to it from outside. Prints with the outer face on the bed.
- `nut_bar`: 64 × 12.6 × 4.8 mm, two M3 inserts. Goes through the long deck slot (5.38 mm wide, X −25..43, Y 132) on its edge from below and lies flat on panel_base, so the screen housing stays closed. Its middle leaves the slot free for cables.
- `amp_washer` × 2 (+1 spare): the board holes look about 3 mm wide, M2 heads need a washer.

## Fasteners
8 M3 inserts (6 box, 2 nut bar), 6 × M3x8 cover, 2 × M3x16 hanging at X −16.5 and 34.5 (from below, through two channels on the side of the plugs), 4 × M2x8 + nuts speaker, 2 × M2x8 + nuts amplifier.

## Mounting tool (Dec 24)
- The two channels are 7.4 mm wide, the screw heads sit 46 mm above the bottom of the box. Mistake in v1: only a long thin key fits. Mohamed has a bit screwdriver, about 12 mm wide, with 4 mm bits, and uses a T10 bit for his M3 screws.
- Solution without changing the box: `HTFMORT_T10_key.3mf`, a printed key (rod 6 mm octagon, 40 mm long, 23 mm wings) with a 4 mm hexagon socket 15.5 mm deep for his own T10 bit. Two versions in the file: 1 dot = tight (4.10 mm), 2 dots = looser (4.28 mm). Prints flat, no supports. Picture: `HTFMORT_T10_key.png`.
- Checked in the model: turns freely in both channels, wings 4.6 mm below the box, nothing of the chassis within their 12 mm turning radius. Not tried on the real robot yet.
- Without printing: an L-shaped T10 key (or 2.5 mm hexagon, depending on the screw) with a long side of at least 52 mm.
- For a future v2: channels wide enough for a normal screwdriver, or screws from the back.

## Amplifier mounting
Board against the front wall, screw terminal down, 7 pins soldered on the BACK, sticking out of a window towards the Pi (Dupont plugs from outside). Slots accept 11 to 15 mm hole spacing. Speaker wires pass a 3.6 × 5 mm hole between chamber and bay (seal with hot glue). Zip tie slots in the bay.

## Checked in the model
No collision with the v14 robot; 9.6 mm around the plugs; the bar can be turned flat under the screen; channels free for a key; meshes closed; Fusion script tested with the stand-in (also with 22 changed parameters), not in Fusion itself.

## To check on the real robot
- Loose cables hanging under the deck edge near the slot must go to the middle (free gap 8 mm high, about 37 mm wide between the pads). On the photo of Dec 23 the thick red wires hang where the pads go.
- Speaker and amplifier sizes come from the drawings / listing pictures, not from measured parts.
