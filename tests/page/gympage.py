def edit(p,pairs):
    s=open(p,encoding='utf-8').read()
    for a,b in pairs:
        assert s.count(a)==1,(p,s.count(a),a[:140]); s=s.replace(a,b)
    open(p,'w',encoding='utf-8').write(s)
G='/path/to/repo/pi/static/game/'
edit(G+'face.js',[
('''   telemetry "fc" = [on, look, pupil x, pupil y, mouth, sunglasses, colour],
   and "face" messages from see.py (what it sees, what it says).''','''   telemetry "fc" = [on, look, pupil x, pupil y, mouth, sunglasses, colour]
   and "gy" = the gym: [0] or [barbell 1 | dumbbells 2 | arms 3 | push-ups 4,
   numbers], and "face" messages from see.py (what it sees, what it says).'''),
('''cap = { t: "", at: -9, len: 0 }, bits = [], spit = 0;''','''cap = { t: "", at: -9, len: 0 }, bits = [], spit = 0, gy = null, gw = null;'''),
('''  if (/t/.test(st.fx) || st.look === "scared"''','''  if (gw) {                                                                                 // the gym: between two telemetry lines it glides
    if (!gy || gy[0] !== gw[0]) gy = gw.slice(); else { const q = 1 - Math.exp(-dt * 16); for (let i = 1; i < gy.length; i++) gy[i] += (gw[i] - gy[i]) * q; }
    if (gy[0] === 4) { const d = S.fy; d.g = gy[1] * 96; d.v = d.g; d.s = 0; } else if (gy[0] === 2) { const d = clamp((gy[2] - gy[1]) / 78, -1, 1); S.rot.g = d * -.06; S.fx.g += d * -6; }
  } else gy = null;
  if (/t/.test(st.fx) || st.look === "scared"'''),
('''let menu = null;
/** Draws the robot's screen''','''/* ---- the gym, same numbers as rowGym() and rowPush() in face.cpp ---- */
const STEEL = ["#c6cbd4", "#f6f9fc", "#6f7785"], LIMB = ["#dedcd8", "#ffffff", "#9c9a98"], JOINT = ["#2f62d0", "#7fa6ff", "#1c3f8f"], PLATE = ["#e0243f", "#ff8093", "#8f1228"], RUBBER = ["#343746", "#6a7088", "#15161d"];
function limb(c, ax, ay, bx, by, r, k) { c.lineCap = "round"; for (const [col, w, o] of [[k[2], 2, 0], [k[0], 1.66, .13], [k[1], .62, .36]]) { c.strokeStyle = col; c.lineWidth = r * w; c.beginPath(); c.moveTo(ax - r * o * .8, ay - r * o); c.lineTo(bx - r * o * .8 + .01, by - r * o); c.stroke(); } }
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
  else both((s, X) => {
    const d = (1 - ease(a)) * 130, sx = 52, sy = 126 + y * 82, hx = 34, hy = 226, vx = sx - hx, vy = sy - hy, n = Math.hypot(vx, vy), o = Math.sqrt(Math.max(0, 53 * 53 - n * n / 4)), ex = (hx + sx) / 2 + vy / n * o, ey = (hy + sy) / 2 - vx / n * o;
    limb(c, X(sx), sy + d, X(ex), ey + d, 9.5, LIMB); limb(c, X(ex), ey + d, X(hx), hy + d - 6, 8, LIMB); limb(c, X(ex), ey + d, X(ex + 1), ey + d, 10, JOINT); limb(c, X(sx), sy + d, X(sx + 1), sy + d, 11, JOINT);
    for (let f = -1; f <= 1; f++) limb(c, X(hx + f * 3), hy + d - 2, X(hx + f * 11), hy + d + 9, 3.6, LIMB);
  });
}
let menu = null;
/** Draws the robot's screen'''),
('''  for (const p of bits) bit(c, p);
  const ct''','''  if (gy) gym(c);
  for (const p of bits) bit(c, p);
  const ct'''),
('''  const f = t && t.fc; st.live = !!t; st.t = performance.now();
  st.on = !!(f && f[0]); if (!st.on) return;''','''  const f = t && t.fc, y = t && t.gy; st.live = !!t; st.t = performance.now();
  st.on = !!(f && f[0]); if (!st.on) return;
  gw = y && y[0] ? y[0] > 2 ? [y[0], y[1] / 100, y[2] / 100, 0, 0, 0] : [y[0], y[1], y[2], y[3] / 10, y[4] / 10, y[5] / 100] : null;
  acts(t.scr >= 5);'''),
('''demo(look, o = {}) { Object.assign(st, {''','''demo(look, o = {}) { gw = o.gym || null; Object.assign(st, {'''),
('''const SW = [["see",''','''const ACTS = [["bench", "Bench press"], ["curls", "Curls"], ["pushups", "Push-ups"], ["flex", "Flex"], ["pong", "Ping pong"], ["rocket", "Rocket"], ["sheep", "Count sheep"], ["scan", "Scan the room"]];
const SW = [["see",'''),
('''  $("#fcSet").replaceChildren(''','''  $("#fcActs").replaceChildren(...ACTS.map(([k, n]) => { const b = document.createElement("button"); b.className = "chip"; b.textContent = n; b.onclick = () => ask("face_act", { act: k }); return b; }));
  $("#fcSet").replaceChildren('''),
('''function card() {
  if (!cv''','''let actsOn = null;
function acts(ok) { if (ok === actsOn || !$("#fcActs")) return; actsOn = ok; for (const b of $("#fcActs").children) { b.disabled = !ok; b.title = ok ? "" : "The robot's screen needs the new firmware"; } }
function card() {
  if (!cv'''),
])
edit('/path/to/repo/pi/static/index.html',[
('''          <div class="chips moods" id="fcMoods"></div>
''','''          <div class="chips moods" id="fcMoods"></div>
          <div class="fcacts"><span>Do something</span><div class="chips" id="fcActs"></div></div>
'''),
])
edit(G+'game.css',[
('''.fcside .chips{margin-top:10px}''','''.fcside .chips{margin-top:10px}.fcacts{margin-top:12px}.fcacts span{font-size:13px;color:var(--mu)}.fcside .fcacts .chips{margin-top:6px}'''),
])
print('ok')
