import asyncio, time, math, sys, logging
sys.path.insert(0, "/path/to/repo/pi")
import collect
logging.basicConfig(level=logging.INFO, format="%(message)s")

class World:
    def __init__(s, gain):          # gain: deg/s of yaw per % of real track power above stall
        s.yaw = 0.0; s.dist = 275.0; s.cmd = (0, 0); s.last = time.time(); s.gain = gain
        s.bearing = -14.0           # ball direction, deg (negative = left)
    def step(s):
        now = time.time(); dt = now - s.last; s.last = now
        l, r = s.cmd
        real = lambda c: 0 if c == 0 else math.copysign(40 + 0.6 * abs(c), c)
        turn = (real(l) - real(r)) / 2
        if abs(turn) > 45: s.yaw += s.gain * (abs(turn) - 45) * math.copysign(1, turn) * dt
        fwd = (real(l) + real(r)) / 2
        if abs(fwd) > 45 and abs(turn) < 1: s.dist -= 4 * (abs(fwd) - 45) * math.copysign(1, fwd) * dt
    def x(s): return 0.5 + (s.bearing - s.yaw) / 69.0

class P:
    def __init__(s, w):
        s.w = w
        s.cfg = {"collect": dict(collect.DEFAULTS, pickup={"u": 0.5, "v": 0.8, "dist_mm": 200}), "poses": {}}
        s.last_tel = {"rl": [1, 1], "yb": 1, "mot": {"ok": 1, "mv": 12500, "ma": 1500}, "out": [64, 64, 0, 0]}
        s.last_tel_time = time.time(); s.info = None
        p = s
        class Link:
            async def request(self, cmd, retries=0):
                t = cmd.split()
                if t[0] == "DRIVE": w.step(); w.cmd = (int(t[1]), int(t[2]))
                p.last_tel_time = time.time()
                await asyncio.sleep(0.005)
                return True, ""
        s.link = Link()
        class Cam: K = [500, 500, 320, 240]; w = 640
        class V:
            cam = Cam()
            def targets(self):
                w.step(); x = w.x()
                if not 0.02 < x < 0.98: return [], None
                return [{"id": 1, "x": x, "y": 0.8, "r": 30, "dist": w.dist, "color": "blue", "miss": 0}], None
            def snapshot(self): w.step(); return {"t": time.time()}
        s.vision = V()

async def run(gain):
    w = World(gain); p = P(w)
    async def tick():
        while True: w.step(); await asyncio.sleep(0.005)
    tk = asyncio.ensure_future(tick())
    c = collect.Collector(p)
    ok, why = await c.start(1, "approach"); assert ok, why
    while c.active(): await asyncio.sleep(0.05)
    tk.cancel()
    print(f"gain {gain}: state={c.state} msg={c.msg!r} learned turn_pct={c.learned.get('turn_pct')} yaw={w.yaw:.1f} dist={w.dist:.0f}")

if __name__ == "__main__":
  for g in (8, 30):
      asyncio.run(run(g))
