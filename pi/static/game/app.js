"use strict";
const $ = s => document.querySelector(s);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
let ws = null, cfg = null, tel = null, nextId = 1;
const pending = new Map();

/* ---------------- connection ---------------- */
function connect() {
  ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
  ws.onopen = () => setPill("#pWs", "ok", "page");
  ws.onclose = () => { setPill("#pWs", "bad", "page offline"); setPill("#pStm", "bad", "STM32"); G.stm = false; G.lastTel = 0; alerts(); setTimeout(connect, 1000); };
  ws.onmessage = e => onMsg(JSON.parse(e.data));
}
function send(cmd) { return rpc({ cmd }); }
function rpc(msg, ms = 5000) {
  return new Promise(res => {
    if (!ws || ws.readyState !== 1) return res({ ok: false, data: "offline" });
    const id = nextId++;
    pending.set(id, res);
    ws.send(JSON.stringify({ id, ...msg }));
    setTimeout(() => { if (pending.has(id)) { pending.delete(id); res({ ok: false, data: "timeout" }); } }, ms);
  });
}
async function op(name, args = {}, quiet = false) {
  const r = await rpc({ op: name, ...args }, 15000);
  if (!quiet || !r.ok) addLog((r.ok ? "✓ " : "✗ ") + name + (r.data ? "  →  " + r.data : ""), r.ok ? "o" : "e");
  return r;
}
async function cmd(c, quiet) {
  const r = await send(c);
  if (!quiet || !r.ok) addLog((r.ok ? "✓ " : "✗ ") + c + (r.data ? "  →  " + r.data : ""), r.ok ? "o" : "e");
  return r;
}
let robotDance = null;
function onMsg(m) {
  if (m.type === "reply") { const r = pending.get(m.id); if (r) { pending.delete(m.id); r(m); } return; }
  if (m.type === "hello") { for (const [ch, a] of Object.entries(m.sv_last || {})) rememberSv(+ch, a); setup(m.config, m.sim); if (m.tel) render(m.tel); if (m.audio) { robotAudio = m.audio; window.onRobotAudio?.(m.audio); } robotDance = m.dance; window.onDance?.(m.dance); if (m.info) showInfo(m.info); boot("page", true); if (m.pi) renderPi(m.pi); camConnect(m.cam); return; }
  if (m.type === "pi") { renderPi(m.data); return; }
  if (m.type === "audio") { robotAudio = m; window.onRobotAudio?.(m); return; }
  if (m.type === "dance") { robotDance = m; window.onDance?.(m); return; }
  if (m.type === "face") { window.RobotFace?.info(m); return; }
  if (m.type === "vision") { renderVision(m); renderLine(m.line); return; }
  if (m.type === "config") { cfg = m.config; buildArm(); buildTuning(); buildLine(); return; }
  if (m.type === "tel") { render(m.data); return; }
  if (m.type === "link") {
    setPill("#pStm", m.stm32 ? "ok" : "bad", m.stm32 ? `STM32 ${m.rtt != null ? m.rtt + " ms" : ""}`.trim() : "STM32 no data");
    $("#stRtt").textContent = m.stm32 && m.rtt != null ? m.rtt + " ms" : "no answer";
    G.stm = !!m.stm32; boot("stm", G.stm); alerts(); mods();
    if (m.info) showInfo(m.info);
    return;
  }
  if (m.type === "evt") {
    const d = m.data;
    if ("say" in d || "snd" in d) window.RobotFace?.said(d.say);      // the face on the robot's screen talks
    else if (d.btn) addLog(`button ${d.btn} ${d.v ? "pressed" : "released"}`, "o");
    else if (d.estop) { addLog("E-STOP: motors stopped, relays off", "e"); banner("STOP", "motors stopped, relays off"); }
    else if (d.err) addLog("Robot: " + d.err, "e");
    else addLog("EVT " + JSON.stringify(d));
    return;
  }
  if (m.type === "log") addLog(m.text, m.text.startsWith("ERR") ? "e" : "");
}
function setPill(sel, cls, text) {
  const p = $(sel); p.classList.remove("ok", "warn", "bad"); p.classList.add(cls);
  p.querySelector(".t").textContent = text;
}
let info = null;
function showInfo(i) {
  if (i.strip && !i.strip[0] && !(info && info.strip)) addLog("LED strip: the new way to send the colours does not work, the old one is used", "e");
  info = i; $("#fwInfo").textContent = i.ver;
  $("#fwInfo").title = i.fw + (i.strip ? `\nLED strip: ${i.strip[0] ? "sent by DMA" : "old way"}, ${i.strip[1]} / ${i.strip[2]} ns high of ${i.strip[3]} ns` : "");
}
const chOf = k => (info && info.ch && info.ch[k]) || { left: 1, right: 2, piston: 4 }[k];

/* ---------------- repeating command streams (dead-man) ---------------- */
function stream(period = 100) {
  let c = null, busy = false, timer = null;
  async function tick() { if (!c || busy) return; busy = true; await send(c); busy = false; }
  return {
    set(next) { c = next; if (!timer) { tick(); timer = setInterval(tick, period); } },
    async stop(zero) { c = null; clearInterval(timer); timer = null; if (zero) await send(zero); },
    get active() { return !!timer; }
  };
}
function throttle(fn, ms) {
  let last = 0, t = null, args = null;
  return (...a) => {
    args = a; const now = Date.now();
    if (now - last >= ms) { last = now; fn(...args); }
    else { clearTimeout(t); t = setTimeout(() => { last = Date.now(); fn(...args); }, ms - (now - last)); }
  };
}

/* ---------------- drive ---------------- */
const driveS = stream(100);
let joy = { x: 0, y: 0 }, keyJoy = { x: 0, y: 0 }, maxSpd = 50, turnScale = 0.7, turnPct = 70;
const PAD_DEAD = 0.12;   // drags closer to the centre than this = stop
const TRACK_DEAD = 6;    // a track asked for less than this % stays still
function mix(x, y) {
  if (Math.hypot(x, y) < PAD_DEAD) return [0, 0];
  // Driving straight follows Max speed. Turning on the spot needs real torque on tracks,
  // so a pure left/right drag uses Turn power instead; in between it blends from
  // Turn power (pure turn) to Max speed x turn_scale (mostly straight, gentle curve).
  const k = Math.abs(y) / (Math.abs(x) + Math.abs(y));
  const turnGain = turnPct * (1 - k) + maxSpd * turnScale * k;
  let l = y * maxSpd + x * turnGain, r = y * maxSpd - x * turnGain;
  const m = Math.max(1, Math.abs(l) / 100, Math.abs(r) / 100);   // stay within +-100 %
  // The firmware lifts any non-zero track command to 40 % real (TRACK_MIN), so a few %
  // would jerk: below TRACK_DEAD the track stays still and the robot pivots on it.
  const q = v => (Math.abs(v) < TRACK_DEAD ? 0 : Math.round(v));
  return [q(l / m), q(r / m)];
}
function updateDrive(x, y) {
  const [l, r] = mix(x, y);
  showTracks(l, r);
  if (l === 0 && r === 0) { if (driveS.active || (x === 0 && y === 0)) driveS.stop("DRIVE 0 0"); }
  else driveS.set(`DRIVE ${l} ${r}`);
}
function showTracks(l, r) {
  for (const [id, v] of [["L", l], ["R", r]]) {
    const b = $("#bar" + id), h = Math.abs(v) / 2;
    b.style.height = h + "%"; b.style.top = v >= 0 ? (50 - h) + "%" : "50%";
    $("#txt" + id).textContent = v + "%";
  }
}
(() => {
  const pad = $("#pad"), knob = $("#knob");
  let id = null;
  function move(e) {
    const r = pad.getBoundingClientRect(), R = r.width / 2;
    let dx = (e.clientX - r.left - R) / (R * 0.8), dy = (e.clientY - r.top - R) / (R * 0.8);
    const d = Math.hypot(dx, dy); if (d > 1) { dx /= d; dy /= d; }
    knob.style.transform = `translate(${dx * R * 0.8}px,${dy * R * 0.8}px)`;
    joy = { x: +dx.toFixed(2), y: +(-dy).toFixed(2) };
    updateDrive(joy.x, joy.y);
  }
  pad.addEventListener("pointerdown", e => { id = e.pointerId; pad.setPointerCapture(id); pad.classList.add("active"); move(e); });
  pad.addEventListener("pointermove", e => { if (e.pointerId === id) move(e); });
  const end = e => { if (e.pointerId !== id) return; id = null; pad.classList.remove("active"); knob.style.transform = ""; joy = { x: 0, y: 0 }; updateDrive(0, 0); };
  pad.addEventListener("pointerup", end); pad.addEventListener("pointercancel", end);
})();
const keys = new Set();
function keyDrive() {
  const y = (keys.has("w") || keys.has("arrowup") ? 1 : 0) - (keys.has("s") || keys.has("arrowdown") ? 1 : 0);
  const x = (keys.has("d") || keys.has("arrowright") ? 1 : 0) - (keys.has("a") || keys.has("arrowleft") ? 1 : 0);
  updateDrive(x, y);
}
addEventListener("keydown", e => {
  if (["INPUT", "SELECT", "TEXTAREA"].includes(e.target.tagName)) return;
  const k = e.key.toLowerCase();
  if (k === " " || k === "escape") { e.preventDefault(); estop(); return; }
  if (["w", "a", "s", "d", "arrowup", "arrowdown", "arrowleft", "arrowright"].includes(k)) {
    e.preventDefault(); if (!keys.has(k)) { keys.add(k); keyDrive(); }
  }
});
addEventListener("keyup", e => { const k = e.key.toLowerCase(); if (keys.delete(k)) keyDrive(); });
$("#maxSpd").addEventListener("input", e => { maxSpd = +e.target.value; $("#maxSpdTxt").textContent = maxSpd + "%"; });
$("#turnPct").addEventListener("input", e => { turnPct = +e.target.value; $("#turnPctTxt").textContent = turnPct + "%"; });
$("#maxSpd").addEventListener("change", () => op("ui_set", { drive: { max_pct: maxSpd } }, true));
$("#turnPct").addEventListener("change", () => op("ui_set", { drive: { turn_pct: turnPct } }, true));

/* ---------------- piston ---------------- */
const pistonS = stream(100);
let pSpd = 100;
function holdBtn(el, onDown, onUp) {
  const down = e => { e.preventDefault(); el.setPointerCapture?.(e.pointerId); el.classList.add("on"); onDown(); };
  const up = () => { if (!el.classList.contains("on")) return; el.classList.remove("on"); onUp(); };
  el.addEventListener("pointerdown", down);
  el.addEventListener("pointerup", up); el.addEventListener("pointercancel", up); el.addEventListener("lostpointercapture", up);
  el.addEventListener("contextmenu", e => e.preventDefault());
}
holdBtn($("#pExt"), () => pistonS.set(`PISTON ${pSpd}`), () => pistonS.stop("PISTON 0"));
holdBtn($("#pRet"), () => pistonS.set(`PISTON ${-pSpd}`), () => pistonS.stop("PISTON 0"));
$("#pSpd").addEventListener("input", e => { pSpd = +e.target.value; $("#pSpdTxt").textContent = pSpd + "%"; });
$("#pSpd").addEventListener("change", () => op("ui_set", { piston: { pct: pSpd } }, true));

/* ---------------- raw Yahboom channels ---------------- */
(() => {
  const box = $("#rawRows");
  for (let ch = 1; ch <= 4; ch++) {
    const row = document.createElement("div"); row.className = "row";
    row.innerHTML = `<label>M${ch}</label><input type="range" min="-100" max="100" value="0" class="grow"><span class="num2" id="raw${ch}">0%</span>`;
    box.append(row);
    const s = stream(100), inp = holdable(row.querySelector("input"));
    inp.id = "rawIn" + ch;
    inp.addEventListener("input", () => s.set(`MOTOR ${ch} ${inp.value}`));
    const rel = () => { inp.value = 0; s.stop(`MOTOR ${ch} 0`); };
    inp.addEventListener("change", rel); inp.addEventListener("pointerup", rel); inp.addEventListener("touchend", rel);
  }
})();

/* ---------------- sliders follow the robot ----------------
   Every slider shows the robot's real value (telemetry) unless you are holding it, so moving it
   always starts from where the robot is. A servo that is off keeps its last angle (grey knob). */
const holding = new Set();
function holdable(inp) {
  const down = () => holding.add(inp);
  const up = () => setTimeout(() => holding.delete(inp), 400);   // let the last command arrive first
  inp.addEventListener("pointerdown", down); inp.addEventListener("touchstart", down, { passive: true });
  inp.addEventListener("keydown", down);
  for (const e of ["pointerup", "pointercancel", "touchend", "change", "blur"]) inp.addEventListener(e, up);
  return inp;
}
function setIfFree(inp, v) { if (inp && !holding.has(inp) && v !== undefined && v !== null) inp.value = v; }
let svLast = {}, lastTel = null;
try { svLast = JSON.parse(localStorage.getItem("htf_sv_last") || "{}"); } catch (e) { svLast = {}; }
function rememberSv(ch, a) {
  if (svLast[ch] === a) return;
  svLast[ch] = a;
  try { localStorage.setItem("htf_sv_last", JSON.stringify(svLast)); } catch (e) {}
}
function svNow(ch) { const a = lastTel?.sv?.[ch]; return a >= 0 ? a : svLast[ch]; }

/* ---------------- servos ---------------- */
const servoSend = {};
function servoSender(ch) {
  return servoSend[ch] ||= throttle(v => send(`SERVO ${ch} ${v}`), 60);
}
function buildServos(list) {
  const box = $("#servoRows"); box.innerHTML = "";
  for (const s of list) {
    const row = document.createElement("div"); row.className = "sv";
    row.innerHTML = `<div class="name">${esc(s.name)}<small>CH${s.ch}${s.note ? " · " + esc(s.note) : ""}</small></div>
      <div class="val" id="sv${s.ch}">off</div>
      <div class="ctl"><input type="range" min="${s.min}" max="${s.max}" value="${svNow(s.ch) ?? s.home}" class="grow${lastTel?.sv?.[s.ch] >= 0 ? "" : " off"}">
      <button class="sm" data-a="home">Home</button><button class="sm" data-a="relax">Relax</button></div>`;
    box.append(row);
    const inp = holdable(row.querySelector("input"));
    inp.addEventListener("input", () => {
      $("#sv" + s.ch).textContent = inp.value + "°"; inp.classList.remove("off");
      rememberSv(s.ch, +inp.value); servoSender(s.ch)(inp.value);
    });
    row.querySelector('[data-a=home]').onclick = () => { inp.value = s.home; inp.classList.remove("off"); rememberSv(s.ch, s.home); cmd(`SERVO ${s.ch} ${s.home}`, true); };
    row.querySelector('[data-a=relax]').onclick = () => cmd(`RELAX ${s.ch}`, true);
    inp.dataset.ch = s.ch;
  }
  const sel = $("#xCh"); sel.innerHTML = "";
  for (let i = 0; i < 16; i++) sel.add(new Option("CH" + i, i));
  sel.value = list.length < 16 ? list.length : 0;
  showAnyCh();
}
function showAnyCh() {                       // "Any channel": start from that channel's angle
  const ch = +$("#xCh").value, a = svNow(ch), on = lastTel?.sv?.[ch] >= 0;
  setIfFree($("#xVal"), a ?? 90);
  $("#xVal").classList.toggle("off", !on);
  $("#xTxt").textContent = (a ?? 90) + "°" + (on ? "" : " (off)");
}
$("#xCh").addEventListener("change", showAnyCh);
holdable($("#xVal")).addEventListener("input", e => {
  const ch = +$("#xCh").value; $("#xTxt").textContent = e.target.value + "°"; e.target.classList.remove("off");
  rememberSv(ch, +e.target.value); servoSender(ch)(e.target.value);
});
$("#relaxAll").onclick = () => cmd("RELAX ALL");

/* ---------------- LEDs ---------------- */
const MODES = ["off", "solid", "breathe", "rainbow", "chase", "police", "scanner"];
(() => {
  const box = $("#modes");
  for (const m of MODES) {
    const b = document.createElement("button"); b.className = "chip"; b.textContent = m; b.dataset.m = m;
    b.onclick = () => cmd("LEDMODE " + m, true);
    box.append(b);
  }
  const sw = $("#swatches");
  for (const c of ["#ff0000", "#ff5000", "#ffd000", "#00ff40", "#00c8ff", "#2040ff", "#c000ff", "#ffffff"]) {
    const b = document.createElement("button"); b.className = "sw"; b.style.background = c; b.title = c;
    b.onclick = () => { $("#ledColor").value = c; sendColor(c); };
    sw.append(b);
  }
})();
const sendColor = throttle(hex => {
  const n = parseInt(hex.slice(1), 16);
  send(`LED ${n >> 16 & 255} ${n >> 8 & 255} ${n & 255}`);
}, 80);
$("#ledColor").addEventListener("input", e => sendColor(e.target.value));
const sendBri = throttle(v => send("LEDBRI " + v), 80);
holdable($("#ledBri")).addEventListener("input", e => { $("#ledBriTxt").textContent = e.target.value; sendBri(e.target.value); });
$("#ledNSet").onclick = () => cmd("LEDN " + $("#ledN").value);

const SLEDS = [["RUN", "#2bd47d"], ["PI", "#4da3ff"], ["LINE", "#ffd000"], ["VICT", "#ffffff"], ["ERR", "#ff4d4f"], ["BAT", "#ff4d4f"]];
const sledMode = SLEDS.map(() => "A");
(() => {
  const box = $("#sleds");
  SLEDS.forEach(([n], i) => {
    const b = document.createElement("button");
    b.innerHTML = `<span class="lamp" id="lamp${i}"></span>${n}<span class="md" id="md${i}">auto</span>`;
    b.onclick = () => {
      sledMode[i] = { A: "1", 1: "0", 0: "A" }[sledMode[i]];
      $("#md" + i).textContent = { A: "auto", 1: "on", 0: "off" }[sledMode[i]];
      cmd(`SLED ${i} ${sledMode[i]}`, true);
    };
    box.append(b);
  });
})();
$("#bzHz").addEventListener("input", e => { $("#bzTxt").textContent = e.target.value + " Hz"; try { localStorage.setItem("htf_bz", e.target.value); } catch (x) {} });
try { const bz = localStorage.getItem("htf_bz"); if (bz) { $("#bzHz").value = bz; $("#bzTxt").textContent = bz + " Hz"; } } catch (x) {}
$("#bzBtn").onclick = () => cmd(`BEEP ${$("#bzHz").value} 200`, true);

/* ---------------- power / relays / misc ---------------- */
$("#armBtn").onclick = () => { const armed = tel && tel.rl[0] && tel.rl[1]; cmd(armed ? "ARM 0" : "ARM 1"); };
$("#r1").onclick = () => cmd(`RELAY 1 ${tel && tel.rl[0] ? 0 : 1}`);
$("#r2").onclick = () => cmd(`RELAY 2 ${tel && tel.rl[1] ? 0 : 1}`);
async function estop() {
  driveS.stop(); pistonS.stop();
  addLog("STOP pressed", "e");
  const r = await send("ESTOP");                 // the Pi repeats it until the STM32 says OK
  if (!r.ok) { banner("NO ANSWER", "press STOP on its screen or switch the power off"); addLog("STOP: the robot did not answer. Press STOP on its screen or switch the power off", "e"); }
}
$("#estop").onclick = estop;
$("#imuZero").onclick = () => cmd("IMUZERO");
document.addEventListener("visibilitychange", () => { if (document.hidden) { driveS.stop("DRIVE 0 0"); pistonS.stop("PISTON 0"); } });

/* ---------------- console ---------------- */
$("#scanBtn").onclick = async () => {
  $("#scanOut").innerHTML = '<div class="mu">scanning…</div>';
  const r = await cmd("SCAN");
  if (!r.ok) { $("#scanOut").innerHTML = ""; return; }
  const names = (cfg && cfg.i2c_names) || {};
  let html = "";
  for (const part of r.data.split(" ")) {
    const [bus, list] = part.split(":");
    if (!list) continue;
    if (list === "none" || list === "no_motor_power") { html += `<div><span>${bus}</span><span class="mu">${list === "none" ? "nothing found" : "skipped: motor relay off"}</span></div>`; continue; }
    for (const a of list.split(",")) html += `<div><span>${bus} ${a}</span><span class="mu">${esc(names[a] || names[a.toUpperCase().replace("0X", "0x")] || "?")}</span></div>`;
  }
  $("#scanOut").innerHTML = html;
};
$("#infoBtn").onclick = () => cmd("INFO");
$("#clearBtn").onclick = () => { $("#log").innerHTML = ""; $("#scanOut").innerHTML = ""; };
const sendTyped = () => { const v = $("#cmdIn").value.trim(); if (v) { cmd(v); $("#cmdIn").value = ""; } };
$("#cmdSend").onclick = sendTyped;
$("#cmdIn").addEventListener("keydown", e => { if (e.key === "Enter") sendTyped(); });
function addLog(text, cls = "") {
  const log = $("#log"), d = document.createElement("div");
  const t = new Date().toLocaleTimeString([], { hour12: false });
  d.innerHTML = `<span class="t">${t}</span> <span class="${cls}">${esc(text)}</span>`;
  log.append(d);
  while (log.children.length > 300) log.firstChild.remove();
  log.scrollTop = log.scrollHeight;
  if (cls === "e" || cls === "o" && !/^. (SERVO|RELAX|SCAN|INFO)/.test(text)) toast(text.replace(/^[✓✗] /, "").replace(/_/g, " "), cls);
}
function esc(s) { return String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }

/* ---------------- setup from config ---------------- */
function setup(c, sim) {
  cfg = c;
  $("#simBanner").hidden = !sim;
  maxSpd = c.drive?.max_pct ?? 50; turnScale = c.drive?.turn_scale ?? 0.7;
  $("#maxSpd").value = maxSpd; $("#maxSpdTxt").textContent = maxSpd + "%";
  turnPct = c.drive?.turn_pct ?? 70;
  $("#turnPct").value = turnPct; $("#turnPctTxt").textContent = turnPct + "%";
  pSpd = c.piston?.pct ?? 100; $("#pSpd").value = pSpd; $("#pSpdTxt").textContent = pSpd + "%";
  buildServos(c.servos || []);
  buildArm(); buildTuning(); buildLine();
  $("#simRow").hidden = !sim;
}

/* ---------------- telemetry ---------------- */
const V = mv => (mv / 1000).toFixed(2) + " V";
const A = ma => (ma / 1000).toFixed(2) + " A";
function render(t) {
  lastTel = t;
  tel = t;
  window.RobotFace?.feed(t);
  // battery + source
  const vb = t.vb;
  if (vb < 3000) setPill("#pBat", "warn", "no battery");
  else setPill("#pBat", vb > 11400 ? "ok" : vb > 10800 ? "warn" : "bad", (vb / 1000).toFixed(2) + " V");
  setPill("#pSrc", t.src === "buck" ? "ok" : "warn", "5 V: " + (t.src === "buck" ? "buck" : "USB-C"));
  $("#vBat").textContent = vb < 3000 ? "not connected" : V(vb);
  renderGame(t);
  $("#vSrc").textContent = t.src === "buck" ? "buck (J2)" : "USB-C (J39)";
  $("#vMot").textContent = t.mot.ok ? `${V(t.mot.mv)} · ${A(t.mot.ma)}` : "sensor missing";
  $("#vSrv").textContent = t.srv.ok ? `${V(t.srv.mv)} · ${A(t.srv.ma)}` : "sensor missing";
  $("#pAmp").textContent = t.mot.ok ? A(t.mot.ma) : "--";
  // relays
  const armed = t.rl[0] && t.rl[1];
  const ab = $("#armBtn"); ab.classList.toggle("on", !!(t.rl[0] || t.rl[1]));
  ab.textContent = armed ? "ARMED" : (t.rl[0] || t.rl[1]) ? "PART ARMED" : "ARM";
  for (const i of [0, 1]) { const b = $("#r" + (i + 1)); b.classList.toggle("on", !!t.rl[i]); b.textContent = `R${i + 1} ${t.rl[i] ? "on" : "off"}`; }
  // motors
  const yb = $("#ybState");
  yb.textContent = t.yb ? "online" : (t.rl[0] ? "no answer" : "motor relay off");
  yb.style.color = t.yb ? "var(--ok)" : "var(--mu)";
  for (let ch = 1; ch <= 4; ch++) $("#raw" + ch).textContent = t.out[ch - 1] + "%";
  $("#pOut").textContent = (t.out[chOf("piston") - 1] ?? 0) + "%";
  $("#encs").textContent = t.enc.join("  ");
  if (!driveS.active) showTracks(t.out[chOf("left") - 1], t.out[chOf("right") - 1]);
  // servos
  $("#pcaState").textContent = t.pca ? (t.srv.mv > 4000 ? "PCA9685 · powered" : "PCA9685 · no servo power") : "PCA9685 missing";
  $("#pcaState").style.color = t.pca ? (t.srv.mv > 4000 ? "var(--ok)" : "var(--warn)") : "var(--err)";
  (t.sv || []).forEach((a, ch) => { if (a >= 0) rememberSv(ch, a); });
  (cfg?.servos || []).forEach(s => {
    const a = t.sv[s.ch], el = $("#sv" + s.ch), inp = document.querySelector(`#servoRows input[data-ch="${s.ch}"]`);
    if (!inp || holding.has(inp)) return;
    if (el) el.textContent = a < 0 ? "off" : a + "°";
    setIfFree(inp, a >= 0 ? a : svLast[s.ch]);
    inp.classList.toggle("off", !(a >= 0));
  });
  if (!holding.has($("#xVal"))) showAnyCh();
  for (let ch = 1; ch <= 4; ch++) setIfFree($("#rawIn" + ch), t.out[ch - 1]);
  if (t.led && !holding.has($("#ledBri"))) { setIfFree($("#ledBri"), t.led.b); $("#ledBriTxt").textContent = t.led.b; }
  // leds
  document.querySelectorAll("#modes .chip").forEach(b => b.classList.toggle("sel", b.dataset.m === t.led.m));
  $("#ledMa").textContent = t.led.ma + " mA" + (t.led.mus ? ", with the music" : "");
  const pct = Math.min(100, t.led.ma / 25);
  hp("#ledMeter", pct, pct > 90 ? "am" : "cy");
  SLEDS.forEach(([, col], i) => { const on = (t.sled >> i) & 1; const l = $("#lamp" + i); l.style.background = on ? col : ""; l.style.boxShadow = on ? `0 0 8px ${col}` : ""; });
  // imu
  if (t.imu.ok) {
    const yaw = t.imu.yaw / 10;
    G.yaw = yaw;
    $("#yaw").textContent = yaw.toFixed(1) + "°";
    $("#pr").textContent = `${(t.imu.pit / 10).toFixed(1)}° / ${(t.imu.rol / 10).toFixed(1)}°`;
    $("#gz").textContent = (t.imu.gz / 10).toFixed(1) + " °/s";
  } else { $("#yaw").textContent = "IMU missing"; }
  // inputs
  $("#dips").innerHTML = t.dip.map((d, i) => `<span class="dip ${d ? "on" : ""}" title="SW${i + 1}"><i></i></span>`).join("");
  $("#btnA").classList.toggle("on", !!t.btn);
  $("#i2cErr").textContent = `${t.err.i2c1} / ${t.err.i2c2}`;
  $("#crcErr").textContent = t.err.crc + (t.err.bad || 0);
  $("#i2cFix").textContent = `${t.err.fix1 ?? 0} / ${t.err.fix2 ?? 0}`;
  const s = Math.floor(t.ms / 1000);
  $("#upTime").textContent = `up ${Math.floor(s / 60)} min ${s % 60} s`;
}

/* ---------------- camera ---------------- */
const VIEWS = [["overlay", "Detections"], ["raw", "Raw"], ["depth", "Depth"], ["edges", "Edges"]];
const LOCK_MODES = [["aim", "Aim"], ["approach", "Approach"], ["collect", "Collect"]];
let camView = "overlay", showAll = false, lockMode = "collect", camSize = [640, 480], lastVision = null;
(() => {
  const v = $("#views");
  for (const [k, n] of VIEWS) {
    const b = document.createElement("button"); b.className = "chip"; b.textContent = n; b.dataset.v = k;
    b.onclick = () => { camView = k; camReload(); };
    v.append(b);
  }
  const lm = $("#lockModes");
  for (const [k, n] of LOCK_MODES) {
    const b = document.createElement("button"); b.className = "chip"; b.textContent = n; b.dataset.m = k;
    b.title = { aim: "only turn to face the ball", approach: "drive to the pickup spot and stop", collect: "drive there and pick it up" }[k];
    b.onclick = () => { lockMode = k; markChips(); };
    lm.append(b);
  }
  markChips();
})();
function markChips() {
  document.querySelectorAll("#views .chip").forEach(b => b.classList.toggle("sel", b.dataset.v === camView));
  document.querySelectorAll("#lockModes .chip").forEach(b => b.classList.toggle("sel", b.dataset.m === lockMode));
  $("#showAll").classList.toggle("on", showAll);
}
function camReload() {
  markChips();
  const img = $("#camImg");
  if (!camVisible()) { img.removeAttribute("src"); img.hidden = true; return; }
  img.src = `/cam.mjpg?view=${camView}&all=${showAll ? 1 : 0}&t=${Date.now()}`;
}
function camConnect(cam) {
  if (cam && cam.size) camSize = cam.size;
  camReload();
}
$("#camImg").addEventListener("load", () => { $("#camMsg").hidden = true; $("#camImg").hidden = false; });
$("#camImg").addEventListener("error", () => { $("#camMsg").hidden = false; setTimeout(camReload, 3000); });
$("#showAll").onclick = () => { showAll = !showAll; camReload(); };
$("#snapBtn").onclick = async () => {
  const r = await op("snapshot");
  if (r.ok) addLog("saved on the Pi: " + r.data.replace("/snapshots/", "snapshots/").replace("_overlay.jpg", "_*"), "o");
  if (r.ok) window.open(r.data, "_blank");
};
let recTimer = null, recT0 = 0;
function recUi(on) {
  const b = $("#recBtn");
  b.classList.toggle("on", on);
  clearInterval(recTimer);
  if (on) {
    recT0 = Date.now();
    const tick = () => {
      const s = Math.round((Date.now() - recT0) / 1000);
      b.textContent = `● REC ${s} s`;
      if (s >= 60) { recUi(false); addLog("recording finished (60 s)", "o"); }
    };
    tick(); recTimer = setInterval(tick, 500);
  } else b.textContent = "Record";
}
$("#recBtn").onclick = async () => {
  const on = !$("#recBtn").classList.contains("on");
  const r = await op("record", { on });
  if (r.ok) recUi(on); else recUi(false);
};
$("#camWrap").addEventListener("click", e => {
  const img = $("#camImg"), r = img.getBoundingClientRect();
  // the picture is letter-boxed (object-fit: contain): find its real area
  const ar = camSize[0] / camSize[1], w = Math.min(r.width, r.height * ar), h = w / ar;
  const x = (e.clientX - r.left - (r.width - w) / 2) / w, y = (e.clientY - r.top - (r.height - h) / 2) / h;
  if (x < 0 || x > 1 || y < 0 || y > 1) return;
  op("lock", { at: [x, y], mode: lockMode });
});
$("#abortBtn").onclick = () => op("abort");
$("#simSpread").onclick = () => op("sim_reset", { scenario: "spread" });
$("#simPickup").onclick = () => op("sim_reset", { scenario: "pickup" });

const BALL_CSS = { silver: "#d8dde3", black: "#111", grey: "#888", red: "#e33", orange: "#f80", yellow: "#fd2", green: "#3c3", cyan: "#3dd", blue: "#36f", purple: "#c4c" };
function renderVision(m) {
  lastVision = m;
  const c = m.cam || {};
  if (c.size) camSize = c.size;
  const st = $("#camState");
  st.textContent = c.ok ? `${c.fps ?? "--"} fps · ${c.info?.api || ""}` : (c.status || "no camera");
  st.style.color = c.ok ? "var(--ok)" : "var(--warn)";
  $("#camMsg").hidden = !!c.ok; G.cam = c; boot("cam", !!c.ok); if (!!c.ok !== G.camOk) { G.camOk = !!c.ok; mods(); }
  $("#camWrap").classList.toggle("locked", !!m.collect?.locked);
  if (!c.ok) $("#camMsg").textContent = c.status || "no camera";
  $("#visTime").textContent = c.proc_ms != null ? `${c.proc_ms} ms / frame` : "";
  // collector
  const k = m.collect || {};
  const sEl = $("#colSt");
  sEl.textContent = k.state || "idle";
  sEl.className = "st " + ({ done: "done", failed: "failed", idle: "" }[k.state] ?? "run");
  const cm = k.msg || (k.locked ? `locked #${k.locked}` : "Nothing locked.");
  $("#colMsg").textContent = cm; $("#colMsg").title = cm;       // full text on hover, one line on the page
  const ce = k.err ? `u ${k.err.u >= 0 ? "+" : ""}${k.err.u}${k.err.mm != null ? ` · ${k.err.mm} mm` : ""}${k.err.turn_pct ? ` · turn ${k.err.turn_pct}% · creep ${k.err.fwd_pct}%` : ""}` : "";
  $("#colErr").textContent = ce; $("#colErr").title = ce;
  const busy = !["idle", "done", "failed"].includes(k.state);
  if (G.col !== undefined && G.col !== k.state) { if (k.state === "done") banner("Ball collected", k.msg, "good"); else if (k.state === "failed") banner("Not collected", k.msg); }
  G.col = k.state; railLive("rescue", busy);
  $("#abortBtn").style.visibility = busy || k.locked ? "visible" : "hidden";
  // targets (update in place so the Lock buttons stay clickable)
  const box = $("#tgts");
  const list = m.targets || [];
  const ids = new Set(list.map(t => t.id));
  for (const el of [...box.children]) if (!ids.has(+el.dataset.id)) el.remove();
  let empty = box.querySelector(".empty");
  if (!list.length && !empty) { box.innerHTML = '<div class="hint empty" style="margin:0">No balls in view.</div>'; }
  if (list.length && empty) empty.remove();
  list.forEach((t, i) => {
    let d = box.querySelector(`.tgt[data-id="${t.id}"]`);
    if (!d) {
      d = document.createElement("div"); d.className = "tgt"; d.dataset.id = t.id;
      d.innerHTML = `<span class="ball"></span><b>#${t.id}</b><span class="meta"></span><button class="sm ign" title="Not a ball (e.g. the robot's own claw): never detect anything in this spot again">Ignore</button><button class="sm lk">Lock</button>`;
      d.querySelector(".lk").onclick = () => op("lock", { target: t.id, mode: lockMode });
      d.querySelector(".ign").onclick = () => op("ignore_add", { target: t.id });
    }
    if (box.children[i] !== d) box.insertBefore(d, box.children[i] || null);
    const dist = t.dist != null ? (t.dist / 10).toFixed(0) + " cm" + (t.depth ? "" : "~") : "--";
    d.classList.toggle("lk", k.locked === t.id);
    d.querySelector(".ball").style.background = BALL_CSS[t.color] || "#666";
    d.querySelector(".meta").textContent = `${t.color} · ${dist}${t.diam ? " · Ø" + t.diam + " mm" : ""} · ${t.src || ""} · edge ${t.cover}`;
    d.querySelector(".lk").textContent = k.locked === t.id ? "Locked" : "Lock";
  });
  if (m.sim) $("#simInfo").textContent = `${m.sim.balls} balls on the floor · ${m.sim.carried} picked up`;
}

/* ---------------- slot machine + party ---------------- */
const SYMS = [{ k: "7", seven: true }, { k: "🔔" }, { k: "⚡" }, { k: "🎵" }, { k: "👁️" }, { k: "💰" }];
const MOODS = ["Chill", "Disco", "Rave", "Fire", "Ocean", "Love", "Rainbow", "Police", "Mix"];
/*SONGS-BEGIN*/const SONGS = [["Jingle Bells",[[659,316],[659,316],[659,632],[659,316],[659,316],[659,632],[659,316],[784,316],[523,474],[587,158],[659,1263],[698,316],[698,316],[698,474],[698,158],[698,316],[659,316],[659,316],[659,158],[659,158],[659,316],[587,316],[587,316],[659,316],[587,632],[784,632],[659,316],[659,316],[659,632],[659,316],[659,316],[659,632],[659,316],[784,316],[523,474],[587,158],[659,1263],[698,316],[698,316],[698,474],[698,158],[698,316],[659,316],[659,316],[659,158],[659,158],[784,316],[784,316],[698,316],[587,316],[523,1263],[0,600]]],
["Merry Christmas",[[587,375],[784,375],[784,188],[880,188],[784,188],[740,188],[659,375],[523,375],[659,375],[880,375],[880,188],[988,188],[880,188],[784,188],[740,375],[587,375],[587,375],[988,375],[988,188],[1047,188],[988,188],[880,188],[784,375],[659,375],[587,188],[587,188],[659,375],[880,375],[740,375],[784,1125],[0,600]]],
["Deck the Halls",[[784,600],[698,200],[659,400],[587,400],[523,400],[587,400],[659,400],[523,400],[587,200],[659,200],[698,200],[587,200],[659,600],[587,200],[523,400],[494,400],[523,800],[784,600],[698,200],[659,400],[587,400],[523,400],[587,400],[659,400],[523,400],[587,200],[659,200],[698,200],[587,200],[659,600],[587,200],[523,400],[494,400],[523,800],[587,600],[659,200],[698,400],[587,400],[659,600],[698,200],[784,400],[587,400],[659,200],[740,200],[784,400],[880,200],[988,200],[1047,400],[988,400],[880,400],[784,800],[784,600],[698,200],[659,400],[587,400],[523,400],[587,400],[659,400],[523,400],[880,200],[880,200],[880,200],[880,200],[784,600],[698,200],[659,400],[587,400],[523,800],[0,600]]],
["Silent Night",[[784,818],[880,273],[784,545],[659,1636],[784,818],[880,273],[784,545],[659,1636],[1175,1091],[1175,545],[988,1636],[1047,1091],[1047,545],[784,1636],[880,1091],[880,545],[1047,818],[988,273],[880,545],[784,818],[880,273],[784,545],[659,1636],[880,1091],[880,545],[1047,818],[988,273],[880,545],[784,818],[880,273],[784,545],[659,1636],[1175,1091],[1175,545],[1397,818],[1175,273],[988,545],[1047,1636],[1319,1636],[1047,818],[784,273],[659,545],[784,818],[698,273],[587,545],[523,3273],[0,600]]],
["Tetris",[[1319,400],[988,200],[1047,200],[1175,400],[1047,200],[988,200],[880,400],[880,200],[1047,200],[1319,400],[1175,200],[1047,200],[988,600],[1047,200],[1175,400],[1319,400],[1047,400],[880,400],[880,800],[0,200],[1175,400],[1397,200],[1760,400],[1568,200],[1397,200],[1319,600],[1047,200],[1319,400],[1175,200],[1047,200],[988,400],[988,200],[1047,200],[1175,400],[1319,400],[1047,400],[880,400],[880,800],[0,600]]],
["Mountain King",[[880,176],[988,176],[1047,176],[1175,176],[1319,176],[1047,176],[1319,353],[1245,176],[988,176],[1245,353],[1175,176],[932,176],[1175,353],[880,176],[988,176],[1047,176],[1175,176],[1319,176],[1047,176],[1319,176],[1760,176],[1568,176],[1319,176],[1047,176],[1319,176],[1568,706],[880,176],[988,176],[1047,176],[1175,176],[1319,176],[1047,176],[1319,353],[1245,176],[988,176],[1245,353],[1175,176],[932,176],[1175,353],[880,176],[988,176],[1047,176],[1175,176],[1319,176],[1047,176],[1319,176],[1760,176],[1568,176],[1319,176],[1047,176],[1319,176],[1760,706],[0,600]]],
["Toccata",[[1760,150],[1568,150],[1760,1500],[0,300],[1568,150],[1397,150],[1319,150],[1175,150],[1109,600],[1175,1200],[0,600],[880,150],[784,150],[880,1500],[0,300],[659,300],[698,300],[554,300],[587,1200],[0,600],[440,150],[392,150],[440,1500],[0,300],[392,150],[349,150],[330,150],[294,150],[277,600],[294,1800],[0,600]]],
["Ode to Joy",[[659,462],[659,462],[698,462],[784,462],[784,462],[698,462],[659,462],[587,462],[523,462],[523,462],[587,462],[659,462],[659,692],[587,231],[587,923],[659,462],[659,462],[698,462],[784,462],[784,462],[698,462],[659,462],[587,462],[523,462],[523,462],[587,462],[659,462],[587,692],[523,231],[523,923],[0,600]]],
["Fur Elise",[[1319,214],[1245,214],[1319,214],[1245,214],[1319,214],[988,214],[1175,214],[1047,214],[880,429],[0,214],[523,214],[659,214],[880,214],[988,429],[0,214],[659,214],[831,214],[988,214],[1047,429],[0,214],[659,214],[1319,214],[1245,214],[1319,214],[1245,214],[1319,214],[988,214],[1175,214],[1047,214],[880,429],[0,214],[523,214],[659,214],[880,214],[988,429],[0,214],[659,214],[1047,214],[988,214],[880,857],[0,600]]],
["Can-can",[[523,353],[587,176],[698,176],[659,176],[587,176],[784,353],[784,353],[784,176],[880,176],[659,176],[698,176],[587,353],[587,353],[587,176],[698,176],[659,176],[587,176],[523,176],[1047,176],[988,176],[880,176],[784,176],[698,176],[659,176],[587,176],[523,353],[587,176],[698,176],[659,176],[587,176],[784,353],[784,353],[784,176],[880,176],[659,176],[698,176],[587,353],[587,353],[587,176],[698,176],[659,176],[587,176],[523,176],[784,176],[587,176],[659,176],[523,706],[0,600]]],
["Entertainer",[[587,273],[622,273],[659,273],[1047,545],[659,273],[1047,545],[659,273],[1047,1364],[1047,273],[1175,273],[1245,273],[1319,273],[1047,273],[1175,273],[1319,545],[988,273],[1175,545],[1047,1091],[587,273],[622,273],[659,273],[1047,545],[659,273],[1047,545],[659,273],[1047,1364],[880,273],[784,273],[740,273],[880,273],[1047,273],[1319,545],[1175,273],[1047,273],[880,273],[1175,1091],[0,600]]],
["Turkish March",[[988,125],[880,125],[831,125],[880,125],[1047,500],[1175,125],[1047,125],[988,125],[1047,125],[1319,500],[1397,125],[1319,125],[1245,125],[1319,125],[1976,125],[1760,125],[1661,125],[1760,125],[1976,125],[1760,125],[1661,125],[1760,125],[2093,1000],[0,600]]],
["Nachtmusik",[[784,462],[0,231],[587,231],[784,462],[0,231],[587,231],[784,231],[587,231],[784,231],[988,231],[1175,923],[1047,462],[0,231],[880,231],[1047,462],[0,231],[880,231],[1047,231],[880,231],[740,231],[880,231],[587,923],[0,600]]],
["Happy Birthday",[[784,375],[784,125],[880,500],[784,500],[1047,500],[988,1000],[784,375],[784,125],[880,500],[784,500],[1175,500],[1047,1000],[784,375],[784,125],[1568,500],[1319,500],[1047,500],[988,500],[880,1000],[1397,375],[1397,125],[1319,500],[1047,500],[1175,500],[1047,1000],[0,600]]],
["Twinkle",[[523,462],[523,462],[784,462],[784,462],[880,462],[880,462],[784,923],[698,462],[698,462],[659,462],[659,462],[587,462],[587,462],[523,923],[784,462],[784,462],[698,462],[698,462],[659,462],[659,462],[587,923],[784,462],[784,462],[698,462],[698,462],[659,462],[659,462],[587,923],[523,462],[523,462],[784,462],[784,462],[880,462],[880,462],[784,923],[698,462],[698,462],[659,462],[659,462],[587,462],[587,462],[523,923],[0,600]]],
["La Cucaracha",[[523,167],[523,167],[523,167],[698,333],[880,500],[0,167],[523,167],[523,167],[523,167],[698,333],[880,500],[0,333],[698,167],[698,167],[659,167],[659,167],[587,167],[587,167],[523,667],[0,333],[523,167],[523,167],[523,167],[659,333],[784,500],[0,167],[523,167],[523,167],[523,167],[659,333],[784,500],[0,333],[1047,167],[1175,167],[1047,167],[932,167],[880,167],[784,167],[698,667],[0,600]]],
["Charge",[[784,132],[1047,132],[1319,136],[1568,300],[1319,100],[1568,800]]],
["Funeral",[[932,600],[932,450],[932,150],[932,600],[1109,450],[1047,150],[1047,450],[932,150],[932,450],[880,150],[932,1200]]]];/*SONGS-END*/
const slot = { win: 30, spins: 2, pow: 55, sound: true, busy: false, mood: null, song: 0 };
try { Object.assign(slot, JSON.parse(localStorage.getItem("htf_slot") || "{}")); } catch (e) {}
slot.busy = false;
function slotSave() { try { localStorage.setItem("htf_slot", JSON.stringify({ win: slot.win, spins: slot.spins, pow: slot.pow, sound: slot.sound, song: slot.song })); } catch (e) {} }
const CELL = 78;
function symEl(i) { const d = document.createElement("div"); d.className = "sym" + (SYMS[i].seven ? " seven" : ""); d.textContent = SYMS[i].k; return d; }
function reelSet(strip, idx) { strip.style.transition = "none"; strip.style.transform = "translateY(0)"; strip.replaceChildren(symEl(idx)); }
let audio = null, pageOut = null, robotAudio = null;
let songOsc = [];
/* every sound of the page goes through this volume (Music tab) */
function soundOut() {
  audio = audio || new (window.AudioContext || window.webkitAudioContext)();
  if (!pageOut) { pageOut = audio.createGain(); let v = 80; try { v = +(localStorage.getItem("htf_vol") ?? 80); } catch (e) {} pageOut.gain.value = (v / 80) ** 1.6; pageOut.connect(audio.destination); }
  return pageOut;
}
function tone(f, t0, dur, type = "square", vol = 0.06, keep = false) {
  if (!slot.sound) return;
  try {
    const out = soundOut();
    const o = audio.createOscillator(), g = audio.createGain(), t = audio.currentTime + t0;
    o.type = type; o.frequency.setValueAtTime(f, t);
    g.gain.setValueAtTime(vol, t); g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    o.connect(g).connect(out); o.start(t); o.stop(t + dur + 0.02);
    if (keep) songOsc.push(o);
  } catch (e) {}
}
/* a song from SONGS ([name, [[hz, ms], ...]]) in the browser; returns its length in s */
function playSong(i, t0 = 0, maxS = 20) {
  const s = SONGS[i]; if (!s) return 0;
  let t = t0;
  for (const [hz, ms] of s[1]) {
    if (t - t0 > maxS) break;
    if (hz) tone(hz, t, Math.max(0.03, ms / 1000 - 0.012), "square", 0.045, true);
    t += ms / 1000;
  }
  return t - t0;
}
function stopSongs() { songOsc.forEach(o => { try { o.stop(); } catch (e) {} }); songOsc = []; }
const SONG_N = SONGS.length - 2, CHARGE_I = SONGS.length - 2, FUNERAL_I = SONGS.length - 1;
function confetti(n) {
  const box = document.createElement("div"); box.className = "confetti";
  const cols = ["#ff5a2e", "#ffd77a", "#2bd47d", "#4da3ff", "#ff4dc4", "#fff"];
  for (let i = 0; i < n; i++) {
    const c = document.createElement("i");
    c.style.left = Math.random() * 100 + "%";
    c.style.background = cols[i % cols.length];
    c.style.setProperty("--dx", (Math.random() * 120 - 60) + "px");
    c.style.setProperty("--rot", (Math.random() * 900 - 450) + "deg");
    c.style.animationDuration = (1.6 + Math.random() * 1.6) + "s";
    c.style.animationDelay = (Math.random() * 0.5) + "s";
    box.appendChild(c);
  }
  $(".slotcard").appendChild(box);
  setTimeout(() => box.remove(), 4000);
}
function slotOutcome() {
  // decided first, the reels are then made to land on it
  if (Math.random() * 100 < slot.win) {
    const s = Math.random() < 1 / 6 ? 0 : 1 + Math.floor(Math.random() * (SYMS.length - 1));
    return { reels: [s, s, s], win: true, mega: s === 0 };
  }
  let r;
  do {
    r = [0, 1, 2].map(() => Math.floor(Math.random() * SYMS.length));
    if (Math.random() < 0.45) { r[1] = r[0]; }                     // "so close!"
  } while (r[0] === r[1] && r[1] === r[2]);
  return { reels: r, win: false, close: r[0] === r[1] || r[1] === r[2] || r[0] === r[2] };
}
async function slotSpin() {
  if (slot.busy || window.SlotChips?.in() === false) return;     // casino.js: the pull may cost chips
  slot.busy = true;
  $("#spinBtn").disabled = true;
  const cab = $("#cab"), res = $("#slotRes");
  cab.classList.remove("won"); cab.classList.add("spinning");
  res.className = "slotres"; res.textContent = "Spinning…";
  const lever = $("#lever"); lever.classList.add("pulled"); setTimeout(() => lever.classList.remove("pulled"), 350);
  tone(180, 0, 0.12, "sawtooth", 0.05);
  const out = slotOutcome();
  const strips = [...document.querySelectorAll(".reel .strip")];
  const ends = strips.map((strip, i) => new Promise(done => {
    const cur = SYMS.findIndex(x => x.k === strip.lastChild?.textContent);
    const n = 18 + i * 7;                                   // later reels spin longer
    const cells = [cur < 0 ? 0 : cur];
    for (let k = 1; k < n; k++) cells.push(Math.floor(Math.random() * SYMS.length));
    cells.push(out.reels[i]);
    strip.style.transition = "none"; strip.style.transform = "translateY(0)";
    strip.replaceChildren(...cells.map(symEl));
    void strip.offsetHeight;                                // start from the top
    const dur = 1.3 + i * 0.55;
    strip.style.transition = `transform ${dur}s cubic-bezier(.12,.62,.18,1.02)`;
    strip.style.transform = `translateY(${-(cells.length - 1) * CELL}px)`;
    for (let k = 0; k < 10; k++) tone(900 + 80 * i, dur * k / 10 * 0.8, 0.02, "square", 0.025);
    setTimeout(() => { tone(140, 0, 0.09, "triangle", 0.12); reelSet(strip, out.reels[i]); done(); }, dur * 1000 + 30);
  }));
  await Promise.all(ends);
  cab.classList.remove("spinning");
  if (out.win) {
    cab.classList.add("won");
    res.className = "slotres " + (out.mega ? "mega" : "win");
    res.textContent = (out.mega ? "MEGA JACKPOT! 777" : "JACKPOT!") + (window.SlotChips?.out(out) || "");
    stopSongs();
    const d = playSong(CHARGE_I);
    playSong(slot.song, d + 0.05, 16);
    confetti(out.mega ? 110 : 70);
    const spins = Math.min(6, slot.spins + (out.mega ? 1 : 0));
    const r = await cmd(`JACKPOT ${spins} ${slot.pow} ${slot.song}`);
    if (r.ok && /NOT_ARMED/.test(r.data || "")) res.textContent += "  (ARM for the 360s)";
  } else {
    res.textContent = (out.close ? "So close!" : "Try again") + (window.SlotChips?.out(out) || "");
    stopSongs();
    playSong(FUNERAL_I, 0, 3);
  }
  slot.busy = false;
  $("#spinBtn").disabled = false;
}
function slotSetup() {
  const b = $("#bulbs"); for (let i = 0; i < 14; i++) b.appendChild(document.createElement("i"));
  document.querySelectorAll(".reel .strip").forEach((st, i) => reelSet(st, [0, 1, 0][i]));
  const bindR = (id, key, fmt) => {
    const el = $(id); el.value = slot[key];
    const show = () => { $(id + "Txt").textContent = fmt(slot[key]); $("#slotOdds").textContent = `win ${slot.win}%`; };
    el.addEventListener("input", () => { slot[key] = +el.value; show(); slotSave(); });
    show();
  };
  bindR("#slWin", "win", v => v + "%");
  bindR("#slSpins", "spins", v => v + "×");
  bindR("#slPow", "pow", v => v + "%");
  const snd = $("#slSound");
  const showSnd = () => { snd.classList.toggle("on", slot.sound); snd.textContent = slot.sound ? "on" : "off"; };
  snd.onclick = () => { slot.sound = !slot.sound; showSnd(); slotSave(); }; showSnd();
  $("#spinBtn").onclick = slotSpin;
  $("#lever").onclick = slotSpin;
  const mb = $("#moods");
  for (const m of MOODS) {
    const c = document.createElement("span"); c.className = "chip"; c.textContent = m;
    c.onclick = async () => {
      const r = await cmd("PARTY " + m.toUpperCase());
      if (r.ok) { slot.mood = m; mb.querySelectorAll(".chip").forEach(x => x.classList.toggle("sel", x.textContent === m)); }
    };
    mb.appendChild(c);
  }
  const ss = $("#songSel"), ws = $("#slSong");
  ss.add(new Option("auto (each mood its own)", "-1"));
  for (let i = 0; i < SONG_N; i++) { ss.add(new Option(SONGS[i][0], i)); ws.add(new Option(SONGS[i][0], i)); }
  ws.value = slot.song;
  ws.onchange = () => { slot.song = +ws.value; slotSave(); };
  ss.onchange = () => cmd(ss.value === "-1" ? "SONG AUTO" : "SONG " + ss.value, true);
  $("#songHear").onclick = () => {
    stopSongs();
    const k = +ss.value;
    playSong(k >= 0 ? k : slot.song, 0, 30);
  };
  $("#partyOff").onclick = $("#partyStop").onclick = async () => {
    stopSongs();
    await cmd("STOP", true); await cmd("PARTY OFF", true);
    slot.mood = null; mb.querySelectorAll(".chip").forEach(x => x.classList.remove("sel"));
    $("#cab").classList.remove("won"); $("#slotRes").className = "slotres"; $("#slotRes").textContent = "Pull the lever!";
  };
}
slotSetup();

/* ---------------- arm & collect ---------------- */
const POSE_NAMES = { shoulder_pick: "Shoulder down (pick)", shoulder_carry: "Shoulder up (carry)", claw_open: "Claw open",
  claw_closed: "Claw closed", cam_collect: "Camera tilt for collecting", cam_line: "Camera tilt for line following",
  arm_line: "Arm + claws for line following" };
function buildArm() {
  if (!cfg) return;
  const box = $("#poses"); box.innerHTML = "";
  const poses = cfg.poses || {};
  let missing = 0;
  for (const [name, p] of Object.entries(poses)) {
    if (!p.taught && !["cam_collect", "cam_line", "arm_line"].includes(name)) missing++;
    const d = document.createElement("div"); d.className = "pose";
    const vals = Object.entries(p.servos || {}).map(([k, v]) => `${k} ${v}°`).join(" · ");
    d.innerHTML = `<span class="pn">${esc(POSE_NAMES[name] || name)} <span class="badge ${p.taught ? "ok" : "no"}">${p.taught ? "saved" : "not set"}</span></span>
      <span class="pv">${esc(vals)}</span>
      <span class="pb"><button class="sm" data-a="go">Go</button><button class="sm" data-a="save">Save</button></span>`;
    d.querySelector('[data-a=go]').onclick = () => op("pose_go", { name }, true);
    d.querySelector('[data-a=save]').onclick = () => op("pose_save", { name });
    box.append(d);
  }
  const pk = cfg.collect?.pickup;
  $("#pickTxt").textContent = pk ? `u ${pk.u.toFixed(2)} · v ${pk.v.toFixed(2)} · ${pk.dist_mm != null ? (pk.dist_mm / 10).toFixed(0) + " cm" : "no depth"}` : "not taught";
  $("#pickTxt").style.color = pk ? "" : "var(--warn)";
  const ready = !missing && pk;
  $("#armReady").textContent = ready ? "ready to collect" : `${missing ? missing + " pose(s)" : ""}${missing && !pk ? " + " : ""}${pk ? "" : "pickup spot"} to set`;
  $("#armReady").style.color = ready ? "var(--ok)" : "var(--warn)";
  if (document.activeElement !== $("#seqTxt")) $("#seqTxt").value = JSON.stringify(cfg.collect?.sequence || [], null, 1);
  const cs = $("#colSet"); cs.innerHTML = "";
  for (const [key, label] of [["pulse_turn_pct", "Turn pulse power %"], ["pulse_fwd_pct", "Creep pulse power %"],
                              ["pulse_pct_max", "Max pulse power %"], ["pulse_max_ms", "Longest pulse ms"],
                              ["max_fwd", "Max forward %"], ["max_turn", "Max steer %"], ["tol_side_mm", "Side tolerance mm"],
                              ["tol_mm", "Distance tol. mm"], ["near_mm", "Pulse mode below mm"], ["pulse_min_ms", "Probe pulse ms"],
                              ["settle_ms", "Settle ms"], ["timeout_s", "Timeout s"]]) {
    const r = document.createElement("div"); r.className = "row";
    r.innerHTML = `<label>${label}</label><input type="number" class="num" data-k="${key}" value="${cfg.collect?.[key] ?? ""}" step="any">`;
    cs.append(r);
  }
}
$("#teachPick").onclick = () => op("teach_pickup");
$("#clearPick").onclick = () => op("clear_pickup");
$("#grabTest").onclick = () => op("grab_test");
$("#seqSave").onclick = () => {
  let seq;
  try { seq = JSON.parse($("#seqTxt").value); } catch (e) { addLog("✗ sequence is not valid JSON: " + e.message, "e"); return; }
  op("seq_save", { sequence: seq });
};
$("#colSave").onclick = () => {
  const params = {};
  document.querySelectorAll("#colSet input").forEach(i => { if (i.value !== "") params[i.dataset.k] = +i.value; });
  op("collect_set", { params });
};

/* ---------------- detection tuning ---------------- */
const TUNE = [
  ["min_cover", "Outline needed", 0.1, 0.9, 0.05], ["min_cover_3d", "…if 3D confirms", 0.05, 0.9, 0.05],
  ["edge_grad", "Edge strength", 8, 120, 2], ["alt_quality", "Circle quality (alt)", 0.5, 0.95, 0.01],
  ["grad_votes", "Circle votes (grad)", 10, 60, 1], ["canny", "Canny", 40, 300, 5],
  ["min_diam_mm", "Min Ø mm", 10, 100, 1], ["max_diam_mm", "Max Ø mm", 30, 250, 5],
  ["min_pop_mm", "Sticks up ≥ mm", 4, 40, 1], ["max_float_mm", "Max above floor mm", 10, 120, 5],
  ["nominal_diam_mm", "Ball Ø if no depth", 20, 120, 1],
  ["min_r_px", "Min radius px", 3, 40, 1], ["max_r_px", "Max radius px", 40, 240, 5], ["confirm", "Frames to confirm", 1, 10, 1],
];
const sendTune = throttle(params => op("vision_set", { params }, true), 120);
function buildTuning() {
  if (!cfg) return;
  const v = cfg.vision || {};
  $("#vMethod").value = v.method || "both";
  $("#vBlobs").classList.toggle("on", !!v.depth_blobs);
  $("#vNeed3d").classList.toggle("on", !!v.need_3d);
  $("#vFloor").classList.toggle("on", !!v.on_floor);
  $("#vColor").classList.toggle("on", !!v.color_pass);
  $("#ignN").textContent = (v.ignore || []).length ? `${v.ignore.length} ignored` : "";
  const box = $("#vSliders");
  if (box.childElementCount) {            // just refresh values
    for (const [k] of TUNE) { const i = box.querySelector(`[data-k=${k}]`); if (i && document.activeElement !== i) { i.value = v[k]; i.nextElementSibling.textContent = v[k]; } }
    return;
  }
  for (const [k, label, mn, mx, st] of TUNE) {
    const r = document.createElement("div"); r.className = "row";
    r.innerHTML = `<label>${label}</label><input type="range" class="grow" min="${mn}" max="${mx}" step="${st}" value="${v[k]}" data-k="${k}"><span class="num2">${v[k]}</span>`;
    const i = r.querySelector("input");
    i.addEventListener("input", () => { i.nextElementSibling.textContent = i.value; cfg.vision[k] = +i.value; sendTune({ [k]: +i.value }); });
    box.append(r);
  }
}
$("#vMethod").onchange = e => { cfg.vision.method = e.target.value; op("vision_set", { params: { method: e.target.value } }, true); };
$("#vBlobs").onclick = () => { cfg.vision.depth_blobs = !cfg.vision.depth_blobs; buildTuning(); op("vision_set", { params: { depth_blobs: cfg.vision.depth_blobs } }, true); };
$("#vNeed3d").onclick = () => { cfg.vision.need_3d = !cfg.vision.need_3d; buildTuning(); op("vision_set", { params: { need_3d: cfg.vision.need_3d } }, true); };
for (const [id, key] of [["#vFloor", "on_floor"], ["#vColor", "color_pass"]])
  $(id).onclick = () => { cfg.vision[key] = !cfg.vision[key]; buildTuning(); op("vision_set", { params: { [key]: cfg.vision[key] } }, true); };
$("#ignClear").onclick = () => op("ignore_clear");
$("#visSave").onclick = () => op("save");
$("#visReset").onclick = () => op("vision_reset");

/* ---------------- line following ---------------- */
const LN_DRIVE = [["speed", "Speed %", 10, 100, 1], ["steer_kp", "Steering", 0.3, 4, 0.1], ["steer_kd", "Steering damping", 0, 0.4, 0.01],
  ["pivot_deg", "Spin above °", 20, 90, 1], ["pivot_pct", "Spin power %", 10, 100, 1], ["look_mm", "Look ahead mm", 20, 160, 5],
  ["turn_pct", "90° turn power %", 20, 100, 1], ["turn_min_pct", "90° turn min %", 5, 80, 1], ["cross_offset_mm", "Turn after crossing mm", -200, 100, 5],
  ["move_min", "Least power that moves it %", 0, 80, 1], ["corner_deg", "Corner above °", 35, 85, 1], ["gap_speed", "Gap / blind speed %", 10, 80, 1], ["gap_mm", "Gap: look up to mm", 150, 500, 10], ["speed_mm_s", "Speed at 100 % mm/s", 100, 1000, 10],
  ["ramp_deg", "Ramp above °", 3, 25, 1], ["ramp_up_speed", "Ramp up speed %", 10, 100, 1], ["ramp_down_speed", "Ramp down speed %", 5, 100, 1],
  ["obst_out_mm", "Obstacle: out mm", 80, 400, 10], ["obst_pass_mm", "Obstacle: past mm", 150, 600, 10], ["goal_wait_s", "Goal: wait s", 5, 15, 0.5]];
const LN_SEE = [["black_ratio", "Black below × floor", 0.2, 0.9, 0.01], ["black_max_v", "Black max brightness", 30, 200, 1],
  ["green_s", "Green min saturation", 20, 200, 1], ["green_v", "Green min brightness", 10, 200, 1], ["red_s", "Red min saturation", 30, 220, 1],
  ["obst_h_mm", "Obstacle taller than mm", 40, 200, 5], ["obst_mm", "Obstacle closer than mm", 40, 300, 5],
  ["obst_wall_w_mm", "Wider than this = wall mm", 200, 600, 10], ["obst_white_s", "White = wall below saturation", 10, 120, 1],
  ["light_bri", "Light brightness", 10, 255, 5]];
const LN_CAM = [["pitch_deg", "Pitch (down) °", 10, 89, 0.5], ["yaw_deg", "Yaw (right) °", -20, 20, 0.5], ["roll_deg", "Roll °", -15, 15, 0.5],
  ["cam_h_mm", "Lens height mm", 80, 400, 1], ["cam_x_mm", "Camera right of centre mm", -150, 150, 1], ["cam_y_mm", "Camera ahead of turning centre mm", -100, 250, 1],
  ["mask_y_mm", "Hide floor nearer than mm", 0, 250, 5], ["map_y1_mm", "Map reaches mm", 200, 600, 10],
  ["front_mm", "Robot front ahead of turning centre mm", 50, 250, 5]];
let lnSendT = null, lnPending = {}, lnPreview = false, lnShown = false;
function lnSet(params) {
  Object.assign(lnPending, params);
  Object.assign(cfg.line, params);
  clearTimeout(lnSendT);
  lnSendT = setTimeout(() => { const p = lnPending; lnPending = {}; op("line_set", { params: p }, true); }, 250);
}
function lnSliders(box, list) {
  const L = cfg.line || {};
  if (box.childElementCount) {
    for (const [k] of list) { const i = box.querySelector(`[data-k=${k}]`); if (i && document.activeElement !== i) { i.value = L[k]; i.nextElementSibling.textContent = L[k]; } }
    return;
  }
  for (const [k, label, mn, mx, st] of list) {
    const r = document.createElement("div"); r.className = "row";
    r.innerHTML = `<label>${label}</label><input type="range" class="grow" min="${mn}" max="${mx}" step="${st}" value="${L[k]}" data-k="${k}"><span class="num2">${L[k]}</span>`;
    const i = r.querySelector("input");
    i.addEventListener("input", () => { i.nextElementSibling.textContent = i.value; lnSet({ [k]: +i.value }); });
    box.append(r);
  }
}
function buildLine() {
  if (!cfg || !cfg.line) return;
  const L = cfg.line;
  lnSliders($("#lnDrive"), LN_DRIVE); lnSliders($("#lnSee"), LN_SEE); lnSliders($("#lnCam"), LN_CAM);
  $("#lnEvac").value = L.evac || "try";
  $("#lnObstSide").value = L.obst_side || "auto";
  $("#lnTilt").value = L.tilt_axis || "pit";
  $("#lnTiltSign").textContent = "sign " + ((L.tilt_sign ?? 1) >= 0 ? "+1" : "-1");
  for (const [id, k] of [["#lnLights", "lights"], ["#lnObst", "obstacle"], ["#lnSilver", "silver"], ["#lnDip", "dip_start"], ["#lnBeeps", "beeps"], ["#lnLearn", "cross_learn"], ["#lnCorners", "corners"], ["#lnMem", "path_mem"], ["#lnRec", "record"]])
    $(id).classList.toggle("on", !!L[k]);
}
for (const [id, k] of [["#lnLights", "lights"], ["#lnObst", "obstacle"], ["#lnSilver", "silver"], ["#lnDip", "dip_start"], ["#lnBeeps", "beeps"], ["#lnLearn", "cross_learn"], ["#lnCorners", "corners"], ["#lnMem", "path_mem"], ["#lnRec", "record"]])
  $(id).onclick = () => { lnSet({ [k]: !cfg.line[k] }); buildLine(); };
$("#lnEvac").onchange = e => lnSet({ evac: e.target.value });
$("#lnObstSide").onchange = e => lnSet({ obst_side: e.target.value });
$("#lnTilt").onchange = e => lnSet({ tilt_axis: e.target.value });
$("#lnTiltSign").onclick = () => { lnSet({ tilt_sign: (cfg.line.tilt_sign ?? 1) >= 0 ? -1 : 1 }); buildLine(); };
$("#lnDefaults").onclick = () => op("line_defaults");
$("#lnTiltSave").onclick = () => op("pose_save", { name: "cam_line" });
$("#lnArmSave").onclick = () => op("pose_save", { name: "arm_line" });
$("#lnCal").onclick = async () => {
  const r = await op("line_calibrate");
  if (r.ok) {
    const d = JSON.parse(r.data);
    const how = d.from_depth ? `measured from the floor by the depth camera: lens ${d.cam_h_mm} mm high, roll ${d.roll_deg}°. `
                             : `(no depth picture: tilt estimated from the line). `;
    const warn = (d.warn || []).length ? "  ⚠ " + d.warn.join(".  ⚠ ") + "." : "  All looks right.";
    $("#lnNote").textContent = `Calibrated: pitch ${d.pitch_deg}°, yaw ${d.yaw_deg}°, camera ${d.cam_x_mm} mm right of centre, ` +
      `floor seen from ${d.seen_mm[0]} to ${d.seen_mm[1]} mm, ` + how +
      `The line measures ${d.line_w_mm} mm wide (19-20 mm tape: expect about 20-24 mm).` + warn;
    $("#lnNote").style.color = (d.warn || []).length ? "#f0b429" : "";
  } else {
    $("#lnNote").textContent = "Calibration failed: " + (r.error || r.data || "?");
    $("#lnNote").style.color = "#f0b429";
  }
};
$("#lnGreenCal").onclick = async () => {
  $("#lnNote").textContent = "Calibrating green…"; $("#lnNote").style.color = "";
  const r = await op("green_calibrate");
  if (r.ok) {
    const d = JSON.parse(r.data), q = d.square;
    const warn = (d.warn || []).length ? "  ⚠ " + d.warn.join(".  ⚠ ") + "." : "";
    $("#lnNote").textContent = `Green calibrated on ${d.squares} square${d.squares > 1 ? "s" : ""}` +
      (d.ignored ? ` (${d.ignored} other green-looking spot${d.ignored > 1 ? "s" : ""} ignored)` : "") +
      `: hue ${d.green_h[0]}-${d.green_h[1]}, saturation at least ${d.green_s}, brightness at least ${d.green_v}. ` +
      `The squares: hue ${q.h[0]}-${q.h[1]}, saturation ${q.s[0]}-${q.s[1]}, brightness ${q.v[0]}-${q.v[1]}; the floor's green-ish parts reach saturation ${d.floor_s}. ` +
      `${d.found_pct} % of the squares pass, ${d.false} false spot${d.false === 1 ? "" : "s"}.` + warn;
    $("#lnNote").style.color = (d.warn || []).length ? "#f0b429" : "";
  } else {
    $("#lnNote").textContent = "Green calibration failed: " + (r.error || r.data || "?");
    $("#lnNote").style.color = "#f0b429";
  }
};
$("#lnPrev").onclick = async () => { lnPreview = !lnPreview; $("#lnPrev").classList.toggle("on", lnPreview); await op("line_preview", { on: lnPreview }, true); lnStream(); };
$("#lnRun").onclick = async () => {
  const on = lastVision?.line?.on;
  if (on) await op("run_stop");
  else await op("run_start", { mode: $("#lnMode").value });
};
function lnStream() {
  const want = (lnPreview || !!lastVision?.line?.on) && tab === "line" && lineView !== "cam" && !document.hidden;
  if (want && !lnShown) mapStart();
  if (!want && lnShown) mapStop();
  lnShown = want;
  $("#lnImgMsg").hidden = lnPreview || !!lastVision?.line?.on || lineView === "cam";
}
const LN_STATS = [["t", "time s"], ["travel", "driven mm"], ["markers", "green"], ["corners", "corners"], ["turns", "turns"], ["gaps", "gaps"],
  ["lost", "lost"], ["obstacles", "obstacles"], ["tilt", "tilt °"], ["speed_mm_s", "mm/s @100%"], ["cmd", "tracks L / R"]];
function renderLine(l) {
  if (!l) return;
  const st = $("#lnSt");
  st.textContent = l.state || "idle";
  st.className = "st " + ({ finished: "done", idle: "", stopped: "", lost: "failed", error: "failed" }[l.state] ?? "run");
  const msg = l.msg || (l.on ? "" : "Not running.");
  $("#lnMsg").textContent = msg; $("#lnMsg").title = msg;
  const b = $("#lnRun");
  b.classList.toggle("on", !!l.on);
  b.innerHTML = l.on ? "&#9632; STOP" : "&#9654; RUN";
  $("#lnNote").textContent = l.note || $("#lnNote").textContent;
  const box = $("#lnStats");
  if (!box.childElementCount) for (const [k, n] of LN_STATS) { const d = document.createElement("div"); d.innerHTML = `<b data-k="${k}">--</b><span>${n}</span>`; box.append(d); }
  const c = l.counts || {};
  for (const q of ["markers", "corners", "turns", "gaps", "lost", "obstacles"]) if ((c[q] ?? 0) > (G.counts?.[q] ?? 0)) { const e = box.querySelector(`[data-k=${q}]`)?.parentElement; if (e) { e.classList.remove("up"); void e.offsetWidth; e.classList.add("up"); } }
  runEvents(l, c); G.counts = c; lineBanner(l);
  const val = { t: l.t, travel: l.travel, tilt: l.tilt ?? "--", speed_mm_s: l.speed_mm_s, cmd: (l.cmd || [0, 0]).join(" / "),
    markers: c.markers ?? 0, corners: c.corners ?? 0, turns: c.turns ?? 0, gaps: c.gaps ?? 0, lost: c.lost ?? 0, obstacles: c.obstacles ?? 0 };
  for (const [k] of LN_STATS) box.querySelector(`[data-k=${k}]`).textContent = val[k];
  if (lnPreview !== !!l.preview && !l.on) { lnPreview = !!l.preview; $("#lnPrev").classList.toggle("on", lnPreview); }
  lnStream();
}
$("#simField").onchange = e => { if (e.target.value) op("sim_reset", { scenario: e.target.value }); };
$("#simDip").onclick = () => { const on = !$("#simDip").classList.contains("on"); $("#simDip").classList.toggle("on", on); cmd(`SIMDIP 1 ${on ? 1 : 0}`, true); };


/* =====================================================================
   Game layer: tabs, travelling panels, 3D robot, bars, charts, banners.
   It only shows what the robot sends; every command above is unchanged.
   ===================================================================== */
const TABS = ["robot", "line", "drive", "rescue", "shop", "arcade", "music", "war"];
var tab = "robot", lineView = "3d";
const NO3D = ["cam", "map"];                                       // views of the Line page without the 3D robot
var G = { stm: false, cam: null, pi: null, hist: [], ev: [], pk: {}, yaw: 0, yawNow: 0 };
const RP = () => window.Robot3D;

function hp(sel, pct, cls) { const e = $(sel); if (!e) return; e.style.width = clamp(pct || 0, 0, 100) + "%"; e.className = cls || ""; }
function toast(text, cls) {
  const d = document.createElement("div"); d.className = cls === "e" ? "e" : ""; d.textContent = text.length > 140 ? text.slice(0, 140) + "…" : text;
  const box = $("#toasts"); box.append(d); while (box.children.length > 3) box.firstChild.remove();
  setTimeout(() => d.remove(), cls === "e" ? 5000 : 2200);
}
function banner(text, sub = "", cls = "") {
  const d = document.createElement("div"); d.className = cls; d.textContent = text;
  if (sub) { const e = document.createElement("small"); e.textContent = sub; d.append(e); }
  $("#banner").replaceChildren(d); setTimeout(() => d.remove(), 1750);
}
function lineBanner(l) {
  if (G.lnOn !== undefined && l.on !== G.lnOn) {
    if (l.on) banner("Run started", l.mode === "evac" ? "in the evacuation zone" : "on the line", "good");
    else if (l.state === "finished") banner("Run finished", `${l.t} s, ${l.travel} mm`, "good");
    else if (l.state === "lost" || l.state === "error") banner(l.state === "lost" ? "Line lost" : "Run error", l.msg);
    else banner("Run stopped", l.msg, "amber");
  }
  G.lnOn = l.on; railLive("line", l.on); document.body.classList.toggle("running", !!l.on);
}
function railLive(t, on) { document.querySelector(`#rail [data-tab=${t}]`).classList.toggle("live", !!on); }

/* ---- start screen: ticks off what really answered ---- */
const bootT0 = performance.now(); let bootDone = false;
function boot(k, ok) {
  if (bootDone) return;
  const li = document.querySelector(`#bootList [data-k=${k}]`); if (li && ok) li.className = "ok";
  if (document.querySelectorAll("#bootList li.ok").length === 5) bootEnd(Math.max(0, 900 - (performance.now() - bootT0)));
}
function bootEnd(ms) { if (bootDone) return; bootDone = true; setTimeout(() => $("#boot").classList.add("gone"), ms); try { sessionStorage.setItem("htf_boot", "1"); } catch (e) {} }
$("#boot").onclick = () => bootEnd(0);
try { if (sessionStorage.getItem("htf_boot")) { bootDone = true; $("#boot").classList.add("gone"); } } catch (e) {}
setTimeout(() => { document.querySelectorAll("#bootList li:not(.ok)").forEach(l => l.className = "no"); bootEnd(500); }, 2600);

/* ---- tabs ---- */
function camVisible() { return !document.hidden && !!$("#camPanel").closest(".screen:not([hidden]) .camslot:not([hidden])"); }
function place() {
  const cs = document.querySelector(`.camslot[data-cam="${tab}"]`), ss = document.querySelector(`.servoslot[data-servo="${tab}"]`);
  const wantCam = cs && (tab !== "line" || lineView === "cam");
  (wantCam ? cs : $("#park")).append($("#camPanel")); (ss || $("#park")).append($("#servoPanel"));
  camReload(); stage3d(); lnStream();
}
function openTab(t, first) {
  if (!TABS.includes(t)) t = "robot";
  tab = t;
  $("#s-" + t).querySelectorAll(".plate").forEach((p, i) => p.style.setProperty("--i", Math.min(i, 7)));
  for (const k of TABS) { const s = $("#s-" + k); s.hidden = k !== t; s.classList.toggle("enter", k === t && !first); }
  document.querySelectorAll("#rail button").forEach(b => b.classList.toggle("sel", b.dataset.tab === t));
  try { localStorage.setItem("htf_tab", t); } catch (e) {}
  history.replaceState(null, "", "#" + t); if (!first) scrollTo(0, 0);
  if (t === "rescue" && lnPreview && !lastVision?.line?.on) { $("#lnPrev").click(); toast("Line preview off: the camera looks for balls again", ""); }
  place(); railMark(); drawCharts();
}
document.querySelectorAll("#rail button").forEach(b => b.onclick = () => openTab(b.dataset.tab));
document.querySelectorAll("[data-go]").forEach(b => b.onclick = () => openTab(b.dataset.go));
addEventListener("hashchange", () => openTab(location.hash.slice(1)));
addEventListener("keydown", e => { if (!["INPUT", "SELECT", "TEXTAREA"].includes(e.target.tagName) && !e.ctrlKey && !e.metaKey && e.key >= "1" && e.key <= String(TABS.length)) openTab(TABS[e.key - 1]); });
document.querySelectorAll(".subs").forEach(g => g.querySelectorAll("button").forEach(b => b.onclick = () => {
  g.querySelectorAll("button").forEach(x => x.classList.toggle("sel", x === b));
  document.querySelectorAll(`[data-pane^="${g.dataset.group}:"]`).forEach(p => { p.hidden = p.dataset.pane !== g.dataset.group + ":" + b.dataset.sub; p.style.setProperty("--i", 0); });
  drawCharts();
}));
document.addEventListener("visibilitychange", () => { camReload(); lnStream(); });
new ResizeObserver(() => document.documentElement.style.setProperty("--hudh", $(".hud").offsetHeight + "px")).observe($(".hud"));

/* ---- 3D robot ---- */
function stage3d() {
  const r = RP(); if (!r) return;
  const el = tab === "robot" ? $("#slotHero") : tab === "line" && !NO3D.includes(lineView) ? $("#slotLine") : null;
  if (!el) { r.unmount(); return; }
  const fresh = !el.querySelector(".r3c"), ok = r.mount(el, tab === "robot" ? "hero" : "line");
  if (!ok) { $("#heroMsg").textContent = r.failed; $("#heroMsg").hidden = false; return; }
  if (fresh) { el.classList.remove("sweep"); void el.offsetWidth; el.classList.add("sweep"); }
  const bar = el.querySelector(".stagebtns"); r.dims(bar.querySelector("[data-t=dims]").classList.contains("on"));
  r.ghost(!!bar.querySelector("[data-t=ghost]")?.classList.contains("on")); r.view(bar.querySelector("[data-v].sel").dataset.v);
}
for (const id of ["heroViews", "lineViews"]) $("#" + id).addEventListener("click", e => {
  const b = e.target.closest("button"); if (!b) return;
  if (b.dataset.t === "effects") return setFx(!fx, true);
  if (b.dataset.t) { b.classList.toggle("on"); RP()?.[b.dataset.t](b.classList.contains("on")); return; }
  $("#" + id).querySelectorAll("[data-v]").forEach(x => x.classList.toggle("sel", x === b));
  if (id === "lineViews") {
    const was = lineView; lineView = b.dataset.v; const cam = lineView === "cam";
    document.querySelector('.camslot[data-cam="line"]').hidden = !cam; $("#lnLegend").hidden = cam; $("#flatMap").hidden = lineView !== "map";
    $("#slotLine").classList.toggle("no3d", NO3D.includes(lineView));
    try { localStorage.setItem("htf_lnview", lineView); } catch (e) {}
    if (NO3D.includes(lineView) || NO3D.includes(was)) { place(); return; }
  }
  RP()?.view(b.dataset.v);
});
addEventListener("robot3d", () => { RP().effects(fx); if (window.RobotFace) RP().screen(window.RobotFace.draw); RP().onready = () => { const f = RP().failed; $("#heroMsg").hidden = !f; $("#heroMsg").textContent = f; boot("bot", !f); }; stage3d(); });

/* Arm of the 3D robot. The shoulder horn sits straight on the arm (1 servo degree = 1 arm degree) and the taught
   "Shoulder down (pick)" pose is the CAD's pick position, 48.6 degrees down. Claws: closed pose = shut, open pose = 45 degrees. */
function pose3d(t) {
  const r = RP(), p = cfg?.poses; if (!r || !p) return;
  const sv = id => { const s = (cfg.servos || []).find(x => x.id === id); if (!s) return; const a = t.sv?.[s.ch]; return a >= 0 ? a : svLast[s.ch]; };
  const pk = p.shoulder_pick, ca = p.shoulder_carry, a = sv("shoulder"), out = {};
  if (pk?.taught && a !== undefined) out.shoulder = clamp(48.6 - (pk.servos.shoulder - a) * (pk.servos.shoulder >= (ca?.servos.shoulder ?? 0) ? 1 : -1), -90, 52);
  for (const [k, id] of [["clawL", "claw_l"], ["clawR", "claw_r"]]) {
    const o = p.claw_open?.servos[id], c = p.claw_closed?.servos[id], v = sv(id);
    if (p.claw_open?.taught && p.claw_closed?.taught && v !== undefined && o !== c) out[k] = 45 * clamp((v - c) / (o - c), 0, 1.15);
  }
  r.pose(out);
  r.state({ armed: t.rl[0] && t.rl[1], amps: t.mot.ok ? t.mot.ma / 1000 : 0, tilt: t.imu.ok ? lastVision?.line?.tilt ?? 0 : 0, led: t.led.mus ? { ...t.led, m: "solid", c: t.led.mus } : t.led });
  const mm = lastVision?.line?.speed_mm_s || cfg.line?.speed_mm_s || 300;
  r.tracks((t.yb ? t.out[chOf("left") - 1] : 0) / 100 * mm, (t.yb ? t.out[chOf("right") - 1] : 0) / 100 * mm);
}

/* ---- the floor map (same picture as before) laid on the floor in front of the robot ---- */
let mapAbort = null; const mapCv = document.createElement("canvas"), mapCx = mapCv.getContext("2d"); $("#flatMap").append(mapCv);   // the Map view shows this canvas itself
async function mapStart() {
  mapStop(); const ab = mapAbort = new AbortController();
  while (!ab.signal.aborted) {
    try {
      const rd = (await fetch("/cam.mjpg?view=line&t=" + Date.now(), { signal: ab.signal })).body.getReader();
      let buf = new Uint8Array(0);
      for (;;) {
        const { value, done } = await rd.read(); if (done) break;
        const n = new Uint8Array(buf.length + value.length); n.set(buf); n.set(value, buf.length); buf = n;
        for (;;) {
          const head = new TextDecoder("latin1").decode(buf.subarray(0, 200)), i = head.indexOf("\r\n\r\n"), len = +(head.match(/Content-Length: (\d+)/)?.[1] || 0);
          if (i < 0 || !len || buf.length < i + 4 + len) break;
          const jpg = buf.slice(i + 4, i + 4 + len); buf = buf.slice(i + 4 + len + 2);
          await mapFrame(await createImageBitmap(new Blob([jpg], { type: "image/jpeg" })));
        }
      }
    } catch (e) { if (ab.signal.aborted) return; }
    await new Promise(r => setTimeout(r, 1000));
  }
}
function mapStop() { mapAbort?.abort(); mapAbort = null; mapCx.clearRect(0, 0, mapCv.width, mapCv.height); RP()?.map(null, null); }
function mapFrame(bmp) {
  if (!mapAbort || !cfg?.line) return;
  if (mapCv.width !== bmp.width || mapCv.height !== bmp.height) { mapCv.width = bmp.width; mapCv.height = bmp.height; }
  mapCx.drawImage(bmp, 0, 0); bmp.close?.();
  mapCx.clearRect(0, 0, mapCv.width, 18);                       // the text strip on top of the picture: that text is next to RUN already
  if (lineView === "map") return;
  const L = cfg.line, dy = 136 - (L.cam_y_mm ?? 136);            // on the CAD the lens is 136 mm ahead of the turning centre
  RP()?.map(mapCv, { x: L.map_x_mm ?? 200, y0: L.map_y0_mm + dy, y1: L.map_y1_mm + dy, front: 150 });
}

/* ---- numbers ---- */
const BAT = [10500, 12600];                                       // 3S LiPo: the firmware's alarm voltage .. full
function renderGame(t) {
  const vb = t.vb, pc = vb < 3000 ? 0 : (vb - BAT[0]) / (BAT[1] - BAT[0]) * 100, bc = vb > 11400 ? "cy" : vb > 10800 ? "am" : "";
  hp("#hudBat", pc, bc); hp("#gBat", pc, bc);
  hp("#gMot", t.mot.ok ? t.mot.ma / 100 : 0, "am"); hp("#gSrv", t.srv.ok ? t.srv.ma / 50 : 0, "am");
  const tc = t.tc, has = typeof tc === "number", txt = has ? (tc / 10).toFixed(1) + " °C" : "not sent";
  $("#stTemp").textContent = txt; $("#stTempHint").hidden = has; $("#hTc .t").textContent = has ? Math.round(tc / 10) + " °C" : "--";
  const cls = tc > 850 ? "" : tc > 650 ? "am" : "cy"; hp("#hudTc", has ? tc / 10 : 0, cls); hp("#gTc", has ? tc / 10 : 0, cls);
  $("#hTc").classList.toggle("warn", has && tc > 650 && tc <= 850); $("#hTc").classList.toggle("bad", has && tc > 850);
  G.lastTel = Date.now(); pose3d(t); alerts();
  const k = G.pk; if (vb > 3000) k.vb = Math.min(k.vb ?? 1e9, vb); if (t.mot.ok) k.ma = Math.max(k.ma ?? 0, t.mot.ma); if (t.srv.ok) k.sa = Math.max(k.sa ?? 0, t.srv.ma);   // the graphs keep the worst value of each second
  const armed = t.rl[0] && t.rl[1], ln = lastVision?.line; document.body.classList.toggle("armed", !!armed);
  $("#heroState").textContent = ln?.on ? "Following the line: " + ln.state : armed ? "Armed: motors and servos have power" : (t.rl[0] || t.rl[1]) ? "Partly armed" : "Not armed";
  const key = [t.yb, t.pca, t.imu.ok, t.mot.ok, t.srv.ok, t.rl[0], t.srv.mv > 4000].join(); if (key !== G.modKey) { G.modKey = key; mods(); }
}
function mods() {
  const t = tel, c = G.cam, L = [];
  const on = (n, ok, yes, no, cls) => L.push([n, ok ? "ok" : cls || "bad", ok ? yes : no]);
  on("STM32 Nucleo H753ZI", G.stm, "connected", "no data");
  if (t) {
    on("Yahboom motor driver", t.yb, "online", t.rl[0] ? "no answer" : "motor relay off", t.rl[0] ? "bad" : "warn");
    on("PCA9685 servo driver", t.pca && t.srv.mv > 4000, "powered", t.pca ? "no servo power" : "missing", t.pca ? "warn" : "bad");
    on("LSM6DSOX motion sensor", t.imu.ok, "online", "missing"); on("INA226 motor power meter", t.mot.ok, "online", "missing"); on("INA226 servo power meter", t.srv.ok, "online", "missing");
  }
  if (c) on("OAK-D Lite camera", c.ok, `${c.fps ?? "--"} fps`, c.status || "off");
  const box = $("#mods"); if (box.childElementCount !== L.length) box.innerHTML = L.map(() => `<div class="mod"><i></i><span></span><span></span></div>`).join("");
  L.forEach(([n, k, s], i) => { const d = box.children[i], c = "mod " + k; if (d.className !== c) d.className = c; if (d.children[1].textContent !== n) d.children[1].textContent = n; if (d.children[2].textContent !== s) d.children[2].textContent = s; });
}
function dur(s) { const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60); return h ? `${h} h ${m} min` : `${m} min`; }
function renderPi(p) {
  if (!p) return; G.pi = p; boot("pi", true);
  const c = p.cpu ?? 0, cc = c > 90 ? "" : c > 70 ? "am" : "cy";
  $("#hCpu .t").textContent = $("#piCpu").textContent = p.cpu == null ? "--" : c + " %"; hp("#hudCpu", c, cc); hp("#gCpu", c, cc);
  $("#hCpu").classList.toggle("warn", c > 70);
  const box = $("#piCores"); if (box.childElementCount !== p.cores.length) box.innerHTML = p.cores.map(() => "<div><i></i><span></span></div>").join("");
  p.cores.forEach((v, i) => { const d = box.children[i]; d.firstChild.style.height = v + "%"; d.lastChild.textContent = v + "%"; d.title = `core ${i + 1}`; });
  $("#piTemp").textContent = p.temp == null ? "--" : p.temp.toFixed(1) + " °C"; hp("#gPiT", p.temp, p.temp > 80 ? "" : p.temp > 70 ? "am" : "cy");
  $("#piMem").textContent = `${(p.mem / 1024).toFixed(1)} of ${(p.mem_tot / 1024).toFixed(1)} GB`; hp("#gMem", p.mem / p.mem_tot * 100, "cy");
  $("#piMhz").textContent = p.mhz ? (p.mhz / 1000).toFixed(1) + " GHz" : "--"; $("#piFan").textContent = p.fan != null ? p.fan + " rpm" : "--";
  $("#piDisk").textContent = `${p.disk_free} of ${p.disk_tot} GB`; $("#piUp").textContent = p.up ? "up " + dur(p.up) : "";
  $("#piVolt").textContent = p.throttled == null ? "--" : p.throttled & 1 ? "5 V too low" : p.throttled & 0x10000 ? "ok (was low before)" : "ok";
  $("#piNet").innerHTML = (p.net || []).map(([k, ip, n]) => `<div><span>${{ ap: "Robot's WiFi", wifi: "WiFi", eth: "Cable" }[k] || k}${n !== "-" ? " " + esc(n) : ""}</span><b>${esc(ip)}</b></div>`).join("");
  sample(); alerts();
}
function alerts() {
  const a = [], t = tel, p = G.pi;
  if (ws?.readyState !== 1) a.push(["e", "The page lost the Raspberry Pi: reconnecting"]);
  else if (!G.stm) a.push(["e", "No data from the STM32"]);
  if (t && G.stm && t.vb >= 3000 && t.vb < 10500) a.push(["e", "Battery empty: stop and charge it"]); else if (t && G.stm && t.vb >= 3000 && t.vb < 11100) a.push(["w", "Battery low"]);
  if (p?.throttled & 1) a.push(["e", "Raspberry Pi: 5 V supply too low"]); if (p?.temp > 80) a.push(["w", "Raspberry Pi is hot: it slows down"]);
  const h = a.map(([c, x]) => `<span class="${c}">${x}</span>`).join(""); if (h !== G.alH) { G.alH = h; $("#alerts").innerHTML = h; document.body.classList.toggle("trouble", h.includes('class="e"')); }
}

/* ---- graphs: the last 2 minutes, one point per second (battery = lowest, current = highest value of that second),
   the end of the line is the value right now. The same graphs are on the Robot page and on the Line page (Run). ---- */
const SPAN = 120000;
const CH = {
  cur: ["Current", "A", [["motors", "#ff5470", "ma"], ["servos", "#ffb81f", "sa"]], 0.5, 0, null, "highest"],
  bat: ["Battery", "V", [["battery", "#3fe6d4", "vb"]], 0.5, null, null, "lowest"],
  cpu: ["Processor of the Pi", "%", [["CPU", "#3fe6d4", "cpu"]], 20, 0, 100],
  tmp: ["Temperatures", "°C", [["Pi", "#ffb81f", "pt"], ["STM32", "#3fe6d4", "tc"]], 10] };
const EV = { markers: ["#4cff5c"], corners: ["#ff9a3c"], lost: ["#ff5a5a"], obstacles: ["#8fb7ff"] };
const graphs = [], liveV = {};
$("#charts").innerHTML = ["bat", "cpu", "tmp", "cur"].map(k => `<div class="plate chart"><h2>${CH[k][0]} <small>last 2 min</small></h2><div class="now"></div><canvas data-g="${k}"></canvas></div>`).join("");
$("#runGraphs").innerHTML = ["cur", "bat", "tmp", "cpu"].map(k => `<div class="gc ${k}"><div class="gh"><span class="k">${k === "cpu" ? "Pi CPU" : CH[k][0]}</span><span class="now"></span></div><canvas data-g="${k}"></canvas></div>`).join("");
const seen = "IntersectionObserver" in window ? new IntersectionObserver(l => l.forEach(e => { e.target._g.vis = e.isIntersecting; })) : null;
document.querySelectorAll("canvas[data-g]").forEach(cv => { const g = { cv, def: CH[cv.dataset.g], now: cv.parentElement.querySelector(".now"), run: !!cv.closest("#runGraphs"), vis: true }; cv._g = g; graphs.push(g); seen?.observe(cv); });
function liveNow() {
  const t = Date.now() - (G.lastTel || 0) < 2500 ? tel : null, p = ws?.readyState === 1 ? G.pi : null, num = v => typeof v === "number" ? v : null;
  return { vb: t && t.vb > 3000 ? t.vb / 1000 : null, cpu: num(p?.cpu), pt: num(p?.temp), tc: t && typeof t.tc === "number" ? t.tc / 10 : null, ma: t?.mot.ok ? t.mot.ma / 1000 : null, sa: t?.srv.ok ? t.srv.ma / 1000 : null };
}
function sample() {
  const h = liveNow(), k = G.pk; h.t = Date.now(); h.on = !!lastVision?.line?.on;
  if (h.vb !== null && k.vb) h.vb = k.vb / 1000; if (h.ma !== null && k.ma !== undefined) h.ma = k.ma / 1000; if (h.sa !== null && k.sa !== undefined) h.sa = k.sa / 1000;
  G.pk = {}; G.hist.push(h); while (G.hist.length && h.t - G.hist[0].t > SPAN + 3000) G.hist.shift();
  while (G.ev.length && h.t - G.ev[0].t > SPAN) G.ev.shift();
  if (!fx) drawCharts();
}
function drawCharts() {
  const now = Date.now(), L = liveNow(), txt = now - (G.txtT || 0) > 240; if (txt) G.txtT = now;
  for (const k in L) liveV[k] = L[k] === null || liveV[k] == null || !fx ? L[k] : liveV[k] + (L[k] - liveV[k]) * 0.22;
  for (const g of graphs) if (g.vis && g.cv.offsetParent) drawGraph(g, now, L, txt);
}
function drawGraph(q, now, live, txt) {
  const [, unit, ser, minR, lo, hi, ext] = q.def, cv = q.cv, w = cv.clientWidth, h = cv.clientHeight, d = Math.min(2, devicePixelRatio || 1); if (!w) return;
  if (cv.width !== Math.round(w * d) || cv.height !== Math.round(h * d)) { cv.width = Math.round(w * d); cv.height = Math.round(h * d); }
  const g = cv.getContext("2d"), H = G.hist; g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, w, h); g.font = "500 11px CP,sans-serif";
  let mn = 1e9, mx = -1e9; const add = v => { if (v != null) { if (v < mn) mn = v; if (v > mx) mx = v; } };
  for (const [, , k] of ser) { for (const e of H) if (now - e.t < SPAN) add(e[k]); add(liveV[k]); }
  if (mx < mn) { g.fillStyle = "#8f6a6e"; g.textAlign = "left"; g.fillText("no data yet", 6, h / 2); q.now.textContent = ""; return; }
  let a = lo ?? mn, b = hi ?? mx; if (b - a < minR) { if (lo != null) b = a + minR; else { const m = (a + b) / 2; a = m - minR / 2; b = m + minR / 2; } }
  const ez = fx && q.b !== undefined ? 0.18 : 1; a = q.a = q.a === undefined ? a : q.a + (a - q.a) * ez; b = q.b = q.b === undefined ? b : q.b + (b - q.b) * ez;
  const X0 = 34, X1 = w - 8, T = 9, B = h - 9, y = v => B - (B - T) * (v - a) / (b - a), x = t => X1 - (X1 - X0) * (now - t) / SPAN, f = v => (b - a < 3 ? v.toFixed(1) : Math.round(v));
  g.save(); g.beginPath(); g.rect(X0, 0, w - X0, h); g.clip();
  if (q.run) {                                                    // when the run was on, and what happened in it
    g.fillStyle = "#3fe6d414"; let s = null; H.forEach((e, i) => { if (e.on && s === null) s = e.t; if (s !== null && (!e.on || i === H.length - 1)) { const z = e.on ? X1 : x(e.t); g.fillRect(x(s), 0, z - x(s), h); s = null; } });
    for (const e of G.ev) { const X = x(e.t); g.globalAlpha = 0.55; g.fillStyle = e.c; g.fillRect(X - 0.5, 6, 1, h - 6); g.globalAlpha = 1; g.beginPath(); g.moveTo(X, 0); g.lineTo(X + 4, 4); g.lineTo(X, 8); g.lineTo(X - 4, 4); g.fill(); }
  }
  g.restore();
  g.strokeStyle = "#4a1a24"; g.fillStyle = "#c39a9c"; g.textAlign = "right"; g.lineWidth = 1;
  for (const v of h < 80 ? [a, b] : [a, (a + b) / 2, b]) { g.beginPath(); g.moveTo(X0, y(v)); g.lineTo(X1, y(v)); g.stroke(); g.fillText(f(v), X0 - 5, y(v) + 4); }
  g.save(); g.beginPath(); g.rect(X0, 0, w - X0, h); g.clip(); g.lineJoin = "round";
  for (const [, col, k] of ser) {
    const pts = []; let seg = []; const cut = () => { if (seg.length) pts.push(seg); seg = []; };
    for (const e of H) { if (e[k] == null) cut(); else seg.push([x(e.t), y(e[k])]); }
    if (liveV[k] != null) seg.push([X1, y(liveV[k])]); cut();
    for (const s of pts) {
      if (s.length > 1) { const fl = g.createLinearGradient(0, T, 0, B); fl.addColorStop(0, col + "38"); fl.addColorStop(1, col + "00"); g.fillStyle = fl; g.beginPath(); g.moveTo(s[0][0], B); for (const p of s) g.lineTo(p[0], p[1]); g.lineTo(s[s.length - 1][0], B); g.fill(); }
      g.strokeStyle = col; g.lineWidth = 2; g.beginPath(); s.forEach((p, i) => g[i ? "lineTo" : "moveTo"](p[0], p[1])); g.stroke();
    }
    if (liveV[k] != null) { const Y = y(liveV[k]), u = now % 1400 / 1400; if (fx) { g.globalAlpha = (1 - u) * 0.6; g.strokeStyle = col; g.lineWidth = 1.5; g.beginPath(); g.arc(X1, Y, 3 + 7 * u, 0, 6.3); g.stroke(); g.globalAlpha = 1; } g.fillStyle = col; g.beginPath(); g.arc(X1, Y, 3, 0, 6.3); g.fill(); }
  }
  g.restore();
  if (txt || !fx) {
    const dg = unit === "%" ? 0 : unit === "°C" ? 1 : 2, k0 = ser[0][2]; let peak = null; if (ext) for (const e of H) if (now - e.t < SPAN && e[k0] != null) peak = peak === null ? e[k0] : ext === "highest" ? Math.max(peak, e[k0]) : Math.min(peak, e[k0]);
    const t = ser.map(([nm, col, k]) => `<span style="color:${col}">${ser.length > 1 ? nm + " " : ""}${live[k] === null ? "--" : live[k].toFixed(dg) + " " + unit}</span>`).join("") + (peak === null ? "" : `<span class="peak">${ext}${ser.length > 1 ? " " + ser[0][0] : ""} ${peak.toFixed(dg)} ${unit}</span>`);
    if (q.t !== t) { q.t = t; q.now.innerHTML = t; }
  }
}
/* what happens in the run: a mark on the graphs and a short sign over the map */
const SIGN = { intersection: ["Green square", "g"], corner: ["Sharp corner", "o"], search: ["Line lost", "r"], lost: ["Line lost", "r"], gap: ["Gap", "a"], obstacle: ["Obstacle", "b"], goal: ["Red strip", "r"], evac: ["Evacuation zone", "c"] };
function runEvents(l, c) {
  if (G.counts && l.on) for (const k in EV) if ((c[k] ?? 0) > (G.counts[k] ?? 0)) G.ev.push({ t: Date.now(), c: EV[k][0] });
  const st = l.on ? l.state : ""; if (st === G.lnSt) return;
  const first = G.lnSt === undefined; G.lnSt = st; $("#slotLine").dataset.st = SIGN[st]?.[1] || (l.on ? "c" : "");
  if (first || !SIGN[st]) return;
  const e = document.createElement("div"); e.className = SIGN[st][1]; e.textContent = SIGN[st][0]; $("#evTag").replaceChildren(e); setTimeout(() => e.remove(), 1800);
}
/* ---- one clock for everything that moves on the page (the 3D robot has its own) ---- */
var fx = true;
function setFx(on, save) {
  fx = on; document.documentElement.classList.toggle("calm", !on); $("#fxBtn").classList.toggle("on", on); RP()?.effects(on);
  if (save) try { localStorage.setItem("htf_fx", on ? "1" : "0"); } catch (e) {}
  drawCharts();
}
let fxLast = 0; const flow = { L: 0, R: 0 };
function beat(t) {
  requestAnimationFrame(beat); if (document.hidden || t - fxLast < 32) return;
  const dt = Math.min(0.1, (t - fxLast) / 1000); fxLast = t;
  if (tab === "robot") { const d = ((G.yaw - G.yawNow + 540) % 360 + 360) % 360 - 180; if (Math.abs(d) > 0.05) { G.yawNow += fx ? d * 0.25 : d; $("#needle").setAttribute("transform", `rotate(${G.yawNow.toFixed(1)} 42 42)`); } }
  if (!fx) return;
  if (tab === "robot" || tab === "line") drawCharts();
  if (tab === "drive") for (const k of "LR") { const v = parseFloat($("#txt" + k).textContent) || 0; if (v) { flow[k] = (flow[k] - v * dt * 1.6) % 11; $("#bar" + k).style.backgroundPositionY = flow[k].toFixed(1) + "px"; } }
}
requestAnimationFrame(beat);
/* the red plate behind the open tab slides to the next one */
function railMark() { const b = document.querySelector("#rail button.sel"), m = $("#railSel"); if (b) { m.style.width = b.offsetWidth + "px"; m.style.height = b.offsetHeight + "px"; m.style.transform = `translate(${b.offsetLeft}px,${b.offsetTop}px)`; } }
new ResizeObserver(railMark).observe($("#rail"));
document.querySelectorAll(".hp>i").forEach(i => i.style.setProperty("--d", (-Math.random() * 3.4).toFixed(2) + "s"));
{ let on = !matchMedia("(prefers-reduced-motion:reduce)").matches; try { const v = localStorage.getItem("htf_fx"); if (v) on = v === "1"; } catch (e) {} setFx(on); }
/* sliders: the filled part follows the knob, also when the robot moves it */
setInterval(() => document.querySelectorAll(`#s-${tab} input[type=range]`).forEach(i => { const p = ((i.value - i.min) / (i.max - i.min) * 100).toFixed(1) + "%"; if (i._p !== p) { i._p = p; i.style.setProperty("--p", p); } }), 120);
$("#estop").addEventListener("click", () => banner("STOP", "sent to the robot"));

{ let t0 = location.hash.slice(1); if (!TABS.includes(t0)) try { t0 = localStorage.getItem("htf_tab"); } catch (e) {} openTab(t0, true);
  let v0 = null; try { v0 = localStorage.getItem("htf_lnview"); } catch (e) {} if (v0 && v0 !== "3d") document.querySelector(`#lineViews [data-v="${v0}"]`)?.click(); }
connect();
