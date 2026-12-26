# Mort and Vita, the two small robots on the web page (Dec 23, 2026)

Pixel version of the robot (camera bar = face, touch screen = mouth, gripper = hand) that lives on the page. Mohamed chose Mort from five designs (Mort, Leftover, Victim No. 3, Lefty, Fumo). Rules he gave: vivid, sarcastic, never cringe, keeps asking for the slot machine, asks where he is after 2 minutes, does crazy things, on / off button, independent from the Effects button; gets angry when thrown; more frequent and more bizarre moves; a pink female partner with her own on / off button who does things together with him; a lot of disco; an aura battle where they spam 67 and break dance on each other; they dance whenever a song is on, not only at a jackpot; gym moves, above all the bench press (his own record: 120 kg for one rep).

- File: `pi/static/game/mort.js` (267,804 bytes; both characters: drawing, movement, lines, tricks, styles), loaded by one line in `index.html`. If it is missing or fails, the page works as before. No server or firmware change.
- Status: copied to the laptop on Dec 23 (gym version 22:55). It reaches the robot with `update_pi.bat` and a page reload.
- Mort = navy, "HTFMORT" on the chest, arrives from the right. Vita = pink, teal bow, eyelashes, "VITA" on the chest, arrives from the left, own lines. Name: Vita = life, the counterpart of Mort.
- Buttons "Mort" and "Vita" in the top bar, saved per device (`htf_mort`, `htf_vita`), both on by default, independent from each other and from Effects. On a phone they are only the two faces.

## Being thrown (same for both)
1. stamps and complains; 2. goes red, turns into the car and chases the mouse; 3. laser volleys at the mouse, the other one joins; 4. grows giant and stays angry until one click on him / her as an apology (or about 10 s). The count forgets a throw after 100 s. Held longer than 5 s, they free themselves. Put down gently: they thank you.

## Alone
- First sets: laser on the mouse, steals an icon, trampoline near the Arcade tab, crooked panel, joke names on titles, chases the mouse, leaves and comes back, donuts, climbs, sprays a tag, naps, four small copies, ceiling, eats a title, UFO, rocket tracks, fireworks, football, fishing, giant / tiny, slot machine on the screen, rain cloud, fake mouse pointers, holes, selfie, tug of war.
- Newer: melts, loses the head, periscope neck, lays an egg, zero gravity for the panels, balloon, tornado, snake.
- Pause between tricks 0.4 to 1.9 s. Busy about 65 to 95 % of the time.

## The gym (Dec 23)
- **Bench press** (`bench`, more often than any other trick): rack, 20 kg bar, one red 25 per side (70), two per side (120 KG), chalk, one hard rep, "PR!", flex with sunglasses. Three in ten fail: "Spotter?", tips the plates off, they roll away across the page.
- **Curls, squat (110), clean and press (100, drops it), push-ups (counts from 95), shaker** with a flex at the end. Two dance moves with dumbbells.
- **Together:** `gymBench`: one lifts, the other stands behind as spotter. If Mort lifts, Vita afterwards carries the same bar away with one hand; if Vita lifts, Mort "spots" with a coffee and looks at the Arcade tab. `gymPush`: Vita stands on Mort and counts his push-ups up to 67.
- Start it: keys 1, 2, 0 (keys 1 and 2 also change the tab, as before), or `Duo.do("gymBench")`, `Mort.do("bench")` (also `curls`, `squat`, `clean`, `pushups`, `shake`).
- Source: `gym.js` in the working copy of the character, drawing of bar, plates, rack and biceps in `body.js`.

## Together
discoDuo, battle (dance battle), talk (14 dialogues), tower, tennis, rope, tag, heist, repair, seesaw, duel, swapHeads, prank, rescue, race, nagDuo, highfive, build (a sign that says SPIN), aura, gymBench, gymPush. About every 6 to 17 s when both are on.

## Aura battle (`aura`, about 45 s)
Aura flames and an AURA counter for each. They charge up to 670, one after the other throws 6s and 7s with both hands (67 points per hit), then both at once until a big 67 explodes in the middle. Then each break dances on the other's head (head spin, windmill), and at the end both spin on the floor into each other. Result is always 67 to 67.
Start it: keys 6 then 7 (key 6 also opens the Arcade tab, as before), or tap one of them and right after the other (within 1.6 s), or `Duo.do("aura")`. It also comes by itself. With only one of them on: "You need two for that."

## Disco and music
- 17 dance moves (67 hands, head spin, dumbbell curls and presses are the newest), 8 light shows (ball, floor, dark, lasers, bars, sevens, fog, rings), panels move with the beat. If one starts alone, the other drops what it does and joins.
- **Songs:** they dance as long as music is on: "▶ here" (browser, up to 30 s), a party mood on the robot (until Stop or `PARTY OFF`), and the jackpot song. The beat comes from the notes of the song (`SONGS` in app.js: shortest note doubled until at least 330 ms). Every 16 beats something else: same steps, mirrored, one shows off while the other claps, change sides. They also dance on the other tabs, stop for a run, and go on afterwards.
- On the robot the start of the song is only known from the reply to the command, so the beat can be slightly off there, more after a few minutes. Mix and the Police siren have no known beat: 125 per minute.
- A party started from the touch screen is not seen by them (no such value in the telemetry). If a party is stopped on the robot, they notice it from the LED mode.
- With Sound off, "▶ here" plays nothing: one of them says so.

## Safety
They never press anything and never send a command. While a run is on, or the robot is driven, or the piston or ball collecting works, both drop everything, are silent and stand in the corner of the 3D view (or leave the page). They can't get as high as the bar with ARM and STOP. A control under them always gets the click and they turn see-through. The panel with RUN is never moved.

## Reactions
Tabs, sliders, same button many times, calibration, defaults, ARM, STOP, run results, low battery, Pi offline, LED modes, slot machine result, songs, poke, drag and throw, shaking the mouse, window size, 2 min / 3 min / 10 min without input. Some lines use real values.

## Slot machine reels (page bug, fixed Dec 23)
With Effects off (or animations off in Windows) the class `calm` cut every animation to 0.01 ms, the reels too: they jumped to the result while it still said "Spinning…". Now `.cab` and `.confetti` are left out of that rule in `game/game.css`.

## Try them in the browser console
`Mort.do("ufo")`, `Vita.do("egg")`, `Duo.do("discoDuo")`, list of the duets: `Duo.names`, current song and beat: `Duo.state`.

## Checked (simulator only, not on the real Pi)
All duets play to the end; long random sessions on computer and phone size without errors or leftovers, also with music changing all the time; STOP pressed during 33 acts, at 11 moments of the aura battle and 8 times while music was on always worked; nothing sent to the robot by them; runs started in the middle: both silent, everything put back. Reels: 128 different positions seen with Effects off (2 before the fix).
Gym: every exercise filmed on computer size, the bench press also on phone size and in the failed version; bench press interrupted by another tab, STOP, a throw, a song and switching one of them off: nothing left behind; almost five minutes alone without an error.
Bugs found and fixed on Dec 23: both froze after a slider was used (it kept the keyboard focus); a renamed title could stay reserved after an interruption; stuck at the edge of the page; an interrupted trick could do one more step.
