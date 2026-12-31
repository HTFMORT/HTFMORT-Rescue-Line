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
if case == "real" and os.environ.get("NOW"):      # camera place and settings of the robot on Dec 30, 01:00
    camera.SimWorld.CAM_POS = (-0.0678, 0.083, 0.1795)
    L.clear(); L.update(json.loads((HERE / "robot_now.json").read_text(encoding="utf-8")))
    L.update(yaw_deg=0.0, roll_deg=0.0, record=False, cross_offset_mm=float(os.environ.get("OFFSET", -10)))
    for k in ("black_max_v", "green_h", "green_s", "green_v", "red_h", "silver_s", "silver_hi"): L.pop(k, None)     # (colours of the simulator's own light)
    L.update({k: v for k, v in rc.items() if k in ("black_max_v", "green_h", "green_s", "green_v")})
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
            self.yaw -= w * dt; self.dist = getattr(self, 'dist', 0.0) + v * float(os.environ.get('ESLIP', 1)) * dt * 1000
            if stk and v == 0 and not getattr(self, 'rolling', False): tl = tr_ = 0.0
            else: tl, tr_ = tv(l), tv(r)
            h = w * float(os.environ.get('EHALF', 0.115))                                  # turning: the tracks run at least as fast as the turn needs
            if os.environ.get('ENCGRIP') and not (stk and v == 0): tl, tr_ = v + h, v - h      # tracks that grip: exactly as fast as the robot moves and turns
            if l * r < 0: tl, tr_ = h, -h
            # PIV=35,-30: turning on the spot the real robot moves round a point 35 mm to the turn side and 30 mm behind the middle
            # (28 turns of Dec 30 measured with the camera, creep.py); the left track runs 108 mm per rad to the right, 55 to the left
            pv = os.environ.get('PIV')
            if pv and l * r < 0:
                qx, qy = (float(q) / 1000 for q in pv.split(','))
                tl += abs(w) * .027; tr_ += abs(w) * .027; fw, rt = abs(w) * qx, -w * qy
                self.x += (-math.sin(self.yaw) * fw + math.cos(self.yaw) * rt) * dt; self.y += (math.cos(self.yaw) * fw + math.sin(self.yaw) * rt) * dt
            E = getattr(self, 'encmm', [0.0, 0.0]); self.encmm = [E[0] + tl * dt * 1000, E[1] + tr_ * dt * 1000]
            v *= float(os.environ.get('ESLIP', 1))
            sa = os.environ.get('SLIPAT')                   # SLIPAT=500,300,0.4: 500 mm after the start the tracks slip for 300 mm, only 40 % arrives
            if sa:
                s0, sl, sk = (float(q) for q in sa.split(','))
                if s0 < self.dist < s0 + sl: self.dist -= v * dt * 1000 * (1 - sk); v *= sk
            self.x += -math.sin(self.yaw) * v * dt; self.y += math.cos(self.yaw) * v * dt
            if self.field is not None and self.field.blocked(self.x, self.y):
                self.x, self.y = px, py; self.field.hits += 1
            # KICK=600,150: 600 mm after the start something turns the robot by 150 deg (in 0.7 s; the gyro sees it)
            kk = os.environ.get('KICK')
            if kk:
                km, kd = (float(q) for q in kk.split(','))
                got = getattr(self, 'kicked', 0.0)
                if self.dist > km and got < abs(kd):
                    d = min(abs(kd) - got, abs(kd) / 0.7 * dt); self.kicked = got + d; self.yaw -= math.radians(math.copysign(d, kd))
            self.history.append((time.time(), self.x, self.y, self.yaw)); self.history = self.history[-100:]
    camera.SimWorld.step = step
_stel = server.SimLink._tel
def _simtel(self):
    d = _stel(self); w = getattr(self, 'world', None); ms = d['ms']
    if ms - getattr(self, 'encread', -999) >= int(os.environ.get('ENCMS', 100)):
        self.encread = ms; k = float(os.environ.get('ESCALE', 1)) / 0.0859; which = os.environ.get('ENC', 'both'); E = getattr(w, 'encmm', [0, 0])
        # ENCDIE=600,right: from 600 mm on that cable is off (left, right, both). ENCLOSE=right,0.3: it loses all but 30 % of its counts
        die, lose = (os.environ.get('ENCDIE') or '1e9,').split(','), (os.environ.get('ENCLOSE') or ',1').split(',')
        old = getattr(self, 'encold', E); F = getattr(self, 'encsum', [0.0, 0.0]); self.encold = list(E)
        for i, nm in enumerate(('left', 'right')):
            if getattr(w, 'dist', 0) > float(die[0]) and die[1] in (nm, 'both'): continue
            F[i] += (E[i] - old[i]) * (float(lose[1]) if lose[0] == nm else 1)
        self.encsum = F
        self.encshown = [int(F[0] * k) * (-1 if os.environ.get('ENCNEG') else 1) if which in ('both', 'left') else 0, -int(F[1] * k) if which in ('both', 'right') else 0, 0, 0]
    return dict(d, enc=self.encshown)
server.SimLink._tel = _simtel

def seg(p, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]; LL = dx*dx+dy*dy
    t = 0 if LL == 0 else max(0, min(1, ((p[0]-a[0])*dx+(p[1]-a[1])*dy)/LL))
    return math.hypot(p[0]-a[0]-t*dx, p[1]-a[1]-t*dy)

def way_back(route, poses):
    """mm that it drove back along its own route, pointing back (the longest piece)"""
    segs = []; L = 0.0
    for poly in route[:1]:
        for (x0, y0), (x1, y1) in zip(poly[:-1], poly[1:]):
            l = math.hypot(x1 - x0, y1 - y0)
            if l > 0: segs.append((x0, y0, (x1 - x0) / l, (y1 - y0) / l, l, L)); L += l
    s = 0.0; top = 0.0; worst = 0.0; start = None
    for x, y, a in poses:
        best = None
        for x0, y0, ux, uy, l, s0 in segs:
            k = max(0.0, min(l, (x - x0) * ux + (y - y0) * uy)); d = math.hypot(x - x0 - k * ux, y - y0 - k * uy)
            if d < 70 and abs(s0 + k - s) < 250 and (best is None or d < best[0]): best = (d, s0 + k, -math.sin(a) * ux + math.cos(a) * uy)
        if best is None: start = None; continue
        s = best[1]
        if best[2] < -0.6:
            start = s if start is None else max(start, s); worst = max(worst, start - s)
        else: start = None
    return round(worst)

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
            cols = ["t","event","state","travel","yaw","l","r","alpha","tx","ty","entry_x","solid","exits","stem","markers","end","obst","bends","deg","msg","slip","boost","true","ev","enc","gy"]
            q = csv.DictWriter(f, cols, extrasaction="ignore"); q.writeheader(); q.writerows(p.liner.trace)
    except Exception as e: print(e)
    res['back'] = way_back(c.route, poses)
    res['cpu'] = round(time.process_time() / (time.time() - t0), 2)
    print(json.dumps({k: v for k, v in res.items() if k != "events"})); sys.stdout.flush(); os._exit(0)
import logging; logging.disable(logging.WARNING)
asyncio.run(main())
