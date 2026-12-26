import asyncio, sys, time, math, random, importlib.util, logging
sys.path.insert(0, "/path/to/repo/pi")
import vision
src = sys.argv[1]
spec = importlib.util.spec_from_file_location("collect", src); C = importlib.util.module_from_spec(spec); spec.loader.exec_module(C)
logging.basicConfig(level=logging.WARNING)
W, H, FPS, LAT = 640, 480, 15, 0.07

class Robot:
    def __init__(s, gain, bearing):
        s.yaw = 0.0; s.rate = 0.0; s.dist = 260.0; s.cmd = (0, 0); s.gain = gain; s.bearing = bearing
        s.hist = []; s.last = time.time()
    def step(s):
        now = time.time(); dt = now - s.last; s.last = now
        l, r = s.cmd
        real = lambda c: 0 if c == 0 else math.copysign(40 + 0.6 * abs(c), c)
        turn = (real(l) - real(r)) / 2
        target = s.gain * (abs(turn) - 45) * math.copysign(1, turn) if abs(turn) > 45 else 0.0
        s.rate += (target - s.rate) * min(1, dt / 0.08)          # motor + chassis lag / coasting
        s.yaw += s.rate * dt
        fwd = (real(l) + real(r)) / 2
        if abs(fwd) > 45 and abs(turn) < 1: s.dist -= 3 * (abs(fwd) - 45) * math.copysign(1, fwd) * dt
        s.hist.append((now, s.yaw, s.dist)); s.hist = s.hist[-200:]
    def seen(s, t):          # what the camera saw LAT seconds ago
        for ts, y, d in reversed(s.hist):
            if ts <= t: return y, d
        return s.yaw, s.dist

class Vision:
    def __init__(s, rb):
        s.rb = rb; s.tr = vision.Tracker(); s.snap = None
        class Cam: K = [500, 500, 320, 240]; w = W
        s.cam = Cam()
    async def run(s):
        while True:
            now = time.time(); yaw, dist = s.rb.seen(now - LAT)
            u = 0.5 + (s.rb.bearing - yaw) / 69.0 + random.gauss(0, 0.003)
            blur = abs(s.rb.rate) > 120
            dets = []
            if 0.03 < u < 0.97 and not blur:
                dets = [{"x": u * W, "y": 0.8 * H, "r": 30, "Z": dist, "D": 40, "color": "blue", "cover": 0.8, "src": "sim"}]
            s.tr.update(dets, 3, now)
            s.snap = {"t": now, "tracks": {k: dict(v) for k, v in s.tr.tracks.items()}}
            await asyncio.sleep(1 / FPS)
    def snapshot(s): return s.snap
    def targets(s):
        if not s.snap: return [], None
        out = []
        for t in s.snap["tracks"].values():
            if not t["conf"] or t["miss"] > 2: continue
            out.append({"id": t["id"], "x": t["x"] / W, "y": t["y"] / H, "r": t["r"], "dist": t["Z"], "color": t["color"], "miss": t["miss"]})
        return out, (W, H)

class P:
    def __init__(s, rb):
        s.cfg = {"collect": dict(C.DEFAULTS, pickup={"u": 0.5, "v": 0.8, "dist_mm": 200}), "poses": {}}
        s.last_tel = {"rl": [1, 1], "yb": 1, "mot": {"ok": 1, "mv": 12500, "ma": 1500}, "out": [64, 64, 0, 0]}
        s.last_tel_time = time.time(); s.info = None; p = s
        class Link:
            async def request(self, cmd, retries=0):
                t = cmd.split()
                await asyncio.sleep(0.004)
                if t[0] == "DRIVE": rb.step(); rb.cmd = (int(t[1]), int(t[2]))
                p.last_tel_time = time.time()
                return True, ""
        s.link = Link(); s.vision = Vision(rb)

async def run(gain, bearing, seed):
    random.seed(seed)
    rb = Robot(gain, bearing); p = P(rb)
    async def tick():
        while True: rb.step(); await asyncio.sleep(0.004)
    tasks = [asyncio.ensure_future(tick()), asyncio.ensure_future(p.vision.run())]
    await asyncio.sleep(0.5)
    tg, _ = p.vision.targets()
    c = C.Collector(p); ok, why = await c.start(tg[0]["id"], "approach"); assert ok, why
    t0 = time.time()
    while c.active(): await asyncio.sleep(0.05)
    for t in tasks: t.cancel()
    return c.state == "done", time.time() - t0, c.msg

async def main():
    for gain, bearing in ((6, -15), (10, -20), (16, 22), (25, -22)):
        res = [await run(gain, bearing, s) for s in range(3)]
        ok = sum(r[0] for r in res)
        fails = {r[2] for r in res if not r[0]}
        print(f"  {gain*19:4.0f} deg/s at 40%, ball {bearing:+d} deg: {ok}/3 done, avg {sum(r[1] for r in res)/3:4.1f} s {fails or ''}")
asyncio.run(main())
