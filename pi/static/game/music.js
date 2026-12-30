"use strict";
/* Music tab: a player for this device or for the speaker on the robot (I2S amplifier on the Pi), and your own songs.
   Songs of your own are prepared here: mono, deep bass cut (the small speaker can't play it), same loudness, WAV. */
(() => {
const RATE = 44100, N = SONGS.length - 2, fmt = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`, lenOf = i => SONGS[i][1].reduce((a, n) => a + n[1], 0) / 1000;
let out = "here", R = null, rT = 0, H = null, vol = 80, dragging = false; const plate = $("#mpName").closest(".plate"), el = new Audio(); el.preload = "auto"; let elNode = null;
try { out = localStorage.getItem("htf_out") || "here"; vol = +(localStorage.getItem("htf_vol") ?? 80); } catch (e) {}
const keep = (k, v) => { try { localStorage.setItem(k, v); } catch (e) {} };
const flag = k => !!(R || {})[k], nameOf = f => f.title || f.name;      // name = the file on the Pi, title = the name you gave it

/* ---- on this device ---- */
function hereStop(all = true) { if (!H) return; clearTimeout(H.timer); if (H.kind === "song") stopSongs(); else { el.pause(); window.Duo?.hush("page"); } if (audio?.state === "suspended") audio.resume(); if (all) H = null; }
const herePos = () => !H ? 0 : H.kind === "file" ? el.currentTime : H.paused ? H.at : Math.max(0, H.at + audio.currentTime - H.t0);
function herePlay(kind, id, at = 0) {
  hereStop(); if (!slot.sound) { $("#slSound").click(); toast("Sounds on this device are on again"); }
  const dst = soundOut(); if (audio.state === "suspended") audio.resume(); H = { kind, id, at, paused: false, t0: audio.currentTime + .06 };
  if (kind === "song") {
    H.name = SONGS[id][0]; H.len = lenOf(id); let t = 0; for (const [hz, ms] of SONGS[id][1]) { const e = t + ms / 1000; if (hz && e > at + .02) { const s = Math.max(0, t - at); tone(hz, s + .06, Math.max(.03, e - at - s - .012), "square", .045, true); } t = e; }
    H.timer = setTimeout(hereEnd, (H.len - at) * 1000 + 80); window.Duo?.play({ src: "page", i: id, pos: at, len: H.len });
  } else {
    const f = R?.files.find(q => q.name === id); H.name = f ? nameOf(f) : id; H.len = f?.len || 0; H.bpm = f?.bpm; H.off = f?.off; if (!elNode) { elNode = audio.createMediaElementSource(el); elNode.connect(dst); }
    if (el.dataset.n !== id) { el.src = "/music/" + encodeURIComponent(id); el.dataset.n = id; } el.currentTime = at; el.play().then(() => H?.id === id && window.Duo?.play({ src: "page", name: H.name, bpm: H.bpm, off: H.off, pos: el.currentTime, len: H.len })).catch(() => { toast("This device can't play that song", "e"); hereStop(); draw(); });
  }
  draw();
}
function hereEnd() { const h = H; if (!h) return; hereStop(); if (flag("loop")) herePlay(h.kind, h.id); else if (flag("shuffle")) step(1, h); else draw(); }
el.onended = hereEnd;
function herePause() { if (!H) return; if (!H.paused) { H.at = herePos(); H.paused = true; const k = H; if (H.kind === "song") { clearTimeout(H.timer); stopSongs(); } else { el.pause(); window.Duo?.hush("page"); } H = k; draw(); } else herePlay(H.kind, H.id, H.at); }

/* ---- both ---- */
const order = kind => { const F = R?.files || []; return kind === "song" || !F.length ? [...Array(N).keys()].map(i => ["song", i]) : F.map(f => ["file", f.name]); };      // next and shuffle stay in the section that is playing; your songs first
function now() { if (out === "here") return H && { name: H.name, kind: H.kind, id: H.id, len: H.len, pos: herePos(), paused: H.paused, bpm: H.bpm }; const n = R?.now; return n && { ...n, pos: Math.min(n.len, n.paused ? n.pos : n.pos + (performance.now() - rT) / 1000) }; }
const rop = async (name, a) => { const r = await op(name, a, true); if (!r.ok) toast("Robot speaker: " + r.data, "e"); return r; };
function play(kind, id) { if (out === "here") herePlay(kind, id); else rop("audio_play", { kind, key: id }); }
function step(d, from) { if (out === "robot") return rop("audio_next", { back: d < 0 }); const c = from || H, L = order(c?.kind); let k = c ? L.findIndex(q => q[0] === c.kind && q[1] === c.id) : -1; if (flag("shuffle") && L.length > 1) { let n = Math.floor(Math.random() * (L.length - 1)); k = n >= k && k >= 0 ? n + 1 : n; } else k = (k + d + L.length) % L.length; herePlay(...L[k]); }
$("#mpPlay").onclick = () => { const n = now(); if (!n) { const L = order(); return play(...L[flag("shuffle") ? Math.floor(Math.random() * L.length) : 0]); } if (out === "here") herePause(); else rop("audio_pause", { on: !n.paused }); };
$("#mpStop").onclick = () => { if (out === "here") { hereStop(); draw(); } else rop("audio_stop"); }; $("#mpNext").onclick = () => step(1); $("#mpPrev").onclick = () => { const n = now(); if (n && n.pos > 4) return seek(0); step(-1); };
function seek(s) { const n = now(); if (!n) return; if (out === "robot") return rop("audio_seek", { s }); if (H.kind === "file" && !H.paused) { el.currentTime = s; window.Duo?.play({ src: "page", name: H.name, bpm: H.bpm, off: H.off, pos: s, len: H.len }); } else if (H.paused) { H.at = s; if (H.kind === "file") el.currentTime = s; } else herePlay(H.kind, H.id, s); }
$("#mpSeek").oninput = () => { dragging = true; const n = now(); if (n) $("#mpPos").textContent = fmt(n.len * $("#mpSeek").value / 1000); }; $("#mpSeek").onchange = () => { dragging = false; const n = now(); if (n) seek(n.len * $("#mpSeek").value / 1000); };
const setCfg = (p, live) => op("audio_set", { params: p, live }, true);
$("#mpLoop").onclick = () => setCfg({ loop: !flag("loop") }); $("#mpShuf").onclick = () => setCfg({ shuffle: !flag("shuffle") });
$("#mpLeds").onclick = async () => { const on = !flag("leds"), r = await setCfg({ leds: on }); toast(!r.ok ? r.data : !on ? "LEDs: back to their own light" : (lastTel?.scr ?? 6) < 6 ? "LEDs on. The robot needs the new firmware for it" : "The LEDs follow the beat of the song", r.ok ? "" : "e"); };
$("#spEvents").onclick = () => setCfg({ events: !flag("events") }); $("#spQuiet").onclick = () => setCfg({ quiet_run: !flag("quiet_run") }); $("#spHello").onclick = () => setCfg({ hello: !flag("hello") });
document.querySelectorAll("#mpOut .chip").forEach(b => b.onclick = () => { if (b.dataset.o === out) return; const n = now(); out = b.dataset.o; keep("htf_out", out); if (n && !n.paused && n.kind) { if (out === "robot") { hereStop(); if (R?.ok) rop("audio_play", { kind: n.kind, key: n.id }); } else { rop("audio_stop"); herePlay(n.kind, n.id, n.pos); } } draw(); });
let vT = 0; const V = $("#mpVol"); V.oninput = () => { const v = +V.value; $("#mpVolTxt").textContent = v + "%"; if (out === "here") { vol = v; keep("htf_vol", v); if (pageOut) pageOut.gain.setTargetAtTime((v / 80) ** 1.6, audio.currentTime, .02); } else if (performance.now() - vT > 90) { vT = performance.now(); setCfg({ volume: v }, true); } }; V.onchange = () => { if (out === "robot") setCfg({ volume: +V.value }); };

/* a song on this device: the robot's face and LEDs dance to it too, so the Pi hears where it is (every 2 s and after a jump) */
let told = null;
function tellRobot() {
  const on = !!H && !H.paused && (H.kind !== "file" || el.readyState > 2); if (!on) { if (told) { told = null; op("audio_here", {}, true); } return; }
  const t = performance.now() / 1000, late = (typeof audio === "object" && audio && (audio.outputLatency || audio.baseLatency)) || 0, pos = Math.max(0, herePos() - late), k = H.kind + ":" + H.id;
  if (told && told.k === k && told.vol === vol && t - told.t < 2 && Math.abs(pos - told.pos - (t - told.t)) < .12) return;
  told = { k, t, pos, vol }; op("audio_here", { kind: H.kind, key: H.id, pos, vol }, true);
}
setInterval(tellRobot, 200);

/* ---- lists ---- */
const mk = (name, len, kind, id) => { const b = document.createElement("button"), t = document.createElement("b"), i = document.createElement("i"); t.textContent = name; i.textContent = fmt(len); b.append(t, i); b.dataset.id = kind + ":" + id; b.title = name; b.onclick = () => { const n = now(); if (n && n.kind === kind && n.id === id) $("#mpPlay").click(); else play(kind, id); }; return b; };
for (let i = 0; i < N; i++) $("#mpList").append(mk(SONGS[i][0], lenOf(i), "song", i));
const TU = $("#mpTunes"); TU.querySelector("small").textContent = N + " tunes"; try { TU.open = localStorage.getItem("htf_tunes") === "1"; } catch (e) {} TU.ontoggle = () => keep("htf_tunes", TU.open ? 1 : 0);
/* your songs, divided into the groups you gave them (the Pi sends them in this order: by group, then by name) */
let mineKey = null, ed = null; const IDEAS = ["Dance", "Chill", "Competition"], make = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; return e; };
function mine() {
  const F = R?.files || [], k = JSON.stringify(F); if (ed && !F.some(f => f.name === ed)) { ed = null; mineKey = null; } if (k === mineKey || ed && mineKey !== null) return;      // while you type, the list waits
  mineKey = k; const G = [...new Set(F.map(f => f.group || ""))], L = []; $("#mpCount").textContent = F.length ? F.length + (F.length > 1 ? " songs" : " song") + ", tap to play" : "none yet"; $("#mpTip").hidden = !F.length || G.some(g => g);
  for (const g of G) { const S = F.filter(f => (f.group || "") === g); if (G.length > 1 || g) { const h = make("h3", "grp", g || "No group yet"); h.append(make("small", "", String(S.length))); L.push(h); } for (const f of S) L.push(row(f, G)); }
  $("#mpMine").replaceChildren(...L);
}
const edit = name => { ed = name; mineKey = null; draw(); if (ed && matchMedia("(pointer:fine)").matches) $("#mpEdName")?.select(); };
function row(f, G) {
  const d = make("div", "own"), e = make("button", "edit", "Edit"); e.title = `Name and group of "${nameOf(f)}"`; e.onclick = () => edit(ed === f.name ? null : f.name); d.append(mk(nameOf(f), f.len, "file", f.name), e); if (ed !== f.name) return d;
  d.classList.add("open"); const p = make("div", "ed"), field = (label, value, max) => { const r = make("div", "row"), l = make("label", "", label), i = make("input"); i.type = "text"; i.maxLength = max; i.value = value; i.autocomplete = "off"; i.id = "mpEd" + label; l.htmlFor = i.id; i.onkeydown = q => { if (q.key === "Enter") save(); else if (q.key === "Escape") edit(null); }; r.append(l, i); p.append(r); return i; };
  const name = field("Name", nameOf(f), 60), group = field("Group", f.group || "", 24), C = make("div", "chips"); group.placeholder = "no group"; const mark = () => { for (const c of C.children) c.classList.toggle("sel", c.textContent.toLowerCase() === group.value.trim().toLowerCase()); };
  for (const g of new Set([...G.filter(q => q), ...IDEAS.filter(q => !G.some(o => o.toLowerCase() === q.toLowerCase()))])) { const c = make("button", "chip", g); c.onclick = () => { group.value = c.classList.contains("sel") ? "" : g; mark(); }; C.append(c); } group.oninput = mark; mark();
  const save = async () => { const r = await op("audio_edit", { name: f.name, title: name.value, group: group.value }, true); if (r.ok) { if (ed === f.name) edit(null); } else toast("Not changed: " + r.data, "e"); };
  const b = make("div", "row"), s = make("button", "save", "Save"), c = make("button", "", "Cancel"), x = make("button", "del", "Delete song"); let t = 0; s.onclick = save; c.onclick = () => edit(null); x.title = `Delete "${nameOf(f)}" from the Pi`;
  x.onclick = async () => { if (!x.classList.contains("sure")) { x.classList.add("sure"); x.textContent = "Sure?"; t = setTimeout(() => { x.classList.remove("sure"); x.textContent = "Delete song"; }, 3000); return; } clearTimeout(t); if (H?.kind === "file" && H.id === f.name) hereStop(); await rop("audio_delete", { name: f.name }); };
  b.append(s, c, x); p.append(C, make("div", "hint", `File on the Pi: ${f.name}.wav`), b); d.append(p); return d;
}
function draw() {
  mine(); const n = now(), T = !!n && !n.paused, here = out === "here"; plate.classList.toggle("playing", T); $("#mpName").textContent = n ? n.name : "Nothing playing"; $("#mpWhere").textContent = here ? "on this device" : "on the robot";
  $("#mpSub").textContent = n ? (n.paused ? "paused" : here ? "playing here" : "playing on the robot") + (n.kind === "file" && n.bpm ? `, ${Math.round(n.bpm)} beats a minute` : "") : !here && R && !R.ok ? "The robot's speaker isn't ready" : "Pick a song below";
  $("#mpLen").textContent = fmt(n ? n.len : 0); document.querySelectorAll("#mpOut .chip").forEach(b => b.classList.toggle("sel", b.dataset.o === out)); document.querySelectorAll(".mplist [data-id]").forEach(b => b.classList.toggle("now", !!n && b.dataset.id === n.kind + ":" + n.id));
  for (const [id, k] of [["#mpLoop", "loop"], ["#mpShuf", "shuffle"], ["#mpLeds", "leds"]]) $(id).classList.toggle("on", flag(k)); for (const [id, k] of [["#spEvents", "events"], ["#spQuiet", "quiet_run"], ["#spHello", "hello"]]) { $(id).classList.toggle("on", flag(k)); $(id).textContent = flag(k) ? "on" : "off"; }
  if (document.activeElement !== V || !V.matches(":active")) { V.value = here ? vol : R?.volume ?? 40; V.style.setProperty("--p", V.value + "%"); $("#mpVolTxt").textContent = V.value + "%"; } syDraw(); tick();
}
function tick() { const n = now(); if (dragging) return; $("#mpPos").textContent = fmt(n ? n.pos : 0); const s = $("#mpSeek"); s.value = n && n.len ? n.pos / n.len * 1000 : 0; s.style.setProperty("--p", s.value / 10 + "%"); s.disabled = !n; }
V.addEventListener("input", () => V.style.setProperty("--p", V.value + "%")); setInterval(() => { if (tab === "music") tick(); }, 250);

/* ---- the speaker of the robot ---- */
let wasNow = "";
window.onRobotAudio = m => {
  const first = !R; R = m; rT = performance.now(); if (H?.kind === "file") { const f = m.files.find(q => q.name === H.id); if (f) H.name = nameOf(f); } $("#spState").textContent = m.ok ? m.sim ? "simulated" : "driver ready: " + m.card.replace(/^snd_rpi_/, "") : "not ready"; $("#spState").title = m.why || m.card; const y = m.ok ? m.note : m.why; $("#spWhy").hidden = !y; $("#spWhy").textContent = y ? y[0].toUpperCase() + y.slice(1) + "." : ""; $("#spWire").open = first ? !m.ok : $("#spWire").open;
  if (!$("#spFx").children.length) for (const s of m.sounds) { const b = document.createElement("button"); b.className = "chip"; b.textContent = s; b.onclick = () => rop("audio_sound", { name: s }); $("#spFx").append(b); }
  const n = m.now, k = n && !n.paused ? n.kind + n.id : ""; if (k !== wasNow || k && Math.abs((window.Duo?.at?.("speaker") ?? n.pos) - n.pos) > .35) { wasNow = k; if (k) window.Duo?.play({ src: "speaker", i: n.kind === "song" ? n.id : -1, name: n.name, bpm: n.bpm, off: n.off, pos: n.pos, len: n.len, loop: m.loop }); else window.Duo?.hush("speaker"); }
  draw(); window.Music?.changed?.();
};
$("#spTest").onclick = () => rop("audio_sound", { name: "Test" }); $("#spLook").onclick = async () => { const r = await op("audio_info", {}, true); toast(r.ok ? "Sound driver found: " + r.data : r.data, r.ok ? "" : "e"); };

/* the sync test: the speaker says "tock", the buzzer of the robot "tick" and the LEDs flash, all on the same beat. The slider moves the face and the LEDs until you hear one sound */
const SY = $("#sySl"); let syT = 0, syOn = false;
const syText = v => { v = +v; $("#syTxt").textContent = v ? `${Math.abs(v)} ms ${v > 0 ? "later" : "earlier"}` : "0 ms"; SY.style.setProperty("--p", (v + 250) / 5 + "%"); };
const sySet = (v, live) => { v = Math.max(-250, Math.min(250, v)); SY.value = v; syText(v); if (R) R.sync = v; return setCfg({ sync: v }, live); };
SY.oninput = () => { syText(SY.value); if (performance.now() - syT > 90) { syT = performance.now(); setCfg({ sync: +SY.value }, true); } }; SY.onchange = () => sySet(+SY.value); $("#syEarly").onclick = () => sySet(+SY.value - 10); $("#syLate").onclick = () => sySet(+SY.value + 10);
$("#syTest").onclick = () => { if (!syOn) { hereStop(); draw(); } rop("audio_test", { on: !syOn }); };
function syDraw() {
  syOn = R?.now?.kind === "test"; if (!SY.matches(":active")) { SY.value = R?.sync || 0; syText(SY.value); } $("#syTest").textContent = syOn ? "Stop the test" : "Sync test"; $("#syTest").classList.toggle("go", syOn);
  $("#syHint").textContent = syOn ? "Two sounds? If the high one (buzzer) is first, tap Later. If the low one (speaker) is first, tap Earlier. When you hear one single tick, it's right." : "LEDs not on the beat? Start the test: speaker, buzzer and LEDs should come at the same moment.";
}

/* ---- your own songs ---- */
const said = (t, e) => { $("#mpUp").textContent = t; $("#mpUp").style.color = e ? "var(--red)" : ""; };
$("#mpAdd").onclick = () => $("#mpFile").click(); $("#mpAddVid").onclick = () => $("#mpVidFile").click();
$("#mpFile").onchange = e => bring(e.target, add); $("#mpVidFile").onchange = e => bring(e.target, soundOf);
async function bring(input, one) {
  const L = [...input.files], lock = on => { $("#mpAdd").disabled = $("#mpAddVid").disabled = on; }; input.value = ""; if (!L.length) return; lock(true); let good = 0;
  for (const f of L) { try { await one(f, L.length > 1 ? ` (${L.indexOf(f) + 1} of ${L.length})` : ""); good++; } catch (x) { said(`${f.name}: ${x.message || "this file can't be used"}`, true); await new Promise(r => setTimeout(r, 2500)); } }
  lock(false); if (good) said(good > 1 ? `${good} songs are on the Pi. Tap Edit to change a name.` : "The song is on the Pi. Tap Edit to change its name.");
}
/* a video: only its sound becomes a song, prepared like every other song; the picture stays on this device */
async function soundOf(f, of) {
  if (f.size > 600e6) throw Error("bigger than 600 MB, make it shorter or smaller first"); said(`Looking at ${f.name}${of}…`); if (await lasts(f) > 900) throw Error("longer than 15 minutes");
  try { return await add(f, of, t => said(t.replace(/^Reading/, "Taking the sound out of").replace(/^Preparing/, "Preparing the sound of"))); } catch (e) { throw /can't read that format/.test(e.message) ? Error("it has no sound, or this device can't read it. MP4 works best") : e; }
}
const lasts = f => new Promise(ok => {      // seconds, before the whole file is read into memory; 0 = this device can't tell
  const v = document.createElement("video"), u = URL.createObjectURL(f), end = s => { clearTimeout(x); v.onloadedmetadata = v.onerror = null; v.removeAttribute("src"); v.load(); URL.revokeObjectURL(u); ok(isFinite(s) ? s : 0); }, x = setTimeout(end, 8000, 0);
  v.preload = "metadata"; v.onloadedmetadata = () => end(v.duration); v.onerror = () => end(0); v.src = u;
});
async function add(f, of, say = said) {
  say(`Reading ${f.name}${of}…`); soundOut(); let b; try { b = await audio.decodeAudioData(await f.arrayBuffer()); } catch (e) { throw Error("this device can't read that format"); }
  if (b.duration > 900) throw Error("longer than 15 minutes"); if (b.duration < 1.2) throw Error("too short");
  say(`Preparing ${f.name}${of}…`); const o = new OfflineAudioContext(1, Math.ceil(b.duration * RATE), RATE), s = o.createBufferSource(); s.buffer = b; let p = s; for (const fr of [150, 150]) { const h = o.createBiquadFilter(); h.type = "highpass"; h.frequency.value = fr; h.Q.value = .7; p.connect(h); p = h; } const c = o.createDynamicsCompressor(); c.threshold.value = -16; c.ratio.value = 3; c.attack.value = .005; c.release.value = .2; p.connect(c).connect(o.destination); s.start();
  const d = (await o.startRendering()).getChannelData(0); let m = 0; for (let i = 0; i < d.length; i++) { const v = Math.abs(d[i]); if (v > m) m = v; } if (m < .001) throw Error("there is no sound in it"); const g = .95 / m, w = new ArrayBuffer(44 + d.length * 2), v = new DataView(w), T = (o2, t) => { for (let i = 0; i < 4; i++) v.setUint8(o2 + i, t.charCodeAt(i)); };
  T(0, "RIFF"); v.setUint32(4, 36 + d.length * 2, true); T(8, "WAVE"); T(12, "fmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, RATE, true); v.setUint32(28, RATE * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); T(36, "data"); v.setUint32(40, d.length * 2, true); const q = new Int16Array(w, 44); for (let i = 0; i < d.length; i++) q[i] = d[i] * g * 32767;
  const { bpm, off } = beat(d); const name = f.name.replace(/\.[^.]+$/, "") || "Song";
  return await new Promise((res, rej) => { const x = new XMLHttpRequest(); x.open("POST", `/music/${encodeURIComponent(name)}?bpm=${bpm.toFixed(2)}&off=${off.toFixed(3)}`); x.upload.onprogress = e => say(`Sending ${f.name}${of}: ${Math.round(e.loaded / e.total * 100)} %`); x.onload = () => x.status < 300 ? res(JSON.parse(x.responseText).name) : rej(Error(x.responseText.slice(0, 120) || "the Pi refused it")); x.onerror = () => rej(Error("the connection to the Pi broke")); x.setRequestHeader("Content-Type", "audio/wav"); x.send(w); });
}
/* the beat of a song: how loud it gets every 11.6 ms, compared with itself later on; so Mort and Vita can dance to it */
function beat(d) {
  const H1 = 512, fps = RATE / H1, n = Math.min(Math.floor(d.length / H1), Math.floor(fps * 90)), s0 = d.length / H1 > n * 1.6 ? Math.floor(n * .3) : 0, e = new Float32Array(n); let last = 0; for (let i = 0; i < n; i++) { let a = 0; const o = (i + s0) * H1; for (let k = 1; k < H1 && o + k < d.length; k += 2) { const q = d[o + k]; a += q * q; } const L = Math.log(1e-4 + a); e[i] = Math.max(0, L - last); last = L; }
  let mean = 0; for (const x of e) mean += x; mean /= n; for (let i = 0; i < n; i++) e[i] -= mean; let best = 0, bl = fps * .5; const sc = l => { let a = 0; for (let i = 0; i + l < n; i++) a += e[i] * e[i + l]; return a / (n - l); };
  for (let l = Math.floor(fps * 60 / 190); l <= fps * 60 / 66; l++) { const b = 60 * fps / l, w = Math.exp(-.5 * (Math.log2(b / 118) / .75) ** 2), a = (sc(l) + .5 * sc(2 * l)) * w; if (a > best) { best = a; bl = l; } } if (!best) return { bpm: 0, off: 0 };
  let fine = bl, fb = -1; for (let l = bl - .6; l <= bl + .6; l += .02) { let bestO = 0; const P = 16; for (let o = 0; o < P; o++) { let a = 0; for (let t = o / P * l; t < n; t += l) a += e[Math.round(t)] || 0; if (a > bestO) bestO = a; } if (bestO > fb) { fb = bestO; fine = l; } } let off = 0, ob = -1e9; for (let o = 0; o < fine; o += .5) { let a = 0; for (let t = o; t < n; t += fine) a += e[Math.round(t)] || 0; if (a > ob) { ob = a; off = o; } }
  const P = fine / fps; return { bpm: 60 / P, off: ((off + s0) / fps) % P };
}

/* ---- the picture: bars that move with the song ---- */
const cv = $("#mpEq"), g = cv.getContext("2d"); let an = null, lv = [];
(function loop() {
  requestAnimationFrame(loop); if (tab !== "music" || document.hidden) return; const Z = 4, W = Math.ceil(cv.clientWidth / Z), h = Math.ceil(cv.clientHeight / Z); if (cv.width !== W || cv.height !== h) { cv.width = W; cv.height = h; } const n = now(), B = Math.floor(W / 4); g.clearRect(0, 0, W, h); if (lv.length !== B) lv = Array(B).fill(0); let f = null;
  if (n && !n.paused && out === "here" && pageOut) { if (!an) { an = audio.createAnalyser(); an.fftSize = 1024; an.smoothingTimeConstant = .6; pageOut.connect(an); } f = new Uint8Array(an.frequencyBinCount); an.getByteFrequencyData(f); }
  let hz = 0, age = 1; if (n && !n.paused && !f && n.kind === "song") { let t = 0; for (const q of SONGS[n.id][1]) { if (n.pos * 1000 < t + q[1]) { hz = q[0]; age = (n.pos * 1000 - t) / 1000; break; } t += q[1]; } }
  for (let i = 0; i < B; i++) { let v = 0; if (f) v = f[Math.floor(4 + (i / B) ** 2.1 * 330)] / 255; else if (hz) { const c = Math.log2(hz / 180) / 3.7 * B; v = Math.exp(-(((i - c) / 3.2) ** 2)) * Math.exp(-age * 2.2) + .5 * Math.exp(-(((i - c - B * .16) / 3) ** 2)) * Math.exp(-age * 3); } else if (n && !n.paused) { const b = n.bpm || 120, p = (n.pos * b / 60) % 1; v = (.25 + .75 * Math.abs(Math.sin(i * 2.3 + Math.floor(n.pos * b / 60) * 1.7))) * (1 - .65 * p) * (1 - i / B * .5); } lv[i] = Math.max(v, lv[i] - .035); const k = Math.round(lv[i] * h * .62 / 3); for (let y = 0; y < k; y++) { g.globalAlpha = .75; g.fillStyle = y > h * .46 / 3 ? "#ff2b4e" : y > h * .3 / 3 ? "#ffb81f" : "#3fe6d4"; g.fillRect(i * 4, h - 3 * y - 2, 3, 2); } }
})();
/* for the song show (show.js). late(): how much later than its position the song is heard */
window.Music = { now, seek, add, changed: null, files: () => R?.files || [], late: () => out === "here" && audio ? audio.outputLatency || audio.baseLatency || 0 : 0, play: (kind, id, at) => { if (at === undefined || out === "here") { if (out === "here") herePlay(kind, id, at || 0); else play(kind, id); } else play(kind, id); } };
if (robotAudio) window.onRobotAudio(robotAudio); draw();
/* seen by other parts of the page (Arcade: a win stops the song here) */
const st0 = window.stopSongs; window.stopSongs = function () { const r = st0.apply(this, arguments); if (H && !H.paused) { clearTimeout(H.timer); if (H.kind === "file") el.pause(); H = null; draw(); } return r; };
})();
