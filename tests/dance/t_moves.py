# the moves of whole songs on a robot that turns and drives as slowly as the real one (memory: measured 2026-12-26), at every level. t_moves.py <pi folder>
import sys, asyncio, time as T, types, math; sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
import numpy as np, dance, audio, beats
now = [1000.0]; dance.time = types.SimpleNamespace(monotonic=lambda: now[0], time=lambda: now[0])
dance.asyncio = types.SimpleNamespace(ensure_future=lambda c: c.close() if hasattr(c, "close") else None, sleep=None)
def song(bpm, sec, seed):
    b = np.arange(.4, sec, 60 / bpm, dtype=np.float32); r = np.random.default_rng(seed); return {"beats": b, "energy": np.clip(55 + 40 * np.sin(np.arange(len(b)) / 23) + r.normal(0, 6, len(b)), 0, 100).astype(np.uint8), "strong": np.full(len(b), 80, np.uint8), "meta": {"one": int(r.integers(4)), "bpm": bpm, "seed": seed, "len": sec}}
P = {n: {"taught": True, "servos": s} for n, s in {"shoulder_pick": {"shoulder": 164}, "shoulder_carry": {"shoulder": 103}, "claw_open": {"claw_l": 174, "claw_r": 60}, "claw_closed": {"claw_l": 83, "claw_r": 130}}.items()}
class Link:
    def __init__(s): s.t = [0, 0]; s.c = 0; s.sv = [-1] * 16; s.n = 0; s.sv[0], s.sv[7], s.sv[4] = 103., 174., 60.; s.cur = {0: 103., 7: 174., 4: 60.}
    def fire(s, c):
        a = c.split(); s.n += len(c) + 14
        if a[0] == "DRIVE": s.t = [float(a[1]), float(a[2])]; s.c = now[0]
        else: s.sv[int(a[1])] = float(a[2])
    async def request(s, c, retries=0): pass
def go(d, lv, tr, ar, turn=1.0, uneven=0.06, sign=-1):
    L = Link(); p = types.SimpleNamespace(cfg={"poses": P, "servos": [{"id": "shoulder", "ch": 0, "min": 0, "max": 180}, {"id": "claw_l", "ch": 7, "min": 0, "max": 180}, {"id": "claw_r", "ch": 4, "min": 0, "max": 180}], "imu": {"yaw_sign": sign}, "dance": {"wild": lv, "shift": 0}}, link=L, last_tel_time=0, push=lambda m: None, liner=types.SimpleNamespace(active=lambda: False), collector=types.SimpleNamespace(active=lambda: False, state="idle"))
    D = dance.Dance(p); t0 = now[0]; p.audio = types.SimpleNamespace(heard=lambda: ("s", "k", d, now[0] - t0, 70, None)); act = [0., 0.]; x = y = yaw = 0.; v = w = 0.; far = 0; swing = 0; starts = []; rev = []; last = [0, 0]; tz = [-9, -9]; both = 0; sh = []; cl = []; vmax = 0; prev = 103.; yaws = []; spins = 0; on = 0; busy_sh = 0
    tel = {"rl": [1, 1], "vb": 12000, "yb": 1, "srv": {"ok": 1, "mv": 6000, "ma": 500}}; k = 0; asyncio.run(prep(D, p, tel, L, tr, ar))
    while now[0] - t0 < d["meta"]["len"] - .1:
        now[0] += .01; k += 1; t = now[0] - t0
        if k % 10 == 0: p.last_tel = {**tel, "imu": {"ok": 1, "yaw": round(dance._wrap(sign * yaw + 121.7) * 10), "pit": 0, "rol": 0}, "sv": L.sv}; p.last_tel_time = now[0]
        if k % 2 == 0: D.alive = now[0]; D._tick(now[0], k // 2); assert D.on(), D.msg
        g = [L.t[i] if now[0] - L.c < .4 else 0 for i in (0, 1)]; real = []
        for i in (0, 1):
            act[i] += max(-4, min(4, g[i] - act[i])); a = act[i]; real.append(0 if abs(a) < .5 else math.copysign(40 + .6 * abs(a), a))
            s = np.sign(real[i])
            if s and s != last[i]:
                if last[i] and s == -last[i]: rev.append(now[0] - tz[i])
                last[i] = s
            if s: tz[i] = now[0]
        if any(real) and not on and i: starts.append(t)
        on = any(real); r = real[1] * (1 - uneven) if real[1] > 0 else real[1]; m = (real[0] + r) / 2; df = (real[0] - r) / 2                      # the right track is a little weaker forward
        vt = math.copysign(max(0, abs(m) - 36) * 6.5, m); wt = math.copysign(max(0, abs(df) - 12) * .8 * turn, df)     # mm/s, deg/s
        v += (vt - v) * .12; w += (wt - w) * .12; yaw += w * .01; x += v * .01 * math.sin(math.radians(yaw)); y += v * .01 * math.cos(math.radians(yaw)); far = max(far, math.hypot(x, y)); yaws.append(yaw)
        if ar:
            c0 = L.sv[0]; q = max(-2.4, min(2.4, c0 - L.cur[0])); L.cur[0] += q; sh.append(L.cur[0]); vmax = max(vmax, abs(sh[-1] - sh[-7]) / .06 if k > 400 else 0); cl += [(L.sv[7] - 83) / 91, (L.sv[4] - 130) / -70] if k > 400 else []
            if abs(q) > .05 and on and k > 400: both += 1
    b = d["beats"]; h = 60 / d["meta"]["bpm"] / 2; e = [min(abs(s + 0.0 - q) for q in np.concatenate([b, b + h])) for s in starts]; S = D.pl[1]; dn = {}
    for q in S: dn[q[4]] = dn.get(q[4], 0) + 1
    return dict(far=round(far), end=round(math.hypot(x, y)), yaw=round(dance._wrap(yaw)), kinds=dn, first=round(1000 * float(np.median([min((s - q for q in np.concatenate([b, b + h])), key=abs) for s in starts]))) if starts else None, gap=round(1000 * min(rev)) if rev else None, kB=round(L.n / d["meta"]["len"] / 1000, 2), arm=(round(min(sh), 1), round(max(sh), 1), round(vmax)) if ar else None, claws=(round(min(cl), 2), round(max(cl), 2)) if ar else None, together=both, spun=round((max(yaws) - min(yaws))))
async def prep(D, p, tel, L, tr, ar):
    p.last_tel = {**tel, "imu": {"ok": 1, "yaw": 1217, "pit": 0, "rol": 0}, "sv": L.sv}; p.last_tel_time = now[0]; D._run = lambda: types.SimpleNamespace(done=lambda: False, close=lambda: None); D.task = types.SimpleNamespace(done=lambda: False); r = await D.set(tr, ar); assert r[0], r
for bpm in (72, 100, 128, 174, 200):
    d = song(bpm, 150, bpm)
    for lv in (1, 3, 5): print(bpm, "bpm level", lv, "tracks      ", go(d, lv, True, False))
    print(bpm, "bpm level 5 both        ", go(d, 5, True, True)); print(bpm, "bpm level 5 arm + claws ", go(d, 5, False, True))
d = song(128, 150, 9); print("turns twice as well", go(d, 5, True, False, 2.0)); print("turns badly", go(d, 5, True, False, .5)); print("one track 15 % weaker", go(d, 5, True, False, 1, .15)); print("gyro counts the other way", go(d, 3, True, False, sign=1))
