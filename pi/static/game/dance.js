"use strict";
/* Music > Dance: the tracks and the arm move on the beat (dance.py on the Pi). The buttons never arm the robot, and the dance ends as soon as
   this page is gone: it calls twice a second while the dance that was started here goes on. */
(() => {
const NAMES = ["Gentle", "Easy", "Lively", "Wild", "Crazy"]; let D = null, mine = false, busy = false, t = 0;
const say = (s, e) => { $("#dnSay").textContent = s; $("#dnSay").classList.toggle("e", !!e); };
function draw() {
  if (!D) return; const on = D.tracks || D.arm; for (const [id, k] of [["#dnTracks", "tracks"], ["#dnArm", "arm"]]) { $(id).classList.toggle("on", D[k]); $(id).setAttribute("aria-pressed", D[k]); }
  $("#dnState").textContent = on ? "dancing" : "off"; if (document.activeElement !== $("#dnWild") || !busy) $("#dnWild").value = D.wild;
  $("#dnWildTxt").textContent = NAMES[$("#dnWild").value - 1]; $("#dnShift").textContent = (D.shift > 0 ? "+" : "") + D.shift + " ms";
  if (on) say(D.msg || (D.level < D.wild ? "Gentler than chosen: the battery is low or the servos draw a lot." : D.tracks && D.arm ? "The arm joins in now and then." : "Press the button again, or STOP, to end it."), !!D.msg);
  else say(D.msg ? "The dance ended: " + D.msg + "." : "Arm the robot, play a song, then press what should dance.");
}
window.onDance = m => { if (!m) return; const was = D && (D.tracks || D.arm); D = m; if (was && !(m.tracks || m.arm)) mine = false; draw(); };
async function press(k) {
  if (!D || busy) return; busy = true; const w = { tracks: D.tracks, arm: D.arm }; w[k] = !w[k]; const r = await op("dance", w, true); busy = false;
  if (r.ok) mine = w.tracks || w.arm; else { draw(); say(r.data[0].toUpperCase() + r.data.slice(1) + ".", true); }
}
$("#dnTracks").onclick = () => press("tracks"); $("#dnArm").onclick = () => press("arm");
$("#dnWild").oninput = () => { $("#dnWildTxt").textContent = NAMES[$("#dnWild").value - 1]; }; $("#dnWild").onchange = () => op("dance_set", { params: { wild: +$("#dnWild").value } }, true);
const shift = d => D && op("dance_set", { params: { shift: D.shift + d } }, true); $("#dnEarly").onclick = () => shift(-20); $("#dnLate").onclick = () => shift(20);
setInterval(() => { if (mine && D && (D.tracks || D.arm)) op("dance_alive", {}, true); }, 500);
if (typeof robotDance !== "undefined") window.onDance(robotDance);
})();
