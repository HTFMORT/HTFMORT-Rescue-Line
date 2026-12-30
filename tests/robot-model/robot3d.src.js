// HTFMORT replica: the robot's real CAD at true size (mm). X right, Y up, Z backwards; 0,0,0 = turning centre on the floor.
import * as T from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";

const MAT = {
  track: [0x15161a, 0.05, 0.85], plate: [0x23252b, 0.55, 0.5], metal: [0xa9adb5, 0.85, 0.38], steel: [0xc4c8d0, 0.95, 0.28],
  white: [0xe9e8e4, 0.0, 0.62], navy: [0x1d1a36, 0.1, 0.55], claw: [0x1636c4, 0.05, 0.42], black: [0x17171b, 0.1, 0.5], dark: [0x22242a, 0.35, 0.45],
  servo: [0x2c4f9e, 0.05, 0.4], blue: [0x123c96, 0.1, 0.45], green: [0x17663a, 0.1, 0.5], pcbw: [0xdfe3ea, 0.05, 0.6], relay: [0x1f62d0, 0.05, 0.45],
};
let reduce = false;                                               // "Effects" switched off on the page
let R, scene, cam, groups = {}, mats = {}, links = {}, linkMesh, head, host = null, mode = "hero", ready = false, failed = "";
let floorHero, floorLine, gridLine, waves = [], sweepArc, embers, glow, drop = -1, tilt = 0, tiltW = 0, heat = 0, armedNow = false, clock = 0;
const led = { on: false, mode: "off", c: new T.Color(0), k: 0 }, HOT = new T.Color(0xff2b4e), AMB = new T.Color(0xffb81f);
let  mapMesh, mapTex, dimGroup, labels = [], labelBox, sun;
let scrCv, scrTex, scrMesh, scrDraw = null, scrT = 0;            // the touch screen in the control panel
const pose = { shoulder: 0, clawL: 0, clawR: 0 }, now = { shoulder: 0, clawL: 0, clawR: 0 }, tr = { L: 0, R: 0, vL: 0, vR: 0 };
const V = { theta: 0.6, phi: 1.1, span: 260, fov: 30, tx: 0, ty: 60, tz: -40 }, W = { ...V };
let viewName = "3d", spin = true, dirty = 2, last = 0, touched = false, mapGeo = null, ghost = false, showDims = true;

function v3(a) { return new T.Vector3(a[0], a[1], a[2]); }

async function load(url) {
  const b = await (await fetch(url)).arrayBuffer(), n = new DataView(b).getUint32(0, true);
  head = JSON.parse(new TextDecoder().decode(new Uint8Array(b, 4, n)));
  const o = 4 + n, piv = head.pivots, S = head.scale;
  for (const [k, [c, m, r]] of Object.entries(MAT)) mats[k] = new T.MeshStandardMaterial({ color: c, metalness: m, roughness: r });
  const mk = (name, parent, p) => { const g = new T.Group(); g.position.copy(v3(p)); g.userData.p = v3(p); if (parent) g.position.sub(parent.userData.p); (parent || scene).add(g); groups[name] = g; return g; };
  const body = mk("body", null, [0, 0, 0]), arm = mk("arm", body, piv.shoulder), slide = mk("slide", arm, piv.shoulder);
  slide.position.set(0, 0, 0);
  mk("clawL", slide, piv.clawL); mk("clawR", slide, piv.clawR); mk("cam", body, piv.cam);
  for (const e of head.meshes) {
    const g = new T.BufferGeometry();
    g.setAttribute("position", new T.BufferAttribute(new Int16Array(b, o + e.p, e.nv * 4), 4));
    g.setAttribute("normal", new T.BufferAttribute(new Int8Array(b, o + e.n, e.nv * 4), 4, true));
    g.setIndex(new T.BufferAttribute(e.w === 32 ? new Uint32Array(b, o + e.i, e.ni) : new Uint16Array(b, o + e.i, e.ni), 1));
    g.boundingSphere = new T.Sphere(new T.Vector3(), 1e6);
    if (e.g === "link") {
      const N = head.links.L.length + head.links.R.length;
      linkMesh = new T.InstancedMesh(g, mats.track, N); linkMesh.castShadow = true; linkMesh.frustumCulled = false; body.add(linkMesh);
      for (const s of "LR") links[s] = head.links[s].map(a => ({ p: new T.Vector3(a[0], a[1], a[2]), q: new T.Quaternion(a[3], a[4], a[5], a[6]) }));
      continue;
    }
    const m = new T.Mesh(g, mats[e.m]), G = groups[e.g];
    m.scale.setScalar(S); m.position.copy(G.userData.p).negate(); m.castShadow = true; m.receiveShadow = true; m.frustumCulled = false;
    G.add(m);
  }
  if (head.screen) screen(body, head.screen);
  roll();
}
/* the screen of the robot: glass as big as the window of the panel, the picture 57.6 x 43.2 mm in the middle of it */
function screen(parent, s) {
  const g = new T.Group(); g.position.copy(v3(s.c)); g.rotation.x = -Math.PI / 4; parent.add(g);
  const glass = new T.Mesh(new T.PlaneGeometry(s.w - 0.4, s.h - 0.4), new T.MeshStandardMaterial({ color: 0x07080c, metalness: 0.2, roughness: 0.22 })); glass.position.z = -1.4; glass.receiveShadow = true; g.add(glass);
  scrCv = document.createElement("canvas"); scrCv.width = 320; scrCv.height = 240;
  scrTex = new T.CanvasTexture(scrCv); scrTex.colorSpace = T.SRGBColorSpace; scrTex.anisotropy = 4;
  scrMesh = new T.Mesh(new T.PlaneGeometry(57.6, 43.2), new T.MeshBasicMaterial({ map: scrTex, toneMapped: false })); scrMesh.position.z = -1.2; g.add(scrMesh); scrPaint(0);
}
function scrPaint(t) { const x = scrCv.getContext("2d"); if (scrDraw) scrDraw(x, 320, 240, t); else { x.fillStyle = "#05060a"; x.fillRect(0, 0, 320, 240); } scrTex.needsUpdate = true; }

const M = new T.Matrix4(), P = new T.Vector3(), Q = new T.Quaternion(), SV = new T.Vector3();
function roll() {
  let k = 0; SV.setScalar(head.scale);
  for (const s of "LR") {
    const L = links[s], n = L.length, u = ((tr[s] % n) + n) % n, i0 = Math.floor(u), f = u - i0;
    for (let i = 0; i < n; i++) {
      const a = L[(i + i0) % n], c = L[(i + i0 + 1) % n];
      P.lerpVectors(a.p, c.p, f); Q.slerpQuaternions(a.q, c.q, f); linkMesh.setMatrixAt(k++, M.compose(P, Q, SV));
    }
  }
  linkMesh.instanceMatrix.needsUpdate = true;
}

function line(pts, color, op = 1) {
  const g = new T.BufferGeometry().setFromPoints(pts.map(v3));
  return new T.LineSegments(g, new T.LineBasicMaterial({ color, transparent: op < 1, opacity: op }));
}
function buildFloors() {
  // hero: a round stage
  floorHero = new T.Group();
  const disc = new T.Mesh(new T.CircleGeometry(300, 72), new T.MeshStandardMaterial({ color: 0x2a0d15, metalness: 0.3, roughness: 0.75 }));
  disc.rotation.x = -Math.PI / 2; disc.position.y = -0.5; disc.receiveShadow = true; floorHero.add(disc);
  for (const [r0, r1, c, o] of [[298, 303, 0xff2b4e, 0.9], [252, 253.2, 0xff2b4e, 0.35]]) {
    const q = new T.Mesh(new T.RingGeometry(r0, r1, 96), new T.MeshBasicMaterial({ color: c, transparent: true, opacity: o })); q.rotation.x = -Math.PI / 2; q.position.y = 0.2; floorHero.add(q);
  }
  const tk = []; for (let a = 0; a < 360; a += 5) { const c = Math.cos(a * Math.PI / 180), s = Math.sin(a * Math.PI / 180), l = a % 45 ? 276 : 262; tk.push([c * l, 0.3, s * l], [c * 284, 0.3, s * 284]); }
  floorHero.add(line(tk, 0xff5a72, 0.5)); scene.add(floorHero); heroLife();
  // line view: the floor in millimetres (50 mm squares, stronger every 100)
  floorLine = new T.Group(); const a = [], b = [], X = 500, Z0 = -900, Z1 = 400;
  for (let x = -X; x <= X; x += 50) (x % 100 ? a : b).push([x, 0, Z0], [x, 0, Z1]);
  for (let z = Z0; z <= Z1; z += 50) (z % 100 ? a : b).push([-X, 0, z], [X, 0, z]);
  gridLine = new T.Group(); gridLine.add(line(a, 0x7c2536, 0.35), line(b, 0xb33a50, 0.55)); floorLine.add(gridLine);
  const sh = new T.Mesh(new T.PlaneGeometry(1200, 1200), new T.ShadowMaterial({ opacity: 0.4 })); sh.rotation.x = -Math.PI / 2; sh.position.set(0, 1.2, -200); sh.receiveShadow = true; floorLine.add(sh);
  scene.add(floorLine);
}
/* The hero stage moves with the robot's real state: rings run outwards (amber = armed), sparks rise faster
   when the motors draw current, the light under the robot has the colour of the real LED strip. */
const flat = (geo, color, op, add) => { const q = new T.Mesh(geo, new T.MeshBasicMaterial({ color, transparent: true, opacity: op, depthWrite: false, blending: add ? T.AdditiveBlending : T.NormalBlending, toneMapped: false })); q.rotation.x = -Math.PI / 2; return q; };
function heroLife() {
  for (let i = 0; i < 2; i++) { const q = flat(new T.RingGeometry(0.985, 1, 96), 0xff2b4e, 0); q.position.y = 0.6; q.userData.u = i / 2; waves.push(q); floorHero.add(q); }
  sweepArc = new T.Group(); for (let i = 0; i < 14; i++) sweepArc.add(flat(new T.RingGeometry(297, 304, 6, 1, i * 0.075, 0.075), 0xffd0c8, (i + 1) / 14 * 0.9)); sweepArc.position.y = 0.7; floorHero.add(sweepArc);
  const c = document.createElement("canvas"); c.width = c.height = 128; const g = c.getContext("2d"), r = g.createRadialGradient(64, 64, 4, 64, 64, 64); r.addColorStop(0, "#fff"); r.addColorStop(0.45, "#ffffff80"); r.addColorStop(1, "#fff0"); g.fillStyle = r; g.fillRect(0, 0, 128, 128);
  const dot = new T.CanvasTexture(c);
  glow = flat(new T.PlaneGeometry(460, 560), 0xffffff, 0, true); glow.material.map = dot; glow.position.set(0, 0.4, -20); floorHero.add(glow);
  const N = 70, pos = new Float32Array(N * 3), col = new Float32Array(N * 3), seed = [];
  for (let i = 0; i < N; i++) { const a = Math.random() * 6.283, d = 130 + Math.sqrt(Math.random()) * 230; seed.push({ a, d, h: Math.random(), v: 0.5 + Math.random(), w: Math.random() * 6.283 }); }
  const e = new T.BufferGeometry(); e.setAttribute("position", new T.BufferAttribute(pos, 3)); e.setAttribute("color", new T.BufferAttribute(col, 3));
  embers = new T.Points(e, new T.PointsMaterial({ size: 16, map: dot, vertexColors: true, transparent: true, depthWrite: false, blending: T.AdditiveBlending, toneMapped: false })); embers.frustumCulled = false; embers.userData.seed = seed; floorHero.add(embers);
}
const tc = new T.Color();
function life(dt) {
  const on = !reduce; clock += dt;
  for (const q of waves) { q.visible = on; q.userData.u = (q.userData.u + dt / (armedNow ? 2.2 : 4.5)) % 1; const u = q.userData.u; q.scale.setScalar(150 + 148 * u); q.material.color.copy(armedNow ? AMB : HOT); q.material.opacity = (armedNow ? 0.75 : 0.4) * Math.sin(Math.PI * u); }
  sweepArc.visible = on; sweepArc.rotation.y -= dt * (armedNow ? 1.5 : 0.6); for (const q of sweepArc.children) q.material.color.copy(armedNow ? AMB : HOT).lerp(tc.set(0xffffff), 0.45);
  embers.visible = on;
  if (on) {
    const p = embers.geometry.attributes.position, c = embers.geometry.attributes.color, sp = 0.10 + Math.min(1, heat / 6) * 0.5;
    embers.userData.seed.forEach((s, i) => {
      s.h += dt * sp * s.v; if (s.h > 1) { s.h -= 1; s.a = Math.random() * 6.283; }
      p.setXYZ(i, Math.cos(s.a) * s.d + Math.sin(clock * 0.8 + s.w) * 9, s.h * 330, Math.sin(s.a) * s.d + Math.cos(clock * 0.7 + s.w) * 9 - 20);
      const b = Math.sin(Math.PI * s.h) * (0.85 + 0.4 * Math.sin(clock * 5 * s.v + s.w)); tc.copy(HOT).lerp(AMB, s.v - 0.5); c.setXYZ(i, tc.r * b, tc.g * b, tc.b * b);
    });
    p.needsUpdate = c.needsUpdate = true;
  }
  // the light of the LED strip
  let k = led.on ? led.k : 0; tc.copy(led.c);
  if (led.mode === "rainbow") tc.setHSL(clock * 0.15 % 1, 1, 0.5); else if (led.mode === "police") tc.set(Math.floor(clock * 5) % 2 ? 0xff1030 : 0x1040ff);
  else if (led.mode === "breathe" && on) k *= 0.55 + 0.45 * Math.sin(clock * 2);
  glow.visible = k > 0.01; glow.material.opacity = k; glow.material.color.copy(tc);
}
function label(text, p, cls = "") {
  const d = document.createElement("div"); d.className = "r3l " + cls; d.textContent = text; labelBox.append(d); labels.push({ d, p: v3(p) });
}
function dims() {
  if (!scene) return;
  if (dimGroup) scene.remove(dimGroup);
  dimGroup = new T.Group(); labels.forEach(l => l.d.remove()); labels = [];
  scene.add(dimGroup); dirty = 2;
  if (!showDims || !head) return;
  const y = 2, seg = [], c = 0x3fe6d4;
  if (mode === "hero") {
    // overall size without the arm, from the CAD
    seg.push([-108, y, 175], [102, y, 175], [-108, y, 165], [-108, y, 185], [102, y, 165], [102, y, 185]); label("210 mm wide", [-3, y, 190]);
    seg.push([140, y, -172], [140, y, 135], [130, y, -172], [150, y, -172], [130, y, 135], [150, y, 135]); label("308 mm long", [165, y, -18]);
    seg.push([-135, 0, 130], [-135, 213, 130], [-143, 0, 130], [-127, 0, 130], [-143, 213, 130], [-127, 213, 130]); label("213 mm high", [-135, 113, 130]);
  } else {
    seg.push([-96.7, y, 165], [96.7, y, 165], [-96.7, y, 155], [-96.7, y, 175], [96.7, y, 155], [96.7, y, 175]); label("tracks 193 mm", [0, y, 188]);
    seg.push([-125, y, -150], [-125, y, 130], [-133, y, -150], [-117, y, -150], [-133, y, 130], [-117, y, 130]); label("280 mm", [-150, y, -10]);
    if (mapGeo) {
      const g = mapGeo, z0 = -g.y0, z1 = -g.y1, x = g.x + 14;
      for (let m = Math.ceil(g.y0 / 50) * 50; m <= g.y1 + 1; m += 50) seg.push([g.x, y, -m], [g.x + (m % 100 ? 8 : 16), y, -m]);
      seg.push([g.x, y, z0], [g.x, y, z1]);
      for (let m = Math.ceil(g.front / 100) * 100; m <= g.y1; m += 100) if (m >= g.y0) label(`${m - g.front} mm${m + 100 > g.y1 ? " ahead" : ""}`, [x + (m + 100 > g.y1 ? 50 : 34), y, -m], "sm");
      label(`map ${g.x * 2} mm wide`, [-60, y, z1 - 16]);
    }
  }
  dimGroup.add(line(seg, c, 0.95));
}

const VIEWS = {
  hero: { "3d": { theta: 0.62, phi: 1.2, fov: 28, box: [345, 205], t: [0, 88, -45] }, top: { theta: 0, phi: 0.001, fov: 4, box: [250, 330], t: [0, 0, -40] }, side: { theta: Math.PI / 2, phi: 1.5, fov: 8, box: [330, 180], t: [0, 100, -60] } },
  line: { "3d": { theta: 0.42, phi: 0.8, fov: 28, box: [375, 300], t: [45, 0, -150] }, top: { theta: 0, phi: 0.001, fov: 4, box: [285, 425], t: [15, 0, -118] }, side: { theta: Math.PI / 2, phi: 1.45, fov: 8, box: [400, 190], t: [0, 80, -170] } },
};
function setView(n, jump) {
  viewName = n; const v = VIEWS[mode][n]; if (!v || !host) return;
  const asp = Math.max(0.3, host.clientWidth / Math.max(1, host.clientHeight));
  Object.assign(W, { theta: v.theta, phi: v.phi, fov: v.fov, span: Math.max(v.box[1], v.box[0] / asp), tx: v.t[0], ty: v.t[1], tz: v.t[2] });
  while (V.theta - W.theta > Math.PI) V.theta -= 2 * Math.PI; while (V.theta - W.theta < -Math.PI) V.theta += 2 * Math.PI;
  touched = false; if (jump || reduce) Object.assign(V, W); dirty = 2;
}
function size() {
  if (!host || !R) return;
  const w = host.clientWidth, h = host.clientHeight; if (!w || !h) return;
  R.setPixelRatio(Math.min(devicePixelRatio || 1, 2)); R.setSize(w, h, false); cam.aspect = w / h; if (!touched) setView(viewName, true); dirty = 2;
}
function init() {
  if (R || failed) return;
  try { R = new T.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "low-power" }); }
  catch (e) { failed = "This browser has no 3D (WebGL)."; return; }
  R.toneMapping = T.ACESFilmicToneMapping; R.toneMappingExposure = 1.05; R.shadowMap.enabled = true; R.shadowMap.type = T.PCFSoftShadowMap;
  R.domElement.className = "r3c"; labelBox = document.createElement("div"); labelBox.className = "r3ls";
  scene = new T.Scene(); cam = new T.PerspectiveCamera(30, 1, 10, 40000);
  const pm = new T.PMREMGenerator(R); scene.environment = pm.fromScene(new RoomEnvironment(), 0.04).texture; scene.environmentIntensity = 0.55;
  sun = new T.DirectionalLight(0xfff1e6, 2.2); sun.position.set(260, 620, -260); sun.castShadow = true;
  Object.assign(sun.shadow.camera, { left: -420, right: 420, top: 420, bottom: -420, near: 50, far: 1500 }); sun.shadow.mapSize.set(1024, 1024); sun.shadow.bias = -0.002; sun.shadow.normalBias = 1.5; scene.add(sun, sun.target);
  const rim = new T.DirectionalLight(0xff2b4e, 2.4); rim.position.set(-420, 180, 360); scene.add(rim);
  const rim2 = new T.DirectionalLight(0x3fe6d4, 0.7); rim2.position.set(420, 120, 420); scene.add(rim2);
  buildFloors();
  load("/game/robot.bin").then(() => { ready = true; if (!reduce) drop = 0; dims(); setGhost(ghost); dirty = 2; api.onready?.(); }).catch(e => { failed = "Could not load the robot: " + e.message; api.onready?.(); });
  new ResizeObserver(size).observe(labelBox);
  controls(R.domElement); requestAnimationFrame(loop);
}
function controls(el) {
  const pts = new Map(); let d0 = 0;
  el.addEventListener("pointerdown", e => { pts.set(e.pointerId, [e.clientX, e.clientY]); el.setPointerCapture(e.pointerId); spin = false; touched = true; });
  el.addEventListener("pointermove", e => {
    if (!pts.has(e.pointerId)) return;
    const o = pts.get(e.pointerId), n = [e.clientX, e.clientY]; pts.set(e.pointerId, n);
    if (pts.size === 1) {
      if (viewName === "top") { const k = 2 * W.span / el.clientHeight; W.tx -= (n[0] - o[0]) * k; W.tz -= (n[1] - o[1]) * k; }
      else { W.theta -= (n[0] - o[0]) * 0.008; W.phi = T.MathUtils.clamp(W.phi - (n[1] - o[1]) * 0.006, 0.05, 1.54); }
    } else { const a = [...pts.values()], d = Math.hypot(a[0][0] - a[1][0], a[0][1] - a[1][1]); if (d0) W.span = T.MathUtils.clamp(W.span * d0 / d, 60, 900); d0 = d; }
    dirty = 2;
  });
  const up = e => { pts.delete(e.pointerId); d0 = 0; };
  el.addEventListener("pointerup", up); el.addEventListener("pointercancel", up);
  el.addEventListener("wheel", e => { e.preventDefault(); touched = true; W.span = T.MathUtils.clamp(W.span * Math.exp(e.deltaY * 0.001), 60, 900); dirty = 2; }, { passive: false });
  el.addEventListener("dblclick", () => setView(viewName));
}
function setGhost(on) {
  ghost = on; for (const m of Object.values(mats)) { m.transparent = on; m.opacity = on ? 0.28 : 1; m.depthWrite = !on; m.needsUpdate = true; } dirty = 2;
}
function loop(t) {
  requestAnimationFrame(loop);
  if (!host || document.hidden || t - last < 32) return;
  const dt = Math.min(0.1, (t - last) / 1000); last = t;
  let mv = false; const k = 1 - Math.exp(-dt * 7);
  for (const q of Object.keys(V)) { const d = W[q] - V[q]; if (Math.abs(d) > (q === "span" || q[0] === "t" && q !== "theta" ? 0.05 : 0.0005)) { V[q] += d * k; mv = true; } }
  for (const q of Object.keys(now)) { const d = pose[q] - now[q]; if (Math.abs(d) > 0.05) { now[q] += d * k; mv = true; } }
  if (ready && (tr.vL || tr.vR)) { tr.L -= tr.vL * dt / 10; tr.R -= tr.vR * dt / 10; roll(); mv = true; }
  if (mode === "hero" && !reduce) mv = true;
  if (mode === "line" && !reduce && (tr.vL || tr.vR)) { gridLine.position.z = (((gridLine.position.z + (tr.vL + tr.vR) / 2 * dt) % 100) + 100) % 100; mv = true; }   // the floor passes under the robot
  tiltW = reduce ? 0 : tiltW; if (Math.abs(tiltW - tilt) > 0.05) { tilt += (tiltW - tilt) * k; mv = true; }
  if (drop >= 0) { drop += dt; mv = true; if (drop > 1.1 || reduce) drop = -1; }
  if (mode === "hero" && spin && !reduce && viewName === "3d") { W.theta += dt * 0.12; V.theta += dt * 0.12; mv = true; }
  if (scrDraw && ready && t - scrT > (reduce ? 250 : 60) && Math.cos(V.theta) > -0.25) { scrT = t; scrPaint(t); mv = true; }                 // only while the screen can be seen
  if (!mv && dirty <= 0) return;
  dirty--;
  if (ready) {
    const r = Math.PI / 180; groups.arm.rotation.x = -now.shoulder * r; groups.clawL.rotation.y = -now.clawL * r; groups.clawR.rotation.y = now.clawR * r;
    // falls onto the stage once, when the page opens; leans like the real robot when that is tilted
    const u = drop < 0 ? 1 : drop / 1.1, h = u < 0.36 ? 1 - (u / 0.36) ** 2 : u < 0.72 ? 0.14 * (1 - ((u - 0.54) / 0.18) ** 2) : u < 1 ? 0.03 * (1 - ((u - 0.86) / 0.14) ** 2) : 0;
    groups.body.rotation.x = tilt * r; groups.body.position.y = 210 * h + Math.abs(Math.sin(tilt * r)) * 140;
  }
  if (mode === "hero") life(dt);
  const rad = V.span / Math.tan(V.fov * Math.PI / 360), sp = Math.sin(V.phi);
  cam.fov = V.fov; cam.near = Math.max(10, rad - 1600); cam.far = rad + 2500; cam.position.set(V.tx + rad * sp * Math.sin(V.theta), V.ty + rad * Math.cos(V.phi), V.tz + rad * sp * Math.cos(V.theta));
  cam.up.set(0, 1, 0); if (V.phi < 0.02) cam.up.set(-Math.sin(V.theta), 0, -Math.cos(V.theta)); cam.lookAt(V.tx, V.ty, V.tz); cam.updateProjectionMatrix();
  floorHero.visible = mode === "hero"; floorLine.visible = mode === "line"; if (mapMesh) mapMesh.visible = mode === "line" && !!mapGeo;
  R.render(scene, cam);
  const w = host.clientWidth, h = host.clientHeight;
  for (const l of labels) { P.copy(l.p).project(cam); l.d.style.transform = `translate(-50%,-50%) translate(${((P.x + 1) / 2 * w).toFixed(1)}px,${((1 - P.y) / 2 * h).toFixed(1)}px)`; }
}
const api = {
  onready: null,
  get failed() { return failed; }, get ready() { return ready; },
  mount(el, m) {
    init(); if (failed) return false;
    if (host === el && mode === m) return true;
    host = el; mode = m; el.prepend(R.domElement, labelBox); dims(); size(); setView("3d", true); return true;
  },
  unmount() { host = null; },
  view: n => setView(n), get viewName() { return viewName; },
  ghost: setGhost, dims(on) { showDims = on; dims(); },
  pose(p) { Object.assign(pose, p); dirty = 2; },
  effects(on) { reduce = !on; dirty = 3; },
  /** what the real robot is doing: relays on, motor current (A), LED strip, nose up in degrees */
  state(s) {
    armedNow = !!s.armed; heat = s.amps || 0; tiltW = Math.abs(s.tilt || 0) < 2.5 ? 0 : T.MathUtils.clamp(s.tilt, -40, 40);
    const l = s.led; led.on = !!l && l.m !== "off" && l.b > 0; if (led.on) { led.mode = l.m; led.c.set("#" + l.c); led.k = 0.25 + 0.6 * Math.sqrt(l.b / 255); }
    dirty = Math.max(dirty, 1);
  },
  /** what the robot's own screen shows: a function (context, width, height, ms) that draws it, or null = dark */
  screen(f) { if (scrDraw === f) return; scrDraw = f; if (scrCv) scrPaint(performance.now()); dirty = 3; },
  tracks(l, r) { if (reduce) l = r = 0; if (!tr.vL !== !l || !tr.vR !== !r) dirty = 2; tr.vL = l; tr.vR = r; },   // mm/s
  /** canvas with the floor picture; g = {x: half width, y0, y1: mm ahead of the turning centre, front: robot's front edge} */
  map(canvas, g) {
    if (!scene) return;
    const same = mapGeo && g && ["x", "y0", "y1", "front"].every(k => mapGeo[k] === g[k]);
    if (!g) { if (mapGeo) { mapGeo = null; dims(); } dirty = 2; return; }
    if (!same) {
      mapGeo = g; if (mapMesh) { scene.remove(mapMesh); mapTex.dispose(); }
      mapTex = new T.CanvasTexture(canvas); mapTex.colorSpace = T.SRGBColorSpace; mapTex.generateMipmaps = false; mapTex.minFilter = T.LinearFilter;
      mapMesh = new T.Mesh(new T.PlaneGeometry(2 * g.x, g.y1 - g.y0), new T.MeshBasicMaterial({ map: mapTex, transparent: true, toneMapped: false }));
      mapMesh.rotation.x = -Math.PI / 2; mapMesh.position.set(0, 0.8, -(g.y0 + g.y1) / 2); scene.add(mapMesh); dims();
    }
    mapTex.needsUpdate = true; dirty = 2;
  },
};
window.Robot3D = api;
window.dispatchEvent(new Event("robot3d"));
