# Song show (lyrics + WAV + video -> animation, lyrics and LEDs)

**State, Dec 26, 2026 evening: built and copied into the robot folder. Tested in simulation only, never on the real robot.** Mohamed has to do both: `update_pi.bat` and a firmware upload (screen 2.5, telemetry `"scr":7`). With the old firmware the page can make shows, but the robot only dances as before.

## What he asked for (Dec 26)
- A section where he puts in the lyrics, the WAV and the video of a song and gets a dedicated animation on the 2.8" screen: the face, or an entirely new one without the face, with the lyrics in time and the LEDs in sync. It puts itself on the Pi.
- Arabic lyrics too (also mixed with Latin words).
- He loves the face, Music tab, song list and lights: those stay as they are. Only his own songs and material.

## How he uses it (page, Music tab, "Song show", under "Your songs")
1. "Add a new song" (or pick one of his), type the lyrics or "Lyrics file", "Choose video" (optional), "Make the show".
2. Preview with sound, "Another mix", "Face and scenes / Only the face / Without the face", lyrics "Earlier / Later" (0.1 s), "Tap the lyrics", "Delete show".
3. From then on the show runs whenever the robot's speaker plays that song.

## Added later the same evening (only Pi files: `update_pi.bat` is enough)
He installed the first version and likes it. His wishes:
- **Save button.** Everything was already saved on the Pi, but nothing on the page said so, and "Another mix" replaced the old mix for good. Now: "Make the show" saves; mix, look, lyrics times and earlier / later are played at once and kept too, but count as "changed, not saved" until **Save**; "Back to the saved one" undoes them. In the .json: `saved` = {mix, look, offset, timing, lines, t}. "Saved shows" lists all shows (`GET /shows`), a `*` = changed since saved.
- **A video alone is enough:** "Start with a video" takes the sound out in the browser, that becomes the song, then the show is made at once. Tested in Chrome on the laptop: MP4 (H.264 + AAC), WebM, a .mov with H.264. HEVC (iPhone "High Efficiency"): Chrome says it can, not tried. No sound, unreadable picture or more than 600 MB: clear message, nothing is sent to the Pi. Safari / his phone: not tried.
- **"Only the video":** look `video`, all parts are the video, no words, LEDs change with the parts.

### Does the show disturb a run?
- Real robot: time between two steps of the line program in his logs of Dec 26: before the song show 50 ms in the middle, 99 of 100 under 104 ms (more than 4500 steps). The two runs after the update of 20:37 (20:38 and 20:39): 50 ms, worst 110 ms (779 steps). No sign of music playing at that moment is in the logs, so "music on, then RUN" is **not measured** on the robot.
- From the code: at the start of a run the song stops (switch "Music off during a run"), no show lines, LEDs go to the run light, the screen draws at most 0.7 ms at a time.
- Found and fixed: a show that was being made or loaded on the page kept the Pi busy after a run had started. Now all of it stops at the next small step (`Busy`), new requests and song uploads get "not during a run", and the page loads the show again by itself afterwards.
- Found and fixed: pictures of the words went into the same queue as the commands. A command or STOP could wait up to 68 ms (simulated with the real writer code). Now they go the slow way (`send_later`) and only while the port is nearly empty: at most 13 ms.

## First test on the robot, two mistakes found and fixed (Dec 26, 22:00; needs `update_pi.bat` and the firmware "screen 2.7")
- **Stripes over the sharp video.** The small 3D robot on the Robot page keeps turning under the face (`turnTimer`, every 0.13 s) and was drawn into the memory lent to the video: 172 pixels wide in a picture 192 wide = slanted dashes, the bottom 9 % clean. Now `drawRobot`, `drawMapRobot`, `showPage` and `turnTimer` leave `camBuf` alone while the face is on. **Rule: nothing may write to `camBuf`, `jpg` or `jwork` while `Face::on()`.**
- Why no test saw it: `core.cpp` has no pages, and the simulators draw a picture in no time. New `tests/show/ui`: the whole `ui.cpp` with the time the chip needs. Old program 17 broken pictures of 95 (only with the Robot page underneath), new one none with stripes on any tested page (Robot, Line, Rescue, Arcade).
- **No lyrics.** Not Arabic, not the video style: his lyrics have the times of the whole song (first line 0:56), the song file is a clip of 17 s, so every line came after the end. Now `place()` in `shows.py` moves such lyrics so that the first line comes at the start (0.3 s), the saved file keeps his times, and the page says it under Lyrics. It also says how many lines come after the end, and that "Only the video" hides the lyrics. Where the words really belong only he can say: "Tap the lyrics".
- "Tap the lyrics" could never finish when the song ended before the last line. Now the tapped lines are kept.
- The dark strip right of the picture is most likely the edge of the display module: the lit part has the full 4:3 shape. Not measured.
- Open: he has not seen the fixed version on the robot yet.

## Sharp video (Dec 26, late evening; needs the firmware with screen 2.6, `scr` 8)
- Second style next to the light dots, chosen per show (`style`: dots / sharp, saved with the show). A show made before has only the dots: choose its video once more.
- The browser makes a JPEG of 192 x 144 for each of the 10 pictures a second, about 4 KB (at most 5.2, else softer). They lie in the show's `.bin` behind the dots. Line `FJ`, 1080 bytes a part, sent 0.3 s ahead with low priority. Old firmware simply gets the dots.
- STM32: no new big buffer. The face borrows the camera page's picture, JPEG and work memory (`Stage::lend`) while it is on the screen; the page draws itself again afterwards. `Stage::unpack` works in small bites between two pictures; late pictures are dropped. RAM 89.4 %, flash 55.2 %.
- **Simulated:** with a busy test video 53 kB/s on average, busiest second 61 of 92 kB, a command waits at most 18 ms; 137 of 139 pictures shown, about 60 ms after their time; damaged lines do no harm; 2 flashes a second at most on the screen.
- **Only calculated:** the real chip should reach 8 to 10 pictures a second (about 40 ms to send a full picture to the screen, the rest unpacking and drawing). Not measured. If it stutters: smaller JPEGs or fewer pictures.

## How it works
- **Browser** (`static/game/show.js`): paints every word as a picture (Chakra Petch, Arabic `noto-sans-arabic.woff2`, OFL), so joined letters, right to left and mixed lines come out right and the STM32 needs no font. Reads the video as 64 x 48 dots, 4 bits, 10 a second. Finds the video's place in the song by its sound; without sound it starts at 0, a short video repeats.
- **Pi** (`shows.py`): `parse()` reads LRC, LRC with word times, SRT, VTT, plain text; `guess()` times plain text; `direct()` picks a scene every 4 bars (8 above 158 bpm); `calm()` limits the video's flashes; `Runner` sends the lines a little ahead of the song. Files: `music/shows/<song>.json` + `.bin` on the Pi. Deleting a song deletes its show.
- **STM32** (`stage.h`, `stage.cpp`): fixed show player with the scenes face, video, sunset, tunnel, city, stars. New songs need no new firmware. The preview is the same code as `static/game/show.wasm`: **after a change of face.cpp, stage.cpp, beat.cpp or lights.cpp run `tests/show/build.sh` and copy the new `show.wasm`**, or the preview shows the old look.
- During a run nothing of the show is sent (same condition as the dance) and the page refuses changes.

## Lines Pi -> STM32 (only when `"scr"` >= 7)
`FP` scene, `FY` card with words, `FZ` picture of the card, `FI` video dots (2 parts). Full description at the top of `stage.h`. Beat, colours and LEDs keep using `FM` `FK` `FV`. `FZ` and `FI` go with low priority (`send_later`), so commands and STOP go first. Telemetry `"st":[scene, number]`.

## Checked (all simulated, with a 49 s song, lyrics and a video made by ourselves)
- Page from upload to show, phone and laptop size: no failures, no console errors. A video whose sound starts 5 s into the song was placed at 5.0 s.
- During a (faked) run: 0 show lines in 2 s; afterwards it goes on.
- Serial line: 11 to 14 kB/s on average, busiest second 46 of 92 kB, longest line 1211 characters.
- Whole show through the firmware code: 31 pictures a second on the PC, no words missing, LEDs 0.9 A at most.
- Face without a show: 2000 pictures, pixel for pixel as before.
- 4 x 1738 lines, about 3 in 4 damaged: no crash with array checks on, a good show works afterwards.
- Flashes: screen at most 3 a second in any quarter. LEDs at most 3 a second against full brightness. Counted against the song's own brightest moment single seconds reach 4, with the show and also without it (average 1.8): that is the light show of Dec 26, `lights.cpp` was not changed.
- Work per picture on a PC against the dancing face: tunnel 1.2 x, all other scenes less. Not measured on the chip.
- Firmware builds in the robot folder: RAM 88.9 % (was 80 %), flash 55.1 %. About 58 kB RAM left for heap and stack: look at this before adding anything big.

## Good to know
- Plain lyrics without times are only a guess: median 2 s off, up to 6 s in the test. Tap along once, or use a .lrc file.
- Only WAV songs, as in the Music tab.
- The small face on the page's 3D robot still shows the dancing face while the real screen shows a scene.
- Touching the screen, STOP or a reaction brings the face back for a moment, by design.

## Open
- First test on the robot: do words, beat and speaker fit together (else Earlier / Later), is the picture smooth, LED current, STOP during a show, log clean.
- Mohamed checks that the Arabic lines read correctly.
- His first song, lyrics and video.

Tests: `tests/show` in the pack (`README.md` there). Preview: `video/song-show-preview.gif`.
