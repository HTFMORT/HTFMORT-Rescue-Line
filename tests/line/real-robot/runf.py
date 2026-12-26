"""One simulated field, headless:  python runf.py <pi folder> <field> <case> <out folder>
case: old  = the simulator's camera and default settings
      cam  = the real robot's camera place, default settings
      real = Mohamed's settings of Dec 26 (Speed 12, least power 32) and tracks that hardly turn, as measured in his run logs"""
import asyncio, json, math, os, sys, time, types, pathlib
for k in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'): os.environ[k] = '1'
sys.modules['see'] = None                      # the face's detector: not needed here, costs a lot of time
HERE = pathlib.Path(__file__).resolve().parent
pi, field, case, out = sys.argv[1:5]
sys.path.insert(0, pi)
import cv2, numpy as np
cv2.setNumThreads(1)
import server, camera
P = pathlib.Path(out); P.mkdir(parents=True, exist_ok=True)
tag = f"{field}_{case}"
cfg = json.loads((pathlib.Path(pi) / "config.json").read_text(encoding="utf-8"))
L = cfg.setdefault("line", {})
rc = json.loads((HERE / "robot_config.json").read_text(encoding="utf-8"))["line"]
pitch = 55.0
if case == "old":
    L.clear()
else:
    camera.SimWorld.CAM_POS = (-0.0636, 0.136, 0.1873)
    pitch = 48.7
    if case == "cam":
        L.clear()
        L.update(cam_x_mm=-63.6, cam_y_mm=136.0, cam_h_mm=187.3, map_y0_mm=146.0, map_y1_mm=486.0, front_mm=150.0)
    else:
        L.clear(); L.update(rc); L.update(yaw_deg=0.0, roll_deg=0.0, cross_offset_mm=float(os.environ.get("OFFSET", -10)))
L["pitch_deg"] = pitch
L.update(json.loads(os.environ.get("OVER", "{}")))
servo = 90 + pitch - 25
cfg.setdefault("poses", {})["cam_line"] = {"servos": {"cam_tilt": servo}, "taught": True}
YS, Y0 = int(os.environ.get("YSIGN", -1)), float(os.environ.get("YAW0", 121.7))   # the real gyro counts the other way and doesn't start at 0
cfg["imu"] = {"yaw_sign": YS}
_yaw = server.SimLink.imu_yaw
server.SimLink.imu_yaw = lambda self: server._wrap(YS * _yaw(self) + Y0)
_ts, _te = server.SimLink._turn_step, server.SimLink._turn_end
def _turn_step(self, now, dt):                  # TURN counts right as +, whichever way the gyro counts
    if not self.turn.get("raw"): self.turn.update(raw=1, last=_yaw(self))
    self.imu_yaw = types.MethodType(_yaw, self)
    if os.environ.get("FAILTURN") and not getattr(self, "failed", 0) and abs(self.turn["got"]) > 35:      # the first turn runs out of time
        self.failed = 1; self._turn_end("timeout"); del self.imu_yaw; return
    try: _ts(self, now, dt)
    finally: del self.imu_yaw
def _turn_end(self, how):
    push = self.on_push
    self.on_push = lambda m: push({**m, "data": {**m["data"], "ys": YS}})
    try: _te(self, how)
    finally: self.on_push = push
server.SimLink._turn_step, server.SimLink._turn_end = _turn_step, _turn_end
cfg.setdefault("audio", {}).update(events=False, hello=False)
cp = P / f"cfg_{tag}.json"; cp.write_text(json.dumps(cfg))
VB = float(os.environ.get("VBAT", 10.8))                 # battery of the real robot in those logs; full = 12.4
if case == "real":
    import line
    _tel = line.LineRunner._tel
    line.LineRunner._tel = lambda self: {**_tel(self), "mot": {**(_tel(self).get("mot") or {}), "mv": int(VB * 1000)}}
    TW = float(os.environ.get('TURNK', 1))
    XS, WS = [0, 20, 30, 60, 118, 145, 200], [0, 1.5, 11, 24, 36, 85, 150]      # |left - right| real % -> deg/s, from the logs
    def step(self, dt):
        o = self.link.out
        re = lambda c: 0.0 if abs(c) < .5 else math.copysign(40 + abs(c) * .6, c)
        l, r = re(o[0]), re(o[1])
        D0, D1 = (float(x) for x in os.environ.get('SPD', '35,6.5').split(','))      # speed from the logs (speedfit.py); before: 28,5.2
        tv = lambda c: math.copysign(max(0.0, abs(c) * VB / 10.8 - D0) * D1, c) / 1000
        v = (tv(l) + tv(r)) / 2
        w = TW * math.copysign(math.radians(np.interp(abs(l - r), XS, WS)), l - r)
        with self.lock:
            px, py = self.x, self.y
            # STICK=49: standing still, the tracks need that much (real %) to start rolling
            stk = float(os.environ.get('STICK', 0))
            if stk and max(abs(l), abs(r)) * VB / 10.8 < stk and not getattr(self, 'rolling', False): v = 0
            else: self.rolling = max(abs(l), abs(r)) > 1
            self.yaw -= w * dt; self.dist = getattr(self, 'dist', 0.0) + v * dt * 1000
            self.x += -math.sin(self.yaw) * v * dt; self.y += math.cos(self.yaw) * v * dt
            if self.field is not None and self.field.blocked(self.x, self.y):
                self.x, self.y = px, py; self.field.hits += 1
            self.history.append((time.time(), self.x, self.y, self.yaw)); self.history = self.history[-100:]
    camera.SimWorld.step = step

def seg(p, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]; LL = dx*dx+dy*dy
    t = 0 if LL == 0 else max(0, min(1, ((p[0]-a[0])*dx+(p[1]-a[1])*dy)/LL))
    return math.hypot(p[0]-a[0]-t*dx, p[1]-a[1]-t*dy)

async def main():
    args = types.SimpleNamespace(port="", baud=0, host="", http=0, sim=True, no_camera=False, sim_spin_min=0.0, fake_camera=False, config=str(cp))
    p = server.Panel(args); await p.start_link({})
    for _ in range(80):
        await asyncio.sleep(.1)
        if p.vision and p.vision.snapshot() and time.time() - p.last_tel_time < 1: break
    p.world.reset(field); w = p.world
    tr0 = p.liner._tr
    def tr(event, **kw): tr0(event, **dict(kw, true=round(getattr(w, 'dist', 0) - d0[0])))
    p.liner._tr = tr; d0 = [0.0]
    await p.link.request(f"SERVO 3 {servo}"); await asyncio.sleep(.6)
    ok = await p.liner.start("test"); t0 = time.time(); path = []; poses = []; ev = []; last = None
    lim = float(os.environ.get("TLIM", 70 if case != "real" else 110))
    while time.time() - t0 < lim:
        await asyncio.sleep(.05); path.append((w.x*1000, w.y*1000)); poses.append((w.x*1000, w.y*1000, w.yaw))
        st = (p.liner.state, p.liner.msg)
        if st != last: ev.append(f"{time.time()-t0:.1f}s {st[0]}: {st[1]} @{path[-1][0]:.0f},{path[-1][1]:.0f}"); last = st
        if not p.liner.active(): break
    if p.liner.active(): await p.liner.stop("TIME LIMIT")
    c = w.field.c
    touch = 0                       # pictures in which the real robot's outline (nose 250 mm ahead, 200 wide) lies over a block
    for x, y, a in poses:
        R = cv2.boxPoints(((x - math.sin(a) * 60, y + math.cos(a) * 60), (200, 380), math.degrees(a)))
        for cx, cy, bw, bd, *_ in c.boxes:
            touch += cv2.rotatedRectangleIntersection(cv2.minAreaRect(R), ((cx, cy), (bw, bd), 0))[0] > 0
    d = [min(seg(q, a, b) for poly in c.route for a, b in zip(poly[:-1], poly[1:])) for q in path] if c.route else [0]
    gd = math.hypot(path[-1][0]-c.goal[0], path[-1][1]-c.goal[1]) if c.goal else -1
    res = dict(field=field, case=case, state=p.liner.state, msg=p.liner.msg, t=round(time.time()-t0, 1), max_off=round(max(d)), p95=round(float(np.percentile(d, 95))),
               mean=round(float(np.mean(d)), 1), goal_d=round(gd), hits=w.field.hits, touch=touch, counts=p.liner.counts, off=p.cfg["line"]["cross_offset_mm"], events=ev)
    (P / f"{tag}.json").write_text(json.dumps(res, indent=1))
    img = c.tex.copy()
    for a, b in zip(path[:-1], path[1:]): cv2.line(img, c.p(*a), c.p(*b), (255, 0, 255), 3)
    cv2.imwrite(str(P / f"{tag}.jpg"), img)
    try:
        import csv
        with open(P / f"{tag}.csv", "w", newline="") as f:
            cols = ["t","event","state","travel","yaw","l","r","alpha","tx","ty","entry_x","solid","exits","stem","markers","end","obst","bends","deg","msg","slip","boost","true"]
            q = csv.DictWriter(f, cols, extrasaction="ignore"); q.writeheader(); q.writerows(p.liner.trace)
    except Exception as e: print(e)
    res['cpu'] = round(time.process_time() / (time.time() - t0), 2)
    print(json.dumps({k: v for k, v in res.items() if k != "events"})); sys.stdout.flush(); os._exit(0)
import logging; logging.disable(logging.WARNING)
asyncio.run(main())
