# 2D robot (tracks), ball on the floor, camera with delay + the real vision Tracker.
import asyncio, sys, time, math, random, importlib.util, logging
sys.path.insert(0, "/path/to/repo/pi")
import vision
src = sys.argv[1]
spec = importlib.util.spec_from_file_location("collect", src); C = importlib.util.module_from_spec(spec); spec.loader.exec_module(C)
logging.basicConfig(level=logging.WARNING)
W, H, FPS, LAT, HFOV = 640, 480, 10, 0.15, 69.0
import os
TRACK_W, SPEED_PER_PCT, STALL, SKID = 160.0, 6.0, float(os.environ.get("STALL", 42)), float(os.environ.get("SKID", 0.55))

class Robot:
    def __init__(s, ball_xy):
        s.x = s.y = 0.0; s.th = 0.0; s.cmd = (0, 0); s.vl = s.vr = 0.0
        s.bx, s.by = ball_xy; s.hist = []; s.last = time.time(); s.trace = []
    def real(s, c): return 0 if c == 0 else math.copysign(40 + 0.6 * abs(c), c)
    def track(s, c):
        r = s.real(c); return math.copysign(max(0.0, abs(r) - STALL) * SPEED_PER_PCT, r)
    def step(s):
        now = time.time(); dt = now - s.last; s.last = now
        tl, tr = s.track(s.cmd[0]), s.track(s.cmd[1])
        a = min(1, dt / 0.12)                      # motor + chassis lag, coasting
        s.vl += (tl - s.vl) * a; s.vr += (tr - s.vr) * a
        v = (s.vl + s.vr) / 2; w = (s.vl - s.vr) / TRACK_W * SKID     # rad/s, + = clockwise (right)
        s.th += w * dt; s.x += v * math.sin(s.th) * dt; s.y += v * math.cos(s.th) * dt
        s.hist.append((now, s.x, s.y, s.th)); s.hist = s.hist[-300:]
    def view(s, t):
        for ts, x, y, th in reversed(s.hist):
            if ts <= t: break
        else: x, y, th = s.x, s.y, s.th
        dx, dy = s.bx - x, s.by - y
        bearing = math.degrees(math.atan2(dx, dy) - th)
        bearing = (bearing + 180) % 360 - 180
        dist = math.hypot(dx, dy) - 60          # camera ~60 mm behind the robot front
        return bearing, dist

class Vision:
    def __init__(s, rb):
        s.rb = rb; s.tr = vision.Tracker(); s.snap = None
        class Cam: K = [500, 500, 320, 240]; w = W
        s.cam = Cam()
    async def run(s):
        while True:
            now = time.time(); b, d = s.rb.view(now - LAT)
            u = 0.5 + b / HFOV + random.gauss(0, 0.004)
            v = min(0.97, 0.45 + 60.0 / max(d, 60))
            w = (s.rb.vl - s.rb.vr) / TRACK_W * SKID
            dets = []
            if 0.03 < u < 0.97 and d > float(os.environ.get("HIDE", 80)) and abs(math.degrees(w)) < 150 and random.random() > 0.08:
                dets = [{"x": u * W, "y": v * H, "r": max(12, 9000 / d), "Z": d + random.gauss(0, 6), "D": 40, "color": "blue", "cover": 0.8, "src": "sim"}]
            s.tr.update(dets, 3, now)
            s.snap = {"t": now, "tracks": {k: dict(t) for k, t in s.tr.tracks.items()}}
            await asyncio.sleep(1 / FPS)
    def snapshot(s): return s.snap
    def targets(s):
        if not s.snap: return [], None
        return [{"id": t["id"], "x": t["x"] / W, "y": t["y"] / H, "r": t["r"], "dist": t["Z"], "color": t["color"], "miss": t["miss"]}
                for t in s.snap["tracks"].values() if t["conf"] and t["miss"] <= 2], (W, H)

class P:
    def __init__(s, rb):
        s.cfg = {"collect": dict(C.DEFAULTS, pickup={"u": 0.5, "v": 0.8, "dist_mm": 200}), "poses": {}}
        s.last_tel = {"rl": [1, 1], "yb": 1, "mot": {"ok": 1, "mv": 12500, "ma": 1500}, "out": [64, 64, 0, 0]}
        s.last_tel_time = time.time(); s.info = None; p = s
        class Link:
            async def request(self, cmd, retries=0):
                t = cmd.split(); await asyncio.sleep(0.004)
                if t[0] == "DRIVE": rb.step(); rb.cmd = (int(t[1]), int(t[2]))
                p.last_tel_time = time.time(); return True, ""
        s.link = Link(); s.vision = Vision(rb)

async def run(ball, seed, verbose=False):
    random.seed(seed)
    rb = Robot(ball); p = P(rb)
    async def tick():
        while True: rb.step(); await asyncio.sleep(0.004)
    tasks = [asyncio.ensure_future(tick()), asyncio.ensure_future(p.vision.run())]
    await asyncio.sleep(0.6)
    tg, _ = p.vision.targets()
    c = C.Collector(p); ok, why = await c.start(tg[0]["id"], "approach"); assert ok, why
    t0 = time.time(); msgs = []; last = None
    while c.active():
        if c.msg != last: last = c.msg; msgs.append(f"{time.time()-t0:5.1f}s {c.msg}  [cmd {rb.cmd}]")
        await asyncio.sleep(0.02)
    for t in tasks: t.cancel()
    b, d = rb.view(time.time())
    if verbose: print("\n".join(msgs[:60]))
    return c.state == "done", time.time() - t0, c.msg, b, d

async def main():
    balls = [(-150, 650), (200, 800), (-300, 900), (100, 1100)]
    verbose = "-v" in sys.argv
    for ball in balls:
        res = [await run(ball, s, verbose and s == 0 and ball == balls[0]) for s in range(3)]
        ok = sum(r[0] for r in res)
        print(f"  ball at {ball}: {ok}/3 done, avg {sum(r[1] for r in res)/3:4.1f} s, end bearing/dist {[(round(r[3]), round(r[4])) for r in res]} {set(r[2] for r in res if not r[0]) or ''}")
asyncio.run(main())
