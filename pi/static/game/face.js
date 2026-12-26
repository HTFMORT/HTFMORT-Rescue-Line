/* =====================================================================
   The robot's face on the page. Same shapes, colours and springs as the
   face on the touch screen (firmware/src/face.cpp). It is fed by the robot:
   telemetry "fc" = [on, look, pupil x, pupil y, mouth, sunglasses, colour]
   "dn" = it dances to a song: [dance, beat x 1000, beats a minute, energy, seed]
   and "gy" = the gym: [0] or [barbell 1 | dumbbells 2 | arms 3 | push-ups 4,
   numbers], and "face" messages from see.py (what it sees, what it says).
   window.RobotFace: feed(tel), info(msg), said(text), draw(ctx, w, h, ms)
   ===================================================================== */
(() => {
"use strict";
const $ = s => document.querySelector(s);
const clamp = (v, a, b) => v < a ? a : v > b ? b : v, lerp = (a, b, t) => a + (b - a) * t;
/* width, height, lid, slope, lower lid, bulge, pupil | brow: height, slope, there | mouth: half width, curve, open, teeth, tongue, clenched | shape */
const LOOKS = {
  calm: [74, 86, .05, 0, 0, 0, 1, 0, 0, 0, 24, 8, 0, 0, 0, 0, "box"], happy: [78, 84, 0, 0, .14, .16, 1.08, -4, -.08, 0, 38, 20, 7, .5, .6, 0, "box"],
  laugh: [82, 82, 0, 0, 0, 0, 1, -6, -.1, 0, 42, 12, 36, 1, 1, 0, "up"], content: [78, 80, 0, 0, 0, 0, 1, -4, -.1, 0, 26, 14, 0, 0, 0, 0, "up"],
  love: [84, 84, 0, 0, 0, 0, 1, -4, 0, 0, 32, 18, 12, .4, .9, 0, "heart"], stars: [92, 92, 0, 0, 0, 0, 1, -6, 0, 0, 42, 14, 28, 1, .8, 0, "star"],
  focus: [76, 82, .16, .10, .08, .02, .92, 4, .16, 1, 17, 3, 0, 0, 0, 0, "box"], brave: [78, 80, .24, .22, .08, 0, .95, 6, .28, 1, 28, 12, 0, 0, 0, 0, "box"],
  angry: [80, 80, .30, .34, .10, 0, .72, 10, .42, 1, 32, -8, 19, 0, 0, 1, "box"], sad: [74, 82, .18, -.26, 0, 0, 1.12, 0, -.32, 1, 22, -14, 0, 0, 0, 0, "box"],
  worried: [76, 90, .08, -.18, 0, 0, .74, -4, -.30, 1, 24, -4, 0, 0, 0, 0, "box"], surprised: [82, 100, 0, 0, 0, 0, .66, -12, -.05, 1, 13, 0, 26, 0, .5, 0, "box"],
  scared: [84, 106, 0, -.08, 0, 0, .38, -14, -.3, 1, 28, -8, 11, 0, 0, 1, "box"], dizzy: [86, 86, 0, 0, 0, 0, 1, -4, -.1, 0, 26, 0, 12, 0, 1, 0, "spiral"],
  sleepy: [74, 82, .46, 0, .06, 0, .95, 4, -.08, 0, 14, 2, 0, 0, 0, 0, "box"], asleep: [76, 70, 0, 0, 0, 0, 1, 4, 0, 0, 8, 0, 8, 0, 0, 0, "down"],
  bored: [74, 82, .40, 0, .02, 0, .95, 2, 0, 1, 20, -2, 0, 0, 0, 0, "box"], smug: [78, 80, .34, .04, .10, .06, 1, 0, .06, 1, 24, 12, 0, 0, 0, 0, "box"],
  curious: [76, 90, .02, 0, 0, 0, 1.05, -8, 0, 1, 12, 2, 5, 0, 0, 0, "box"], effort: [78, 74, .20, .18, .20, .06, .8, 10, .34, 1, 32, -4, 14, 0, 0, 1, "box"],
  whee: [82, 96, 0, 0, .04, .06, 1.05, -10, -.1, 1, 34, 8, 38, 1, 1, 0, "box"], money: [78, 96, 0, 0, 0, 0, 1, -6, 0, 0, 44, 14, 32, 1, 1, 0, "glyph"],
  dead: [84, 84, 0, 0, 0, 0, 1, 0, 0, 0, 26, -6, 0, 0, 0, 0, "cross"], ouch: [82, 80, 0, 0, 0, 0, 1, 4, .1, 0, 24, -8, 10, 0, 0, 1, "squeeze"],
  green: [82, 96, 0, 0, .04, .08, 1.1, -10, -.05, 1, 26, 14, 16, .8, .6, 0, "box"], glad: [76, 85, .02, 0, .09, .12, 1.06, -2, -.05, 0, 32, 17, 0, 0, 0, 0, "box"],
  down: [74, 80, .22, -.16, 0, 0, 1.06, 1, -.22, 1, 19, -7, 0, 0, 0, 0, "box"] };
const NAMES = Object.keys(LOOKS);

/* ---- springs: goal, value, speed ---- */
const S = {}, spring = (k, hz, bounce) => { const w = hz * 6.2832; S[k] = { g: 0, v: 0, s: 0, k: w * w, d: 2 * w * (1 - bounce) }; };
for (const [keys, hz, b] of [["w h ps bv mw mk by", 2.6, .3], ["lt la lb lc", 4.2, .15], ["px py", 5.5, .22], ["fx fy rot", 2.2, .38], ["mo", 4.6, .3], ["ba", 2.6, .3], ["r gr b teeth tongue grit cheek", 1.7, 0], ["shades", 1.7, .35]])
  for (const k of keys.split(" ")) spring(k, hz, b);
const st = { t: -9e9, on: false, live: false, look: "calm", px: 0, py: 0, rgb: [63, 230, 212], shades: 0, fx: "", eyes: "" };
let T = 0, last = 0, shape = "box", want = "box", blinkT = -1, nextBlink = 2, phase = 0, cap = { t: "", at: -9, len: 0 }, bits = [], spit = 0, gy = null, gw = null, dn = null, mv = null;

/* the dances, same moves as songFace() in face.cpp: what sits on the beat, on top of the springs */
function dance(dt) {
  if (!dn || performance.now() - dn.at > 900) { dn = mv = null; return; }
  dn.ph += dt * dn.bpm / 60; const ph = dn.ph, n = Math.floor(ph), fr = ph - n, one = n & 3, side = n & 1 ? 1 : -1, sd = dn.seed, vr = (sd + (n >> 4)) % 3, up = Math.sin(fr * Math.PI), hit = (k = 5) => Math.exp(-fr * k), h = hit(), z = .45 + .75 * dn.en, e = x => { x = clamp(x, 0, 1); return x * x * (3 - 2 * x); }, slide = e(fr * 1.7), sw = lerp(-side, side, slide), m = { x: 0, y: 0, r: 0, w: 0, h: [0, 0], gy: null };
  switch (dn.d) {
    case 0: m.y = (-30 * up + 9 * h) * z; m.h = [-26 * h * z, -26 * h * z]; m.w = 12 * h * z; m.r = vr ? sw * .08 * z : 0; m.x = vr === 2 ? sw * 24 * z : 0; break;
    case 1: m.y = (34 * hit(4) - 14) * z; m.r = (vr === 2 ? one & 2 ? .13 : -.13 : 0) * hit(3) * z; break;
    case 2: m.x = sw * (vr === 1 ? 14 : 26) * z; m.r = sw * (vr === 1 ? .12 : .06) * z; m.y = (vr === 2 ? 14 * h : -10 * up) * z; break;
    case 3: { const s = Math.sin(ph * Math.PI / 2); m.r = s * .17 * z; m.x = s * 30 * z; m.y = -8 * Math.cos(ph * Math.PI) * z; if (vr === 2) { m.w = 14 * h; m.h = [m.w, m.w]; } break; }
    case 4: { const P = [[-1, 0, -1, 30, 0], [1, 0, 1, 0, 30], [0, -1, 0, 26, 26], [0, 1, 0, -30, -30], [-1, -1, 1, 0, 30], [1, -1, -1, 30, 0], [-1, 1, 0, -30, 20], [1, 1, 0, 20, -30]], p = P[(n * 5 + sd + (n >> 3)) & 7], o = P[((n - 1) * 5 + sd + ((n - 1) >> 3)) & 7], q = i => lerp(o[i], p[i], clamp(fr * 9, 0, 1)); m.x = q(0) * 24 * z; m.y = q(1) * 14 * z; m.r = q(2) * .1 * z; m.h = [q(3) * z, q(4) * z]; break; }
    case 5: m.w = 24 * h * z; m.h = [m.w, m.w]; m.y = -14 * up * z; m.r = (vr === 1 ? sw * .1 : Math.sin(ph * .7854) * .12) * z; break;
    case 6: { const a = (sw + 1) / 2; m.gy = [2, lerp(178, 96, a), lerp(178, 96, 1 - a), 0, 0, 0]; m.r = sw * -.1 * z; m.x = sw * -14 * z; m.y = -10 * up * z; break; }
    case 7: { const a = vr === 2 ? n & 1 ? slide : 1 - slide : hit(3), b = vr === 2 ? 1 - a : a; m.gy = [5, lerp(196, 104, a), lerp(196, 104, b), 0, 0, 0]; m.y = (-22 * h + 6) * z; m.r = vr === 2 ? sw * .1 * z : 0; break; }
    case 8: m.r = Math.sin(ph * .7854) * .12 * z; m.y = 8 - 6 * h * z; m.x = Math.sin(ph * .7854 + .6) * 16 * z; break;
    default: { const k = ((n >> 3) * (1 + sd % 5 * 2) + sd) % 6; m.x = sw * 18 * z; m.r = sw * (k & 1 ? .12 : -.07) * z; m.y = -24 * up * z; m.h = [side * 14 * z, -side * 14 * z]; }
  }
  mv = m;
}
function step(ms) {
  const dt = clamp((ms - last) / 1000, 0, .08); last = ms; T += dt; dance(dt);
  const L = LOOKS[st.look] || LOOKS.calm, g = (k, v) => { S[k].g = v; }, [w, h, lt, la, lb, lc, ps, by, ba, bv, mw, mk, mo, teeth, tongue, grit, sh] = L;
  g("w", w); g("h", h); g("lt", lt); g("la", la); g("lb", lb); g("lc", lc); g("ps", ps); g("by", by); g("ba", ba); g("bv", bv); g("mw", mw); g("mk", mk); g("mo", mo); g("teeth", teeth); g("tongue", tongue); g("grit", grit);
  g("px", st.px); g("py", st.py); g("fx", st.px * 9); g("fy", st.py * 6 + (st.look === "laugh" || st.look === "whee" ? Math.sin(T * 11) * 4 : st.look === "asleep" ? Math.sin(T * 1.8) * 4 : 0));
  g("rot", st.look === "curious" ? .1 * Math.sign(Math.sin(T * .4) || 1) : st.look === "dizzy" ? Math.sin(T * 4) * .08 : 0);
  g("cheek", /u/.test(st.fx) || st.look === "love" || st.look === "content" ? .9 : 0); g("shades", st.shades);
  g("r", st.rgb[0]); g("gr", st.rgb[1]); g("b", st.rgb[2]);
  if (gw) {                                                                                 // the gym: between two telemetry lines it glides
    if (!gy || gy[0] !== gw[0]) gy = gw.slice(); else { const q = 1 - Math.exp(-dt * 16); for (let i = 1; i < gy.length; i++) gy[i] += (gw[i] - gy[i]) * q; }
    if (gy[0] === 4) { const d = S.fy; d.g = gy[1] * 96; d.v = d.g; d.s = 0; } else if (gy[0] === 2) { const d = clamp((gy[2] - gy[1]) / 78, -1, 1); S.rot.g = d * -.06; S.fx.g += d * -6; }
  } else gy = null;
  if (mv && mv.gy) gy = mv.gy;
  if (/t/.test(st.fx) || st.look === "scared" || st.look === "angry") S.fx.g += Math.sin(T * 47) * 2.4;
  if (/n/.test(st.fx)) S.fy.g += Math.abs(Math.sin(T * 6.5)) * 11;
  if (/k/.test(st.fx)) S.fx.g += Math.sin(T * 9) * 14;
  const ct = T - cap.at, i = Math.floor(ct * 15);                                         // the mouth talks, 15 letters a second
  if (cap.t && i < cap.t.length && ct < cap.len && grit < .3) { const c = cap.t[i], o = !/[a-z]/i.test(c) ? 1 : /[mbp]/i.test(c) ? 0 : /[ouw]/i.test(c) ? 9 + 5 * Math.abs(Math.sin(ct * 15)) : 6 + 13 * Math.abs(Math.sin(ct * 16.5)); S.mo.g = Math.max(mo * .4, o); S.mw.g = Math.min(mw, 30) + (o > 8 ? -3 : 2); S.teeth.g = S.tongue.g = Math.max(.5, teeth); }
  if (ct < cap.len) { const over = 186 + S.fy.g + S.mo.g + Math.max(mk, 0) * .45 - 207; if (over > 0) S.fy.g -= Math.min(over, 24); }
  for (let n = 0; n < 3; n++) for (const k in S) { const q = S[k]; q.s += ((q.g - q.v) * q.k - q.s * q.d) * dt / 3; q.v += q.s * dt / 3; }
  want = sh;
  if (blinkT >= 0) { blinkT += dt; if (blinkT > .26) { blinkT = -1; nextBlink = T + (Math.random() < .17 ? .16 : 1.6 + Math.random() * 3.4); } }
  else if (T > nextBlink && shape === "box") blinkT = 0;
  if (want !== shape && blinkT < 0) blinkT = 0;
  if (blinkT >= .08 && blinkT < .2) shape = want;
  phase += dt * (shape === "spiral" ? 2.4 : 1);
  /* small things that fly around */
  const every = s => Math.floor(T / s) !== Math.floor((T - dt) / s), R = (a, b) => a + Math.random() * (b - a), add = (k, x, y, vx, vy, size, life, c, g = 0) => { if (bits.length < 40) bits.push({ k, x, y, vx, vy, size, life, c, g, a: 0, r: R(0, 6), vr: R(-4, 4) }); };
  if ((/h/.test(st.fx) || st.look === "love") && every(.4)) add("heart", R(40, 280), R(170, 235), R(-12, 12), R(-75, -40), R(7, 13), 2, "#ff6fa8");
  if ((/z/.test(st.fx) || st.look === "asleep") && every(1.3)) add("z", 226, 74, 14, -24, 9, 3, "#9d7bff");
  if ((/w/.test(st.fx) || st.look === "worried") && every(.6)) add("drop", R(0, 1) < .5 ? 40 : 280, 60, 0, 30, 6, 1.4, "#5aa9ff", 120);
  if (/q/.test(st.fx) && every(1.1)) add("?", R(250, 286), 52, 0, -20, 12, 1.4, "#ffb81f");
  if (/b/.test(st.fx) && every(1.4)) add("!", 288, 62, 0, -8, 15, 1.3, "#ff2b4e");
  if (st.look === "money" && !(gw && gw[0] === 5) && every(.16)) add("coin", R(10, 310), -10, 0, R(60, 120), 8, 3, "#ffd23a", 60);
  if ((/c/.test(st.fx) || st.look === "stars") && every(.1)) add("conf", R(0, 320), -8, R(-20, 20), R(50, 110), 5, 3, ["#ffb81f", "#ff2b4e", "#3fe6d4", "#ff6fa8", "#54e08a", "#9d7bff", "#fff"][Math.floor(Math.random() * 7)], 40);
  if (/s/.test(st.fx) && spit !== st.fx + st.look) { spit = st.fx + st.look; for (let n = 0; n < 9; n++) { const a = R(0, 6.3); add("spark", 160, 60, Math.cos(a) * 170, Math.sin(a) * 130, 6, .7, "#ffd23a"); } } else if (!/s/.test(st.fx)) spit = 0;
  bits = bits.filter(p => { p.a += dt; p.vy += p.g * dt; p.x += p.vx * dt; p.y += p.vy * dt; p.r += p.vr * dt; return p.a < p.life && p.y < 260; });
}

/* ---- drawing, 320 x 240 like the screen ---- */
const mix = (a, b, t) => [lerp(a[0], b[0], t), lerp(a[1], b[1], t), lerp(a[2], b[2], t)], css = (c, a = 1) => `rgba(${c[0] | 0},${c[1] | 0},${c[2] | 0},${a})`, W = [255, 255, 255], INK = [11, 4, 7];
function eyePath(c, w, h, r, lt, la, lb, lc) {                                              // a rounded box cut by the lids, column by column
  const hw = w / 2, hh = h / 2, N = 30, top = [], bot = [];
  for (let i = 0; i <= N; i++) {
    const u = -Math.cos(i / N * Math.PI) * hw, e = Math.abs(u) - (hw - r), y = e > 0 ? hh - r + Math.sqrt(Math.max(0, r * r - e * e)) : hh, t = u / hw;
    const a = Math.max(-y, -hh + lt * h + la * u), b = Math.min(y, hh - lb * h - lc * h * (1 - t * t));
    if (b > a) { top.push([u, a]); bot.push([u, b]); }
  }
  c.beginPath(); if (!top.length) return;
  top.forEach(([x, y], i) => i ? c.lineTo(x, y) : c.moveTo(x, y)); bot.reverse().forEach(([x, y]) => c.lineTo(x, y)); c.closePath();
}
function heartPath(c, s) { const X = x => x * s / .62, Y = y => -(y - .52) * s / .58, r = .3536; c.beginPath(); c.moveTo(X(0), Y(0)); for (const m of [1, -1]) { for (let i = 0; i <= 14; i++) { const a = m > 0 ? -.785 + i / 14 * 3.1416 : 2.356 - i / 14 * 3.1416; c.lineTo(X(m * (.25 + r * Math.cos(a))), Y(.75 + r * Math.sin(a))); } } c.closePath(); }
function starPath(c, r, rot = 0) { c.beginPath(); for (let i = 0; i < 10; i++) { const a = -Math.PI / 2 + i * Math.PI / 5 + rot, q = i & 1 ? r * .5 : r; c.lineTo(Math.cos(a) * q, Math.sin(a) * q); } c.closePath(); }
function hill(c, w, h, y, up) { const R = (w * w + h * h) / (2 * h), a = Math.asin(Math.min(1, w / R)); c.beginPath(); up ? c.arc(0, y - h + R, R, -Math.PI / 2 - a, -Math.PI / 2 + a) : c.arc(0, y + h - R, R, Math.PI / 2 - a, Math.PI / 2 + a); }
function eye(c, i, col, scale, shut) {
  const s = i ? 1 : -1, v = k => S[k].v, turn = clamp(v("px") * .7 + v("fx") / 60, -1, 1), top = mix(col, W, .42), bot = mix(col, INK, .1);
  const ox = s * (62 - 2.5 * Math.abs(turn)) + turn * 4, oy = -24;
  let w = Math.max(v("w") + (mv ? mv.w : 0), 8) * (1 - .1 * s * turn) * (1 + shut * .1), h = lerp(Math.max(v("h") + (mv ? mv.h[i] : 0), 5) * (1 - .035 * s * turn), 6, shut);
  c.save(); c.translate(ox, oy);
  const g = c.createLinearGradient(0, -h / 2, 0, h / 2); g.addColorStop(0, css(top)); g.addColorStop(1, css(bot));
  c.fillStyle = c.strokeStyle = g; c.shadowColor = css(bot); c.shadowBlur = 20 * scale; c.lineCap = c.lineJoin = "round";
  const Q = Math.min(w, h) / 2;
  if (shape === "box") {
    const r = Math.min(w, h) * .42; eyePath(c, w, h, r, clamp(v("lt"), 0, .95) * (1 - shut), -s * v("la") * (1 - shut), clamp(v("lb"), 0, .9) * (1 - shut), v("lc") * (1 - shut)); c.fill(); c.shadowBlur = 0;
    const pr = Math.min(Math.min(w, 90) * .29 * clamp(v("ps"), .2, 1.6), w * .42), px = clamp(v("px") * (w / 2 - pr * .72), -w * .4, w * .4), py = clamp(v("py"), -1.2, 1.2) * (h / 2 - pr * .7) * .85;
    if (shut < .8) {
      c.clip(); const p = c.createRadialGradient(px, py, 0, px, py, pr * 1.09), dark = mix(INK, bot, .06), iris = mix(INK, top, .55); p.addColorStop(0, css(dark)); p.addColorStop(.55, css(mix(dark, iris, .13))); p.addColorStop(1, css(mix(dark, iris, .78)));
      c.fillStyle = p; c.beginPath(); c.ellipse(px, py, pr, pr * 1.09, 0, 0, 7); c.fill();
      c.fillStyle = "#fff"; c.beginPath(); c.arc(px - pr * .34, py - pr * .42, pr * .29, 0, 7); c.fill(); c.globalAlpha = .8; c.beginPath(); c.arc(px + pr * .36, py + pr * .4, pr * .13, 0, 7); c.fill();
    }
  } else if (shape === "up") { c.lineWidth = Q * .26 + 2; hill(c, w * .42, h * .36, h * .16, true); c.stroke(); }
  else if (shape === "down") { c.lineWidth = Q * .24 + 2; hill(c, w * .42, h * .24, -h * .12, false); c.stroke(); }
  else if (shape === "heart") { heartPath(c, Q * 1.02); c.fill(); }
  else if (shape === "star") { starPath(c, Q * 1.12, phase * .25 * -s); c.lineWidth = 4; c.fill(); c.shadowBlur = 0; c.stroke(); }
  else if (shape === "cross") { const q = Q * .95 * .7071; c.lineWidth = Q * .4 + 3; c.lineCap = "butt"; c.beginPath(); c.moveTo(-q, -q); c.lineTo(q, q); c.moveTo(q, -q); c.lineTo(-q, q); c.stroke(); }
  else if (shape === "squeeze") { c.lineWidth = Q * .3; c.beginPath(); c.moveTo(s * Q * .62, -Q * .55); c.lineTo(-s * Q * .62, 0); c.lineTo(s * Q * .62, Q * .55); c.stroke(); }
  else if (shape === "spiral") { c.lineWidth = Q * .145; c.beginPath(); const p0 = (phase * .55 + .5) % 1; for (let a = 0, end = 99; a < end; a += .16) { const r = Q * .36 * (p0 + a / 6.2832); if (r > Q * .95 && end > 98) end = a + 6; c.lineTo(Math.cos(a * -s) * Math.min(r, Q * .95), Math.sin(a * -s) * Math.min(r, Q * .95)); } c.stroke(); }
  else if (shape === "glyph") { c.font = `700 ${h * 1.02}px CP,sans-serif`; c.textAlign = "center"; c.textBaseline = "middle"; const t = gw && gw[0] === 5 ? "67"[i] : st.eyes ? st.eyes[i] || st.eyes[0] : Math.floor(T * .8 + i * .5) % 2 ? "7" : "$"; c.fillText(t, 0, h * .05); }
  c.restore();
  const b = clamp(v("bv"), 0, 1); if (b > .02) { const by = oy - Math.max(v("h"), 50) / 2 - 13 + v("by") + Math.max(v("lt"), 0) * 22, sl = s * v("ba"); c.strokeStyle = css(top, b); c.lineWidth = 9.2; c.lineCap = "round"; c.beginPath(); c.moveTo(ox - 27, by + 27 * sl); c.lineTo(ox + 27, by - 27 * sl); c.stroke(); }
}
function mouth(c, col, scale) {
  const v = k => S[k].v, turn = clamp(v("px") * .7 + v("fx") / 60, -1, 1), w = clamp(v("mw"), 3, 70), o = Math.max(v("mo"), 0), k = v("mk"), lip = css(mix(col, W, .25)), wavy = /r/.test(st.fx) || st.look === "dizzy";
  c.save(); c.translate(turn * 7, 66); c.lineCap = c.lineJoin = "round"; c.lineWidth = 6.5; c.strokeStyle = lip; c.shadowColor = css(col, .6);
  if (w < 18 && o > 3 && v("grit") < .3) { c.beginPath(); c.ellipse(0, o * .3, w, o / 2 + 1.5, 0, 0, 7); c.fillStyle = "#3a0714"; c.fill(); c.shadowBlur = 9 * scale; c.stroke(); c.restore(); return; }
  const open = clamp(o / 22, 0, 1), A = [], B = [], N = 26;
  for (let i = 0; i <= N; i++) { const t = -Math.cos(i / N * Math.PI), e = 1 - t * t, env = Math.sqrt(e), y = -k / 2 + (wavy ? 4 * Math.sin(t * 7.5 + T * 6) : 0), a = y + k * e * (1 - .75 * open) - o * .18 * env * (1 - open), b = Math.max(a, a + o * env + k * e * .75 * open * (k > 0 ? .5 : 1)); A.push([t * w, a]); B.push([t * w, b]); }
  const lipPath = () => { c.beginPath(); A.forEach(([x, y], i) => i ? c.lineTo(x, y) : c.moveTo(x, y)); B.slice().reverse().forEach(([x, y]) => c.lineTo(x, y)); c.closePath(); };
  if (o > 1) {
    c.save(); lipPath(); c.fillStyle = "#3a0714"; c.fill(); c.clip(); const mid = N / 2, t = A[mid][1], b = B[mid][1], gap = b - t;
    if (v("grit") > .3) { c.fillStyle = "#fff6ee"; c.fillRect(-w, t - 9, w * 2, gap + 18); c.strokeStyle = "#3a0714"; c.lineWidth = 1.6; c.beginPath(); for (let x = -55.5; x < 60; x += 11) { c.moveTo(x, t - 9); c.lineTo(x, b + 9); } c.moveTo(-w, (t + b) / 2); c.lineTo(w, (t + b) / 2); c.stroke(); }
    else {
      if (v("tongue") > .05) { c.fillStyle = "#ff5f7e"; c.beginPath(); c.ellipse(0, b + gap * .12, w * .62, gap * .62 * v("tongue") + .1, 0, 0, 7); c.fill(); }
      if (v("teeth") > .05 && gap > 6) { c.fillStyle = "#fff6ee"; c.beginPath(); c.moveTo(-w, -99); A.forEach(([x, y], i) => { const q = B[i][1] - y; c.lineTo(x, y + 3.2 + q * .27 * v("teeth")); }); c.lineTo(w, -99); c.closePath(); c.fill(); }
    }
    c.restore(); c.strokeStyle = lip; c.lineWidth = 6.5;
  }
  c.shadowBlur = 9 * scale; lipPath(); c.stroke(); c.restore();
}
function bit(c, p) {
  c.save(); c.translate(p.x, p.y); c.globalAlpha = clamp(Math.min(p.a * 6, (p.life - p.a) * 3), 0, 1); c.fillStyle = p.c;
  if (p.k === "heart") { heartPath(c, p.size); c.fill(); } else if (p.k === "conf") { c.rotate(p.r); c.fillRect(-p.size, -p.size * .5 * Math.cos(p.a * 7), p.size * 2, p.size * Math.cos(p.a * 7)); }
  else if (p.k === "coin") { const w = Math.abs(Math.cos(p.a * 6)) * .85 + .15; c.beginPath(); c.ellipse(0, 0, p.size * w, p.size, 0, 0, 7); c.fill(); c.fillStyle = "#9a6a00"; c.fillRect(-1 * w, -p.size * .5, 2 * w, p.size); }
  else if (p.k === "drop") { c.beginPath(); c.moveTo(0, -p.size * 1.7); c.quadraticCurveTo(p.size * 1.3, 0, 0, p.size); c.quadraticCurveTo(-p.size * 1.3, 0, 0, -p.size * 1.7); c.fill(); }
  else if (p.k === "spark") { const s = p.size; c.beginPath(); c.moveTo(0, -s); c.quadraticCurveTo(0, 0, s, 0); c.quadraticCurveTo(0, 0, 0, s); c.quadraticCurveTo(0, 0, -s, 0); c.quadraticCurveTo(0, 0, 0, -s); c.fill(); }
  else { c.font = `700 ${p.size * 2.2 + p.a * 6}px CP,sans-serif`; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText(p.k.toUpperCase(), 0, 0); }
  c.restore();
}
/* ---- the gym, same numbers as rowGym() and rowPush() in face.cpp ---- */
const STEEL = ["#c6cbd4", "#f6f9fc", "#6f7785"], LIMB = ["#dedcd8", "#ffffff", "#aaa8a6"], JOINT = ["#2f62d0", "#7fa6ff", "#1c3f8f"], PLATE = ["#e0243f", "#ff8093", "#8f1228"], RUBBER = ["#343746", "#6a7088", "#15161d"];
const SOFT = new Map(), hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
function limb(c, ax, ay, bx, by, r, k) {                                                    // a round bar, light from above left
  let q = SOFT.get(k); if (!q) { const [m, l, d] = k.map(hex); SOFT.set(k, q = [[d, 2, 0], [mix(d, m, .6), 1.82, .05], [m, 1.6, .12], [mix(m, l, .3), 1.24, .2], [mix(m, l, .62), .86, .28], [l, .42, .36]].map(([a, w, o]) => [css(a), w, o])); }
  c.lineCap = "round"; for (const [col, w, o] of q) { c.strokeStyle = col; c.lineWidth = r * w; c.beginPath(); c.moveTo(ax - r * o * .8, ay - r * o); c.lineTo(bx - r * o * .8 + .01, by - r * o); c.stroke(); }
}
function slab(c, x, y, hw, hh, r, k) { const g = c.createLinearGradient(x - hw, 0, x + hw, 0); g.addColorStop(0, k[1]); g.addColorStop(.34, k[0]); g.addColorStop(1, k[2]); c.fillStyle = g; c.beginPath(); c.roundRect(x - hw, y - hh, hw * 2, hh * 2, r); c.fill(); c.strokeStyle = "rgba(11,4,7,.45)"; c.lineWidth = 1.2; c.stroke(); }
const ease = x => { x = clamp(x, 0, 1); return x * x * (3 - 2 * x); };
function gym(c) {
  const [k, y, a, l, r, h] = gy, both = f => { for (const s of [-1, 1]) f(s, x => s < 0 ? x : 320 - x); };
  if (k === 1) {
    const t = a / 130; limb(c, 7, y - t * 153, 313, y + t * 153, 3.6, STEEL);
    both(s => {
      const n = s < 0 ? l : r; slab(c, 160 + s * 101, y + s * t * 101, 2.6, 8, 1.5, STEEL);
      for (let i = 0; i < 2; i++) if (n > i + .01) { const u = 113 + i * 18 + (1 - ease(n - i)) * 80; slab(c, 160 + s * u, y + s * t * u, 7.5, 51, 4, PLATE); }
      if (n > .99) { const u = 107 + 18 * Math.floor(n + .01); slab(c, 160 + s * u, y + s * t * u, 3, 10, 1.5, STEEL); }
      if (h > .01) { const hx = 160 + s * 86, hy = y + s * t * 86 + (1 - ease(h)) * (262 - y); limb(c, 160 + s * 122, Math.max(262, hy + 20), hx + s * 3, hy + 21, 7.5, LIMB); limb(c, hx + s * 2, hy + 17, hx + s * 2, hy + 16, 9, JOINT); for (const f of [-1, 1]) limb(c, hx + f * 6, hy + 10, hx + f * 4, hy - 7, 3, LIMB); }
    });
  } else if (k === 2) both(s => {
    const x = 160 + s * 130, q = s < 0 ? y : a; limb(c, x + s * 4, q + 14, x + s * 16, 262, 8, LIMB); limb(c, x + s * 2, q + 15, x + s * 3, q + 17, 9, JOINT); limb(c, x - 17, q, x + 17, q, 3.4, STEEL);
    for (const f of [-1, 1]) slab(c, x + f * 21, q, 7, 19, 3, RUBBER); for (const f of [-1, 1]) limb(c, x + f * 6, q + 9, x + f * 4, q - 6, 2.8, LIMB);
  });
  else if (k === 3) both((s, X) => {
    const d = (1 - ease(a)) * 130, p = y; limb(c, X(84), 260 + d, X(27), 216 + d, 9.5, LIMB); limb(c, X(56), 231 + d - p * 7, X(49), 226 + d - p * 7, 11 + p * 10, LIMB); limb(c, X(27), 216 + d, X(40), 150 + d + p * 4, 8, LIMB);
    limb(c, X(26), 217 + d, X(27), 216 + d, 10, JOINT); limb(c, X(40), 149 + d + p * 4, X(41), 146 + d + p * 4, 9, JOINT);
    for (const [ax, ay, bx, by] of [[37, 140, 34, 124], [34, 124, 42, 114], [47, 140, 53, 126], [53, 126, 48, 114]]) limb(c, X(ax), ay + d + p * 4, X(bx), by + d + p * 4, 3.5, LIMB);
  });
  else if (k === 5) both(s => {                                                             // the 67: two open hands
    const x = 160 + s * 128, q = s < 0 ? y : a; limb(c, x + s * 4, q + 20, x + s * 16, 270, 8, LIMB); limb(c, x + s * 2, q + 17, x + s * 3, q + 19, 9, JOINT); limb(c, x + s * 13, q + 3, x + s * 21, q - 9, 3.4, LIMB);
    for (let f = 0; f < 3; f++) limb(c, x - s * (f * 7 - 4), q + 3, x - s * (f * 9 - 2), q - 13 + f * 3, 3.2, LIMB); limb(c, x - 11, q + 6, x + 11, q + 6, 6.5, LIMB);
  });
  else both((s, X) => {
    const d = (1 - ease(a)) * 130, sx = 52, sy = 126 + y * 82, hx = 34, hy = 226, vx = sx - hx, vy = sy - hy, n = Math.hypot(vx, vy), o = Math.sqrt(Math.max(0, 53 * 53 - n * n / 4)), ex = (hx + sx) / 2 + vy / n * o, ey = (hy + sy) / 2 - vx / n * o;
    limb(c, X(sx), sy + d, X(ex), ey + d, 9.5, LIMB); limb(c, X(ex), ey + d, X(hx), hy + d - 6, 8, LIMB); limb(c, X(ex), ey + d, X(ex + 1), ey + d, 10, JOINT); limb(c, X(sx), sy + d, X(sx + 1), sy + d, 11, JOINT);
    for (let f = -1; f <= 1; f++) limb(c, X(hx + f * 3), hy + d - 2, X(hx + f * 11), hy + d + 9, 3.6, LIMB);
  });
}
let menu = null;
/** Draws the robot's screen: the face, or its menu while the face is not there. */
function draw(c, w, h, ms, card) {
  c.setTransform(w / 320, 0, 0, h / 240, 0, 0);
  if (performance.now() - st.t > 3000) st.live = false;                                     // no telemetry: dark
  if (!st.live) { c.fillStyle = "#05070a"; c.fillRect(0, 0, 320, 240); return; }
  if (!st.on) { if (!menu) { menu = new Image(); menu.src = "/game/robot_menu.png"; } c.fillStyle = "#12060a"; c.fillRect(0, 0, 320, 240); c.globalAlpha = card ? .16 : 1; if (menu.complete && menu.naturalWidth) c.drawImage(menu, 0, 0, 320, 240); c.globalAlpha = 1;
    if (card) { c.fillStyle = "rgba(18,6,10,.8)"; c.fillRect(0, 94, 320, 54); c.fillStyle = "#f6ece8"; c.font = "700 18px CP,sans-serif"; c.textAlign = "center"; c.textBaseline = "middle"; c.fillText("The menu is on the screen", 160, 112); c.fillStyle = "#c39a9c"; c.font = "600 13px CP,sans-serif"; c.fillText("The face comes when nobody touches it", 160, 134); } return; }
  if (ms - last > 12 || ms < last) step(ms);
  const by = mv, keep = [S.fx.v, S.fy.v, S.rot.v]; if (by) { S.fx.v += by.x; S.fy.v += by.y; S.rot.v += by.r; }
  const col = ["r", "gr", "b"].map(k => clamp(S[k].v, 0, 255)), scale = w / 320;
  c.fillStyle = css(INK); c.fillRect(0, 0, 320, 240);
  c.save(); c.translate(160, 100); c.scale(215 / 165, 1); const g = c.createRadialGradient(0, 0, 0, 0, 0, 165), tint = [col[0] * .13 + 6, col[1] * .09 + 1, col[2] * .12 + 5];
  for (const q of [0, .25, .5, .75, 1]) g.addColorStop(q, css([0, 1, 2].map(i => INK[i] + tint[i] * (1 - q * q)))); c.fillStyle = g; c.fillRect(-130, -110, 260, 260); c.restore();
  const b = blinkT < 0 ? 0 : blinkT < .08 ? blinkT / .08 : blinkT < .12 ? 1 : 1 - (blinkT - .12) / .14, shut = b * b * (3 - 2 * b);
  const ch = clamp(S.cheek.v, 0, 1) * .6; if (ch > .02) for (const s of [-1, 1]) { c.save(); c.translate(160 + s * 112, 158 + S.fy.v); c.scale(21 / 11, 1); const q = c.createRadialGradient(0, 0, 0, 0, 0, 11); q.addColorStop(0, `rgba(255,111,168,${ch})`); q.addColorStop(.6, `rgba(255,111,168,${ch * .6})`); q.addColorStop(1, "rgba(255,111,168,0)"); c.fillStyle = q; c.fillRect(-11, -11, 22, 22); c.restore(); }
  c.save(); c.translate(160 + S.fx.v, 120 + S.fy.v); c.rotate(S.rot.v); eye(c, 0, col, scale, shut); eye(c, 1, col, scale, shut); mouth(c, col, scale);
  c.restore();
  if (S.shades.v > .02) { const gy = lerp(-50, 100, S.shades.v) + S.fy.v, m = ((T * 170) % 620) - 200; c.save(); c.translate(160 + S.fx.v, gy); c.rotate(S.rot.v); c.fillStyle = "#1c1e26"; c.fillRect(-118, -33, 236, 12); for (const s of [-1, 1]) { c.beginPath(); [[-52, -33], [52, -33], [42, 18], [26, 33], [-26, 33], [-42, 18]].forEach(([x, y]) => c.lineTo(s * 62 + x, y)); c.closePath(); const q = c.createLinearGradient(0, -20, 0, 34); q.addColorStop(0, "#07080d"); q.addColorStop(1, "#333c63"); c.fillStyle = q; c.fill(); c.lineWidth = 3.5; c.strokeStyle = "#1c1e26"; c.stroke(); c.save(); c.clip(); c.fillStyle = "rgba(255,255,255,.75)"; for (const [a, d] of [[-9, 18], [16, 5]]) { c.beginPath(); c.moveTo(m + a - 20, -33); c.lineTo(m + a + d - 20, -33); c.lineTo(m + a + d + 20, 33); c.lineTo(m + a + 20, 33); c.fill(); } c.restore(); } c.restore(); }
  if (by) [S.fx.v, S.fy.v, S.rot.v] = keep;
  if (gy) gym(c);
  for (const p of bits) bit(c, p);
  const ct = T - cap.at; if (cap.t && ct < cap.len) { c.font = "700 18px CP,sans-serif"; c.textBaseline = "alphabetic"; c.textAlign = "left"; c.fillStyle = css(mix(col, W, .55), clamp((cap.len - ct) * 5, 0, 1)); c.fillText(cap.t.slice(0, Math.floor(ct * 27) + 1), 160 - c.measureText(cap.t).width / 2, 234); }
}

/* ---- from the robot ---- */
let msg = null, seen = "", heardAt = 0;
function feed(t) {
  const f = t && t.fc, y = t && t.gy; st.live = !!t; st.t = performance.now();
  if (t) acts(t.scr >= 5);
  st.on = !!(f && f[0]); if (!st.on) return;
  gw = y && y[0] ? y[0] === 3 || y[0] === 4 ? [y[0], y[1] / 100, y[2] / 100, 0, 0, 0] : [y[0], y[1], y[2], y[3] / 10, y[4] / 10, y[5] / 100] : null;
  if (t.dn) {                                                                               // our own clock runs on, the robot's beat corrects it
    const [d, p, bpm, en, seed] = t.dn, now = performance.now(), q = p / 1000, e = dn ? q - dn.ph : 9; dn = { d, bpm, en: en / 100, seed, at: now, ph: Math.abs(e) > .4 ? q : dn.ph + e * .25 };
  } else dn = mv = null;
  st.look = NAMES[f[1]] || "calm"; st.px = f[2] / 100; st.py = f[3] / 100; st.shades = f[5] ? 1 : 0;
  const n = parseInt(f[6], 16); if (n === n) st.rgb = [n >> 16 & 255, n >> 8 & 255, n & 255];
}
/** A sentence: typed below the mouth like on the robot. */
function said(t, dup) { if (!t || t === cap.t && T - cap.at < 5) return; cap = { t, at: T, len: Math.max(1.8, t.length / 15 + 1) }; if (!dup) seen = t; }
function info(m) {
  msg = m; st.fx = m.fx || ""; st.eyes = /=(\w\w?)/.exec(st.fx)?.[1] || ""; st.fx = st.fx.replace(/=.*/, "");
  const l = (m.said || []).at(-1); if (l && l.t < 2 && l.text !== seen) { seen = l.text; said(l.text, 1); } else if (l && l.t > 6) seen = "";
  card();
}
window.RobotFace = { feed, info, said, draw, names: NAMES, state: st, get msg() { return msg; }, demo(look, o = {}) { gw = o.gym || null; Object.assign(st, { t: Infinity, live: true, on: true, look, fx: "", eyes: "", px: 0, py: 0, shades: 0, rgb: [63, 230, 212] }, o); } };

/* ---- the card in the Workshop ---- */
const MOODS = [["happy", "Happy"], ["love", "In love"], ["laugh", "Laugh"], ["smug", "Cool"], ["curious", "Curious"], ["surprised", "Surprised"], ["scared", "Scared"], ["angry", "Angry"], ["sad", "Sad"], ["sleepy", "Sleepy"], ["dizzy", "Dizzy"], ["money", "Rich"], ["stars", "Party"], ["glad", "Wink"], ["calm", "Disguise"]];
const ACTS = [["bench", "Bench press"], ["curls", "Curls"], ["pushups", "Push-ups"], ["flex", "Flex"], ["sixseven", "67"], ["pong", "Ping pong"], ["rocket", "Rocket"], ["sheep", "Count sheep"], ["scan", "Scan the room"]];
const SW = [["see", "React to the camera"], ["things", "Recognise things"], ["chatter", "Remarks now and then"], ["voice", "Voice on the speaker"]];
const WHO = { sees: "", itself: "", you: "you", casino: "casino" };
let cv = null, ctx = null, vis = false, sig = "";
async function ask(name, args) { const r = await op(name, args, true); if (!r.ok || r.data) toast(String(r.data).replace(/^\w/, c => c.toUpperCase()), r.ok ? "" : "e"); return r; }
function init() {
  cv = $("#fcCv"); if (!cv) return; ctx = cv.getContext("2d");
  $("#fcMoods").replaceChildren(...MOODS.map(([k, n]) => { const b = document.createElement("button"); b.className = "chip"; b.textContent = n; b.onclick = () => ask("face_mood", { look: k }); return b; }));
  $("#fcActs").replaceChildren(...ACTS.map(([k, n]) => { const b = document.createElement("button"); b.className = "chip"; b.textContent = n; b.onclick = () => ask("face_act", { act: k }); return b; }));
  $("#fcSet").replaceChildren(...SW.map(([k, n]) => { const r = document.createElement("div"), l = document.createElement("label"), b = document.createElement("button"); r.className = "row"; l.textContent = n; b.className = "sm tog"; b.dataset.k = k; b.textContent = "…"; b.onclick = () => { if (msg) ask("face_set", { params: { [k]: !msg[k] } }); }; r.append(l, b); return r; }));
  const say = () => { const i = $("#fcText"), t = i.value.trim(); if (t) { ask("face_say", { text: t }); i.value = ""; } };
  $("#fcSay").onclick = say; $("#fcText").addEventListener("keydown", e => { if (e.key === "Enter") say(); });
  new IntersectionObserver(e => { vis = e.at(-1).isIntersecting; }).observe(cv);
  let t = 0; const loop = ms => { requestAnimationFrame(loop); if (!vis || document.hidden || ms - t < 30) return; t = ms; draw(ctx, cv.width, cv.height, ms, true); };
  requestAnimationFrame(loop); card();
}
let actsOn = null;
function acts(ok) { if (ok === actsOn || !$("#fcActs")) return; actsOn = ok; for (const b of $("#fcActs").children) { b.disabled = !ok; b.title = ok ? "" : "The robot's screen needs the new firmware"; } }
function card() {
  if (!cv || !$("#fcState")) return;
  const m = msg, s = !m ? "waiting for the robot…" : !m.ready ? "needs the new firmware" : !m.shown ? "the menu is on the screen" : m.busy ? m.busy : m.on ? "looking around" : m.see ? "no camera picture" : "camera reactions off";
  const k = JSON.stringify([s, m?.sees, m?.light, m?.said, m?.see, m?.things, m?.chatter, m?.voice, m?.err]); if (k === sig) return; sig = k;
  $("#fcState").textContent = s;
  $("#fcSees").textContent = !m ? "–" : m.on ? m.sees || "nothing special" : m.see ? "not looking right now" : "switched off";
  $("#fcErr").hidden = !(m && m.err && m.err.length); $("#fcErr").textContent = m?.err?.join(" ") || "";
  $("#fcLog").replaceChildren(...((m && m.said) || []).slice().reverse().map(x => { const d = document.createElement("div"), q = document.createElement("span"), i = document.createElement("i"); q.textContent = x.text; i.textContent = [WHO[x.who], x.t < 5 ? "now" : x.t < 90 ? x.t + " s ago" : Math.round(x.t / 60) + " min ago"].filter(Boolean).join(", "); d.append(q, i); return d; }));
  for (const b of document.querySelectorAll("#fcSet .tog")) { const on = !!(m && m[b.dataset.k]); b.classList.toggle("on", on); b.textContent = on ? "on" : "off"; b.setAttribute("aria-pressed", on); }
}
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();
