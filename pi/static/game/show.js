"use strict";
/* Music tab -> Song show: lyrics + song + video become an animation on the robot's touch screen, with the LED strip in the same colours.
   This page writes the words as pictures (every alphabet: Arabic too, right to left with joined letters) and turns the video into 64 x 48
   grey dots. The Pi (shows.py) finds the times and the scenes and keeps the show; the robot draws it itself (firmware: stage.cpp).
   The preview is the robot's own drawing program (show.wasm = face.cpp, stage.cpp, beat.cpp, lights.cpp), so it shows what the robot shows. */
(() => {
const M = window.Music, root = $("#ssPlate"); if (!M || !root) return;
const make = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; return e; };
const fmt = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`, wait = ms => new Promise(r => setTimeout(r, ms));
const files = () => M.files(), fileOf = n => files().find(f => f.name === n), titleOf = n => { const f = fileOf(n); return f ? f.title || f.name : n; };
let song = null, S = null, busy = false, video = null, editing = false;      // the song, its show from the Pi, a chosen video file
const url = (n, w = "") => "/show/" + encodeURIComponent(n) + (w ? "/" + w : "");
async function ask(n, w, body) {
  const r = await fetch(url(n, w), body === undefined ? {} : { method: "POST", body: body instanceof Blob ? body : JSON.stringify(body) });
  if (!r.ok) throw Object.assign(Error(r.status === 409 ? "Not during a run. Do it again afterwards" : r.status === 404 ? "The Pi doesn't know the song show yet: run update_pi.bat" : (await r.text()).slice(0, 140)), { run: r.status === 409 }); return r;
}
let list = []; async function lists() { try { const r = await fetch("/shows"); if (r.ok) { list = (await r.json()).shows; draw(); winSongs(); } else if (r.status === 409) setTimeout(lists, 5000); } catch (e) {} }
const say = (t, bad) => { const e = $("#ssSay"); e.textContent = t; e.style.color = bad ? "var(--red)" : ""; };

/* ---- the words as pictures: laid out by the browser, two bits a pixel ---- */
const FONT = 'CP, NotoArabic, "Segoe UI", system-ui, sans-serif', cv = make("canvas"), cx = cv.getContext("2d", { willReadFrequently: true });
const RTL = /[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufefc]/g, LTR = /[A-Za-z\u00c0-\u058f\u0900-\u1fff\u3040-\uffdc]/g, count = (s, r) => (s.match(r) || []).length;
const isRtl = s => count(s, RTL) > count(s, LTR), tall = s => count(s, RTL) ? 1.62 : 1.24;
function bits(w, h) {                                                       // the canvas -> 4 pixels a byte
  const d = cx.getImageData(0, 0, w, h).data, line = w + 3 >> 2, o = new Uint8Array(line * h);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const a = d[(y * w + x) * 4 + 3]; o[y * line + (x >> 2)] |= Math.round(a / 85) << 6 - (x & 3) * 2; } return o;
}
function crop(w, h) { const d = cx.getImageData(0, 0, w, h).data; let a = -1, b = 0; for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (d[(y * w + x) * 4 + 3] > 40) { if (a < 0) a = y; b = y; break; } return a < 0 ? [0, h] : [Math.max(0, a - 1), Math.min(h, b + 2)]; }
function lineCard(words) {                                                  // a line of the song, at most 300 wide; the browser breaks it into rows
  const text = words.join(" "), box = make("div"); box.dir = isRtl(text) ? "rtl" : "ltr"; document.body.append(box); let s, R, W, H;
  for (const px of [27, 24, 21, 18, 15]) {
    s = px; const lh = Math.round(px * tall(text)); box.style.cssText = `position:absolute;left:0;top:0;visibility:hidden;width:max-content;max-width:300px;text-align:center;text-wrap:balance;white-space:normal;overflow-wrap:anywhere;letter-spacing:0;font:600 ${px}px/${lh}px ${FONT}`;
    box.replaceChildren(...words.flatMap((w, i) => { const e = make("span", "", w); return i ? [document.createTextNode(" "), e] : [e]; }));
    const o = box.getBoundingClientRect(); W = Math.ceil(o.width) + 4; H = Math.ceil(o.height); R = [...box.children].map(e => { const r = e.getClientRects()[0], m = r.top - o.top + r.height / 2, row = Math.floor(m / lh); return [r.left - o.left + 2, row * lh, r.width, lh, r.top - o.top]; });
    if (H <= lh * (px > 21 ? 2 : 3) + 1 && H <= 92 && W <= 306 && (W + 3 >> 2) * H <= 7296) break;
  }
  box.remove(); W = Math.min(W, 316); cv.width = W; cv.height = H; cx.font = `600 ${s}px ${FONT}`; cx.fillStyle = "#fff"; cx.textAlign = "left"; cx.textBaseline = "alphabetic"; cx.direction = isRtl(text) ? "rtl" : "ltr"; const up = cx.measureText("x").fontBoundingBoxAscent;
  words.forEach((w, i) => cx.fillText(w, R[i][0], R[i][4] + up)); const [a, b] = crop(W, H), all = R.map(([x, y, w, h]) => { const x0 = Math.max(0, Math.floor(x) - 1), y0 = Math.max(y, a), y1 = Math.min(y + h, b); return [x0, y0 - a, Math.max(1, Math.min(W, Math.ceil(x + w) + 1) - x0), Math.max(1, y1 - y0)]; });
  if (a) { const k = cx.getImageData(0, a, W, b - a); cx.clearRect(0, 0, W, H); cx.putImageData(k, 0, 0); } return [W, b - a, 0, text, all, bits(W, b - a)];
}
function bigCard(word) {                                                    // one word, as big as it can be
  let px = 92; const f = () => { cx.font = `700 ${px}px ${FONT}`; cx.textAlign = "left"; cx.textBaseline = "alphabetic"; cx.direction = isRtl(word) ? "rtl" : "ltr"; return cx.measureText(word); }; let m = f();
  for (; px > 24 && (m.actualBoundingBoxRight + m.actualBoundingBoxLeft > 292 || m.actualBoundingBoxAscent + m.actualBoundingBoxDescent > 92); px -= 4, m = f());
  const W = Math.min(300, Math.ceil(m.actualBoundingBoxRight + m.actualBoundingBoxLeft) + 4), H = Math.min(96, Math.ceil(m.actualBoundingBoxAscent + m.actualBoundingBoxDescent) + 4), x = m.actualBoundingBoxLeft + 2, y = m.actualBoundingBoxAscent + 2;
  cv.width = W; cv.height = H; f(); cx.fillStyle = "#fff"; cx.fillText(word, x, y); return [W, H, 1, word, [[0, 0, W, H]], bits(W, H)];
}
async function cardsOf(lines) {
  const all = lines.map(l => l.w.map(w => w[1]).join(" ")).join(" "); await Promise.all(["600 27px CP", "700 90px CP", ...(count(all, RTL) ? ["600 27px NotoArabic", "700 90px NotoArabic"] : [])].map(f => document.fonts.load(f, all.slice(0, 2000))));
  const C = new Map(); for (const l of lines) { const w = l.w.map(q => q[1]); if (!w.length) continue; const k = "0 " + w.join(" "); if (!C.has(k)) C.set(k, lineCard(w)); if (w.length <= 4) for (const q of w) if (!C.has("1 " + q)) C.set("1 " + q, bigCard(q)); } return [...C.values()];
}

/* ---- the video: 10 pictures a second, 64 x 48 grey dots, and where its sound lies in the song ---- */
const FPS = 10, VW = 64, VH = 48, SW = 192, SH = 144, SHOT = 1080, CANT = "This device can't show the picture of that video. MP4 with H.264 works everywhere. On an iPhone: Settings, Camera, Formats, Most Compatible.";
async function look(file) {                                                  // can this device show it? Before anything is sent to the Pi
  const v = make("video"), u = URL.createObjectURL(file); v.muted = true; v.playsInline = true; v.preload = "auto"; v.src = u; try { await new Promise((ok, no) => { const x = setTimeout(() => no(Error(CANT)), 20000); v.onloadeddata = () => { clearTimeout(x); ok(); }; v.onerror = () => { clearTimeout(x); no(Error(CANT)); }; }); if (!v.videoWidth) throw Error(CANT); } finally { v.removeAttribute("src"); v.load(); URL.revokeObjectURL(u); }
}
async function readVideo(file, tell) {
  const v = make("video"), a = make("canvas"), b = make("canvas"); a.width = 256; a.height = 192; b.width = VW; b.height = VH; const A = a.getContext("2d"), B = b.getContext("2d", { willReadFrequently: true }); A.imageSmoothingQuality = B.imageSmoothingQuality = "high";
  v.muted = true; v.playsInline = true; v.preload = "auto"; v.src = URL.createObjectURL(file); await new Promise((ok, no) => { v.onloadeddata = ok; v.onerror = () => no(Error(CANT)); });
  if (!isFinite(v.duration)) { v.currentTime = 1e7; await new Promise(r => { v.onseeked = r; }); v.currentTime = 0; await new Promise(r => { v.onseeked = r; }); }
  if (!v.videoWidth) throw Error(CANT); const len = Math.min(v.duration, 900), n = Math.max(1, Math.floor(len * FPS)), out = new Uint8Array(n * VW * VH), have = new Uint8Array(n);
  const vw = v.videoWidth, vh = v.videoHeight, k = Math.min(vw / 4, vh / 3), sw = k * 4, sh = k * 3;
  const jpg = [], jobs = new Set(), pool = []; let q = .62; const enc = (c, k) => new Promise(r => c.toBlob(r, "image/jpeg", k));      // the same pictures sharp: JPEGs of about 4 KB, more doesn't fit through the cable
  const shoot = async i => { const c = pool.pop() || Object.assign(make("canvas"), { width: SW, height: SH }), x = c.getContext("2d"); x.imageSmoothingQuality = "high"; x.drawImage(v, (vw - sw) / 2, (vh - sh) / 2, sw, sh, 0, 0, SW, SH); let k = q, o = null;
    for (let n = 0; n < 9; n++) { o = await enc(c, k); if (!o || o.size <= 4300) break; if (k > .22) k = Math.max(.2, k * .84); else { if (o.size <= 5200) break; x.drawImage(c, 0, 0, SW, SH, 0, 0, SW / 2, SH / 2); x.drawImage(c, 0, 0, SW / 2, SH / 2, 0, 0, SW, SH); } }
    if (o && o.type === "image/jpeg" && o.size <= 6144) jpg[i] = o; q = o && o.size < 3400 ? Math.min(.86, k + .02) : k; pool.push(c); };
  const grab = t => { const i = Math.min(n - 1, Math.round(t * FPS)); if (have[i]) return; A.drawImage(v, (vw - sw) / 2, (vh - sh) / 2, sw, sh, 0, 0, 256, 192); B.drawImage(a, 0, 0, VW, VH); const d = B.getImageData(0, 0, VW, VH).data; for (let p = 0; p < VW * VH; p++) { const r = d[p * 4], g = d[p * 4 + 1], q = d[p * 4 + 2]; out[i * VW * VH + p] = .6 * (.3 * r + .59 * g + .11 * q) + .4 * Math.max(r, g, q); } have[i] = 1; const j = shoot(i).catch(() => {}).then(() => jobs.delete(j)); jobs.add(j); };
  const seekTo = t => new Promise((ok, no) => { const x = setTimeout(() => no(Error("The video stopped")), 9000); v.onseeked = () => { clearTimeout(x); ok(); }; v.currentTime = t; });
  try {
    if (v.requestVideoFrameCallback) await new Promise((ok, no) => {     // plays it four times as fast and looks at every picture
      let last = performance.now(); const on = (_, m) => { last = performance.now(); if (m.mediaTime <= len) grab(m.mediaTime); tell(m.mediaTime / len); if (!v.ended && m.mediaTime < len) v.requestVideoFrameCallback(on); };
      v.requestVideoFrameCallback(on); v.onended = ok; v.playbackRate = 4; v.play().catch(no); const w = setInterval(() => { if (document.hidden) last = performance.now(); if (v.ended || v.currentTime >= len || performance.now() - last > 6000) { clearInterval(w); ok(); } }, 300);
    });
    v.pause(); let miss = 0; for (let i = 0; i < n; i++) miss += !have[i]; if (miss > n * .35) for (let i = 0; i < n; i++) if (!have[i] && !(i && have[i - 1] && i % 2)) { await seekTo(i / FPS); grab(i / FPS); if (i % 10 === 0) tell(i / n); }
  } finally { URL.revokeObjectURL(v.src); v.removeAttribute("src"); v.load(); }
  let last = have.indexOf(1); if (last < 0) throw Error("The video gave no pictures"); for (let i = 0; i < n; i++) { if (have[i]) last = i; else out.copyWithin(i * VW * VH, last * VW * VH, (last + 1) * VW * VH); }
  await Promise.all(jobs); let film = null; if (jpg.some(Boolean)) { film = []; let p = jpg.find(Boolean); for (let i = 0; i < n; i++) film.push(p = jpg[i] || p); } return { n, out, len, film };
}
const EF = 25;
function rises(b) { const d = b.getChannelData(0), h = Math.round(b.sampleRate / EF), n = Math.floor(d.length / h), e = new Float32Array(n); let last = 0, m = 0; for (let i = 0; i < n; i++) { let a = 1e-4; for (let k = i * h, q = k + h; k < q; k += 3) a += d[k] * d[k]; a = Math.log(a); e[i] = Math.max(0, a - last); last = a; m += e[i]; } m /= n || 1; for (let i = 0; i < n; i++) e[i] -= m; return e; }
async function lineUp(file, name, vlen) {                                   // song second = video second + shift
  const len = fileOf(name)?.len || 0, plain = { shift: 0, loop: Math.abs(len - vlen) > 6, sure: false };
  try {
    if (file.size > 260e6) return plain; const ac = new OfflineAudioContext(1, 1, 22050), [a, b] = await Promise.all([file.arrayBuffer(), fetch("/music/" + encodeURIComponent(name)).then(r => r.arrayBuffer())].map(p => p.then(q => ac.decodeAudioData(q)))), v = rises(a), s = rises(b);
    let best = -1, at = 0; const mean = x => { let q = 0; for (const y of x) q += y * y; return q; }, ev = mean(v), es = mean(s); for (let l = -v.length + EF * 8; l < s.length - EF * 8; l++) { let q = 0; const i0 = Math.max(0, -l), i1 = Math.min(v.length, s.length - l); for (let i = i0; i < i1; i++) q += v[i] * s[i + l]; if (q > best) { best = q; at = l; } }
    const c = best / Math.sqrt(Math.min(ev, es) ** 2 + 1e-9); return c > .28 ? { shift: at / EF, loop: false, sure: true } : plain;
  } catch (e) { return plain; }
}

/* ---- make it ---- */
let wantSharp = false;                                                      // the video has to be read once more for it
let own = null;                                                             // the song that was made from the sound of this video
async function fromVideo(f) {
  if (!f || busy) return; if (f.size > 600e6) return say("That video is bigger than 600 MB. Make it shorter or smaller first.", true); let n = null; busy = true; draw(); try {
    say("Looking at the video…"); await look(f);
    try { n = await M.add(new File([f], f.name || "Video.mp4", { type: f.type }), "", t => say(t.replace("Reading", "Taking the sound out of").replace("Preparing", "Preparing the sound of"))); }
    catch (e) { throw /can't read that format/.test(e.message) ? Error("This device can't take the sound out of that video, or it has none. Add the song as a file, then choose the video.") : /no sound in it/.test(e.message) ? Error("That video has no sound. Add the song as a file, then choose the video.") : e; }
    for (let i = 0; i < 30 && !fileOf(n); i++) await wait(200); await pick(n); if (S?.show) { own = null; say("This video is already a song with a show."); n = null; }
  } catch (e) { say(e.message || String(e), true); n = null; } finally { busy = false; draw(); }
  if (n && song === n) { video = f; own = { name: n, file: f }; await build(); }
}
/* a video for the slot machine (Arcade): its sound becomes a song, and that song gets a show with nothing but the video. -> the name of the song */
async function clip(f, tell) {
  if (busy) throw Error("Another video is on its way. Try again when it's done"); if (f.size > 600e6) throw Error("That video is bigger than 600 MB. Make it shorter or smaller first");
  busy = true; draw(); try {
    tell("Looking at the video…"); await look(f); let n; try { n = await M.add(new File([f], f.name || "Video.mp4", { type: f.type }), "", t => tell(t.replace("Reading", "Taking the sound out of").replace("Preparing", "Preparing the sound of"))); }
    catch (e) { throw /can't read that format|no sound in it/.test(e.message) ? Error("That video has no sound, or this device can't read it") : /too short/.test(e.message) ? Error("That video is too short. It needs 1.2 s or more") : e; }
    for (let i = 0; i < 30 && !fileOf(n); i++) await wait(200); const old = (await (await ask(n)).json()).show; if (old?.video) return n; if (old) throw Error(`"${titleOf(n)}" has a song show without a video. Add the video there: Music > Song show`);
    const r = await readVideo(f, k => tell(`Reading the video: ${Math.round(k * 100)} %. Keep this page open.`)); tell("The Pi listens to the sound…"); for (let i = 0; (await (await ask(n, "lines", { text: "" })).json()).wait; i++) { if (i > 90) throw Error("The Pi hasn't examined the sound yet. Try again in a minute"); await wait(1000); }
    const head = new TextEncoder().encode(JSON.stringify({ lines: [], timing: "none", text: "", look: "video", style: r.film ? "sharp" : "dots", mix: 0, cards: [], video: { sharp: r.film ? r.film.map(b => b.size) : null, n: r.n, shift: 0, loop: false, sure: true, name: f.name } })), size = new Uint8Array(4); new DataView(size.buffer).setUint32(0, head.length, true);
    tell("Sending the video to the Pi…"); await ask(n, "", new Blob([size, head, r.out, ...(r.film || [])])); if (song === n) { busy = false; pick(n); } await lists(); return n;
  } finally { busy = false; draw(); }
}
window.Shows = { clip, videos: () => list.filter(x => x.video && fileOf(x.name)).map(x => x.name) };
async function build() {
  if (busy || !song) return; const name = song, text = $("#ssText").value; if (!text.trim() && !video && !S?.show?.video) return say("Put in the lyrics or a video first.", true);
  busy = true; draw(); try {
    say("The Pi listens to the song…"); let q; for (let i = 0; ; i++) { q = await (await ask(name, "lines", { text })).json(); if (!q.wait) break; if (i > 90) throw Error("The Pi hasn't examined this song yet. Try again in a minute"); await wait(1000); }
    say("Writing the words…"); await wait(20); const C = await cardsOf(q.lines); let v = S?.show?.video && !video ? "keep" : null, grey = null, film = null;
    if (video) { const r = await readVideo(video, k => say(`Reading the video: ${Math.round(k * 100)} %. Keep this page open.`)); say("Comparing the sound of the video with the song…"); await wait(20); const u = own && own.file === video && own.name === name ? { shift: 0, loop: false, sure: true } : await lineUp(video, name, r.len); grey = r.out; film = r.film; v = { sharp: film ? film.map(b => b.size) : null, n: r.n, shift: u.shift, loop: u.loop, sure: u.sure, name: video.name }; }
    const head = new TextEncoder().encode(JSON.stringify({ lines: q.lines, timing: q.timing, text, look: S?.show?.look || "all", style: wantSharp ? "sharp" : S?.show?.style || "dots", mix: S?.show?.mix || 0, cards: C.map(c => c.slice(0, 5)), video: v })), size = new Uint8Array(4); new DataView(size.buffer).setUint32(0, head.length, true);
    say("Sending the show to the Pi…"); S = await (await ask(name, "", new Blob([size, head, ...C.map(c => c[5]), ...(grey ? [grey] : []), ...(film || [])]))).json(); wantSharp = false; video = null; editing = false; lists(); await preview();
    say(q.timing === "guess" && q.lines.length ? "Done and saved. The text had no times, so the lyrics are only a guess: use \"Tap the lyrics\" once and they fit." : S.show.moved ? "Done and saved on the robot. Read the note under Lyrics about the times." : v && v !== "keep" && v.loop ? "Done and saved on the robot. The video isn't the same recording as the song, so it runs in a loop." : "Done and saved on the robot. Press play.");
  } catch (e) { say(e.message || String(e), true); } finally { busy = false; draw(); }
}
async function change(p) { if (!S?.show || busy) return; busy = true; try { S = await (await ask(song, "change", p)).json(); if (p.save) toast("Saved on the robot"); lists(); busy = false; draw(); if (!p.save) await preview(); } catch (e) { toast(e.message, "e"); } finally { busy = false; draw(); } }

/* ---- the preview: the robot's own program ---- */
let shot = 0, core = null, sc = [], wallPix = null, filmPix = null, filmAt = null, at = 0, idx = 0, picNo = -1, shownAt = -1e9; const screen = $("#ssScreen"), g = screen.getContext("2d"), strip = $("#ssLeds"), lg = strip.getContext("2d");
async function loadCore() {
  if (core) return core; const none = new Proxy({}, { get: () => () => 0 }), b = await (await fetch("/game/show.wasm")).arrayBuffer(), { instance } = await WebAssembly.instantiate(b, { wasi_snapshot_preview1: none }), x = instance.exports; x._initialize?.(); const enc = new TextEncoder();
  core = { x, line(l) { const u = enc.encode(l), p = x.textbuf(), m = new Uint8Array(x.memory.buffer, p, 2048), n = Math.min(u.length, 2047); m.set(u.subarray(0, n)); m[n] = 0; x.line(); } }; x.start(); return core;
}
async function preview() {
  const turn = ++shot; sc = []; wallPix = filmPix = null; if (!S?.show || !S.ready) return; const n = song; try { await loadCore(); } catch (e) { say("This browser can't show the preview. The robot can.", true); return; }
  const sharp = S.show.style === "sharp" && S.show.video?.sharp, [a, w] = await Promise.all([ask(n, "script").then(r => r.json()), S.show.video ? ask(n, sharp ? "film" : "wall").then(r => r.arrayBuffer()).then(q => new Uint8Array(q)) : null]); if (n !== song || turn !== shot) return; sc = a; if (sharp) { filmPix = w; filmAt = [0]; for (const z of sharp.sizes) filmAt.push(filmAt[filmAt.length - 1] + z); } else wallPix = w; at = -1; const still = S.cues.length > 1 ? (S.show.lines.find(l => l.t + (S.show.offset || 0) > S.cues[1].t)?.t ?? S.cues[1].t) + 1 : 3; const m = M.now(); if (!(m && m.kind === "file" && m.id === song)) show(Math.min(still, S.len - 1));
}
const b64 = u => { let s = ""; for (let i = 0; i < u.length; i++) s += String.fromCharCode(u[i]); return btoa(s); };
function feed(ms) {                                                         // everything the Pi would send until this moment
  while (idx < sc.length && sc[idx][0] <= ms) core.line(sc[idx++][1]); const v = S.show.video; if (!v || !wallPix && !filmPix) return; const lead = filmPix ? .3 : .15; const t = ms / 1000, on = c => c && c.scene === "video"; let i = 0; while (i + 1 < S.cues.length && S.cues[i + 1].t <= t) i++;
  if (!on(S.cues[i]) && !(on(S.cues[i + 1]) && S.cues[i + 1].t - t < .4)) return; const n = Math.floor((t + lead - v.shift) * FPS); if (n === picNo || n < 0 || !v.loop && n >= v.n) return; picNo = n; const d = Math.round((n / FPS + v.shift - t) * 1000); if (filmPix) { const k = n % v.n, p = filmPix.subarray(filmAt[k], filmAt[k + 1]), m = Math.ceil(p.length / SHOT); for (let i = 0; i < m; i++) core.line(`FJ ${n} ${i} ${m} ${p.length} ${d} ${v.sharp.gain[k]} ${b64(p.subarray(i * SHOT, (i + 1) * SHOT))}`); return; } const o = n % v.n * 1536; for (const k of [0, 1]) core.line(`FI ${n} ${k} ${d} ${b64(wallPix.subarray(o + k * 768, o + k * 768 + 768))}`);
}
function show(sec) {
  if (!core || !sc.length) return; const want = Math.max(0, Math.round(sec * 1000)); if (at < 0 || want < at - 40 || want > at + 900) { core.x.start(); at = Math.max(0, want - 5500); idx = 0; while (idx < sc.length && sc[idx][0] < at) idx++; if (at) core.line(sc[0][1]); picNo = -1; }
  if (want <= at) return; while (at < want) { feed(at); const d = Math.min(10, want - at); core.x.run(d); at += d; }
  g.putImageData(new ImageData(new Uint8ClampedArray(core.x.memory.buffer, core.x.screen(), 320 * 240 * 4), 320, 240), 0, 0);
  const n = Math.max(1, Math.min(320, lastTel?.led?.n || 120)), L = new Uint8Array(core.x.memory.buffer, core.x.leds(n, lastTel?.led?.b ?? 150), n * 3); if (strip.width !== n) strip.width = n; const im = lg.createImageData(n, 1); for (let i = 0; i < n; i++) { for (let c = 0; c < 3; c++) im.data[i * 4 + c] = Math.min(255, 255 * (L[i * 3 + c] / 255) ** .5); im.data[i * 4 + 3] = 255; } lg.putImageData(im, 0, 0);
}
(function loop() { requestAnimationFrame(loop); if (tab !== "music" || document.hidden || !sc.length || $("#ssView").hidden) return; const n = M.now(), mine = n && n.kind === "file" && n.id === song; if (mine && !n.paused) { try { show(n.pos); } catch (e) { sc = []; console.error(e); } if (tap) tapDraw(n.pos); } if (tap) tapOver(mine ? n : null); mark(mine ? n.pos : null); })();
const NAME = { face: "Face", video: "Video", sunset: "Sunset", tunnel: "Tunnel", city: "City", stars: "Stars" };
function parts() { const E = $("#ssParts"); if (!S?.show) return; E.replaceChildren(...S.cues.map((c, i) => { const b = make("button", "", NAME[c.scene]), e = i + 1 < S.cues.length ? S.cues[i + 1].t : S.len; b.style.flexGrow = Math.max(.5, e - c.t); b.style.setProperty("--a", "#" + c.c[0]); b.style.setProperty("--b", "#" + c.c[1]); b.title = `${NAME[c.scene]}, from ${fmt(c.t)}`; b.onclick = () => { const n = M.now(); if (n && n.kind === "file" && n.id === song) M.seek(c.t + .01); else { at = -1; show(c.t + 1.4); } }; return b; })); }
let markWas = -2; function mark(p) { let k = -1; if (p !== null && S?.cues) S.cues.forEach((c, i) => { if (c.t <= p) k = i; }); if (k === markWas) return; markWas = k; [...$("#ssParts").children].forEach((b, i) => b.classList.toggle("now", i === k)); }

/* ---- tap along: once through the song, a tap at the beginning of every line ---- */
let tap = null;
function tapStart() { if (!S?.show?.lines.length) return; tap = { t: [], late: 0, last: 0 }; $("#ssTap").hidden = false; $("#ssView").classList.add("tapping"); M.play("file", song, 0); tapDraw(0); $("#ssTapNow").focus(); draw(); }
function tapEnd(msg) { tap = null; $("#ssTap").hidden = true; $("#ssView").classList.remove("tapping"); if (msg) say(msg); draw(); }
function tapDraw(p) { const L = S.show.lines, i = tap.t.length; for (const [id, k] of [["#ssL0", i - 1], ["#ssL1", i], ["#ssL2", i + 1]]) { const e = $(id), w = L[k]?.w || ""; if (e.textContent !== w) { e.textContent = w; e.dir = "auto"; } } $("#ssTapAt").textContent = `${i} of ${L.length}, ${fmt(p)}`; }
function tapOver(n) {                                                      // the song ended before the last line: keep what was tapped, the rest comes after the end
  if (n && !n.paused && n.pos >= tap.last - 3) { tap.last = n.pos; return; } if (tap.last < S.len - 1.5) return; const t = tap.t, L = S.show.lines.length; if (!t.length) return tapEnd("The song is over. Nothing changed.");
  const starts = [...t]; while (starts.length < L) starts.push(S.len + starts.length); tapEnd("The song is over. The lines you tapped have your times now."); change({ starts });
}
function tapNow() {
  const n = M.now(); if (!tap || !n || n.paused || n.id !== song) return; const late = .06 + M.late(), t = Math.max(0, n.pos - late); if (tap.t.length && t < tap.t[tap.t.length - 1] + .15) return; tap.t.push(t); tapDraw(n.pos);
  if (tap.t.length === S.show.lines.length) { const starts = tap.t; tapEnd("The lyrics have your times now. Listen to it from the start."); change({ starts }); }
}
$("#ssTapNow").onpointerdown = e => { e.preventDefault(); tapNow(); }; $("#ssTapNow").onkeydown = e => { if ((e.key === " " || e.key === "Enter") && !e.repeat) { e.preventDefault(); tapNow(); } };
$("#ssTapBack").onclick = () => { if (!tap) return; tap.last = 0; tap.t.splice(-1); const p = tap.t[tap.t.length - 1] ?? 0; M.seek(Math.max(0, (S.show.lines.length && tap.t.length ? p : 0) - .2)); tapDraw(p); }; $("#ssTapEnd").onclick = () => tapEnd("Nothing changed.");
document.addEventListener("keydown", e => { if (tap && tab === "music" && e.key === " " && !e.repeat && !/INPUT|TEXTAREA|SELECT|BUTTON/.test(e.target.tagName)) { e.preventDefault(); tapNow(); } });

/* ---- the plate ---- */
let listKey = "", chipKey = ""; const when = t => new Date(t * 1000).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
function draw() {
  const F = files(), sel = $("#ssSong"), k = JSON.stringify(F.map(f => [f.name, f.title, f.group])); if (k !== listKey) { listKey = k; sel.replaceChildren(...F.map(f => { const o = make("option", "", f.title || f.name); o.value = f.name; return o; })); if (song && !fileOf(song)) { song = null; S = null; sc = []; } if (!song && F.length) { let n = null; try { n = localStorage.getItem("htf_show"); } catch (e) {} pick(fileOf(n) ? n : F[0].name); } else sel.value = song || ""; }
  $("#ssNone").hidden = F.length > 0; $("#ssPick").hidden = !F.length; const has = !!S?.show, form = F.length > 0 && !!S && (!has || editing); $("#ssView").hidden = !has || editing; $("#ssForm").hidden = !form; $("#ssState").textContent = !F.length ? "" : !S ? "looking…" : !has ? "no show yet" : S.show.same === false ? "changed, not saved" : "saved on the robot"; const Q = list.filter(x => fileOf(x.name)), qk = JSON.stringify([Q, song, k]); $("#ssSavedRow").hidden = !Q.length; if (qk !== chipKey) { chipKey = qk; $("#ssList").replaceChildren(...Q.map(x => { const b = make("button", "chip" + (x.name === song ? " sel" : "") + (x.same ? "" : " new"), titleOf(x.name)); b.title = `${x.same ? "Saved" : "Changed since you saved it"}, ${when(x.t)}${x.lyrics ? ", lyrics" : ""}${x.video ? ", video" : ""}`; b.onclick = () => { if (!busy) pick(x.name); }; return b; })); }
  $("#ssMake").disabled = busy; $("#ssMake").textContent = busy ? "Working…" : has ? "Make it again" : "Make the show"; $("#ssCancel").hidden = !has; $("#ssVidName").textContent = video ? video.name : has && S.show.video ? "keeps the video " + S.show.video.name : "No video. It works without one too."; for (const e of document.querySelectorAll("#ssView .row button")) e.disabled = busy;
  if (!has) return; const q = S.show; document.querySelectorAll("#ssLook .chip").forEach(b => b.classList.toggle("sel", b.dataset.k === q.look)); $("#ssOff").textContent = (q.offset > 0 ? "+" : "") + q.offset.toFixed(1) + " s"; $("#ssTimes").textContent = !q.lines.length ? "no lyrics" : { guess: "guessed: tap along once", lines: "from your file", words: "from your file, every word", tap: "tapped by you" }[q.timing] || ""; $("#ssTiming").hidden = !q.lines.length || q.look === "video"; const W = words(q); $("#ssWords").textContent = W; $("#ssWords").hidden = !W; $("#ssLook .chip[data-k=video]").hidden = !q.video; const same = q.same !== false; $("#ssSave").textContent = same ? "Saved \u2713" : "Save"; $("#ssSave").classList.toggle("new", !same); $("#ssBack").hidden = same; $("#ssSaved").textContent = same ? `On the robot since ${when(q.saved)}. It stays there when the robot is switched off.` : "The robot plays it like this now. Save keeps it, or go back.";
  const n = M.now(), on = n && n.kind === "file" && n.id === song && !n.paused; $("#ssPlay").classList.toggle("on", !!on); const need = q.style === "sharp" ? 8 : 7, scr = lastTel?.scr ?? need; $("#ssOld").hidden = scr >= need; $("#ssOld").textContent = scr < 7 ? "The robot needs the new firmware for this. Until then its face dances as before." : "The sharp video needs the new firmware (screen 2.6). Until then the robot shows the light dots."; $("#ssStyleRow").hidden = !q.video || q.look === "face"; document.querySelectorAll("#ssStyle .chip").forEach(b => b.classList.toggle("sel", b.dataset.k === q.style)); if (partsOf !== S) { partsOf = S; parts(); markWas = -2; }
}
let partsOf = null;
function words(q) {                                                         // why words are missing, or not where the file has them
  if (!q.lines.length) return ""; if (q.look === "video") return "\"Only the video\" hides the lyrics. Choose another show to see them."; const a = q.after, late = a ? ` ${a === 1 ? "The last line comes" : `The last ${a} lines come`} after the end of the song, so you won't see ${a === 1 ? "it" : "them"}.` : "";
  return q.moved ? `The times in your lyrics start at ${fmt(q.moved + .3)}, but this song is only ${fmt(S.len)} long. So the first line comes at the start now. If the words don't fit, press "Tap the lyrics" once.${late}` : late.trim();
}
async function pick(n) {
  if (tap) tapEnd(); song = n; S = null; sc = []; at = -1; video = null; editing = false; try { localStorage.setItem("htf_show", n); } catch (e) {} $("#ssSong").value = n; $("#ssText").value = ""; say(""); g.clearRect(0, 0, 320, 240); draw();
  try { let r = await (await ask(n)).json(); if (n !== song) return; S = r; $("#ssText").value = r.show?.text || ""; draw(); for (let i = 0; r.show && !r.ready && i < 90; i++) { say("The Pi listens to the song…"); await wait(1500); if (n !== song) return; r = await (await ask(n)).json(); if (r.ready) { S = r; say(""); draw(); } } await preview(); } catch (e) { if (n !== song) return; if (e.run) { say("A run is on. The show comes back afterwards."); setTimeout(() => { if (n === song && !S && !busy) pick(n); }, 4000); } else say(e.message, true); }
}
$("#ssSong").onchange = e => { if (!busy) pick(e.target.value); else e.target.value = song; }; $("#ssMake").onclick = build; $("#ssCancel").onclick = () => { editing = false; wantSharp = false; video = null; say(""); draw(); }; $("#ssEdit").onclick = () => { editing = true; say(""); draw(); };
$("#ssVid").onclick = () => $("#ssVidFile").click(); $("#ssVidFile").onchange = e => { video = e.target.files[0] || null; e.target.value = ""; draw(); };
$("#ssTxt").onclick = () => $("#ssTxtFile").click(); $("#ssTxtFile").onchange = async e => { const f = e.target.files[0]; e.target.value = ""; if (!f) return; if (f.size > 400000) return say("That isn't a text file.", true); const b = await f.arrayBuffer(); let t; try { t = new TextDecoder("utf-8", { fatal: true }).decode(b); } catch (x) { t = new TextDecoder(new Uint8Array(b)[0] === 255 ? "utf-16le" : "windows-1256").decode(b); if (!count(t, RTL)) t = new TextDecoder("windows-1252").decode(b); } $("#ssText").value = t; };
$("#ssText").oninput = e => { e.target.dir = isRtl(e.target.value) ? "rtl" : "ltr"; };
$("#ssSave").onclick = () => change({ save: true }); $("#ssBack").onclick = () => change({ back: true }); $("#ssAddVid").onclick = () => $("#ssNewVid").click(); $("#ssNewVid").onchange = e => { const f = e.target.files[0]; e.target.value = ""; fromVideo(f); };
$("#ssAddSong").onclick = () => $("#ssSongFile").click(); $("#ssSongFile").onchange = async e => { const f = e.target.files[0]; e.target.value = ""; if (!f || busy) return; busy = true; draw(); try { const n = await M.add(f, "", say); for (let i = 0; i < 30 && !fileOf(n); i++) await wait(200); busy = false; draw(); await pick(n); say("The song is on the Pi. Now the lyrics and the video."); } catch (x) { say(x.message, true); } finally { busy = false; draw(); } };
$("#ssPlay").onclick = () => { const n = M.now(); if (n && n.kind === "file" && n.id === song) $("#mpPlay").click(); else M.play("file", song); setTimeout(draw, 150); };
document.querySelectorAll("#ssLook .chip").forEach(b => b.onclick = () => change({ look: b.dataset.k })); document.querySelectorAll("#ssStyle .chip").forEach(b => b.onclick = () => { if (b.dataset.k === "sharp" && !S.show.video.sharp) { wantSharp = true; editing = true; draw(); say("This show has only the dots so far. Choose the video once more, then press Make it again."); } else change({ style: b.dataset.k }); }); $("#ssMix").onclick = () => change({ mix: (S.show.mix || 0) + 1 }); $("#ssEarly").onclick = () => change({ offset: S.show.offset - .1 }); $("#ssLate").onclick = () => change({ offset: S.show.offset + .1 }); $("#ssTapGo").onclick = tapStart;
let sureT = 0; $("#ssDel").onclick = async e => { const b = e.target; if (!b.classList.contains("sure")) { b.classList.add("sure"); b.textContent = "Sure?"; sureT = setTimeout(() => { b.classList.remove("sure"); b.textContent = "Delete show"; }, 3000); return; } clearTimeout(sureT); b.classList.remove("sure"); b.textContent = "Delete show"; try { S = await (await ask(song, "delete", {})).json(); sc = []; lists(); say("The show is deleted. The song is still there."); } catch (x) { toast(x.message, "e"); } draw(); };
M.changed = draw; draw(); lists(); setInterval(() => { if (tab === "music" && S?.show) draw(); }, 1000);
})();
