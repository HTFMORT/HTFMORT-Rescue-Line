# flashes of the whole strip, with the show and without it. ledflash.py <pi folder> <music folder> <song>
import sys, pathlib, json; sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
import numpy as np, beats, shows; from core import Core
M = pathlib.Path(sys.argv[2]); d = beats.load(next((M / "beats").glob("f_*.npz"))); L = json.loads((M / "beats/looks.json").read_text()); d["dance"], d["palette"] = L[next(k for k in L if k[0] == "f")]
h = json.loads((M / "shows" / f"{sys.argv[3]}.json").read_text("utf-8")); h.update(dict(a.split("=") for a in sys.argv[4:] if "=" in a)); h["mix"] = int(h["mix"]); s = shows.Show(h, d, M / "shows" / h["bin"]); end = d["meta"]["len"]; print("bpm", d["meta"].get("bpm"))
def count(y, top, dark):                                           # up then down = one flash; WCAG: change of >=10 % of full, dark side below 80 %
    lo = hi = y[0]; T = []; up = 0
    for i, v in enumerate(y):
        hi = max(hi, v); lo = min(lo, v)
        if up <= 0 and v > lo + max(.1 * top, .25 * lo) and lo < dark * top: up = 1; T.append(i / 40); hi = v
        elif up >= 0 and v < hi - max(.1 * top, .2 * hi): up = -1; lo = v
    k = max(range(len(T)), key=lambda i: sum(T[i] <= q < T[i] + 1 for q in T), default=0)
    return max((sum(a <= q < a + 1 for q in T) for a in T), default=0), [round(q, 2) for q in T[k:k + 5]]
def rate(y, top):                                                  # the average, as tests/beat/lights/flash.py counts it
    lo = hi = y[0]; n = d = 0
    for v in y:
        hi = max(hi, v); lo = min(lo, v)
        if d <= 0 and v > lo + max(.1 * top, .25 * lo): d = 1; n += 1; hi = v
        elif d >= 0 and v < hi - max(.1 * top, .2 * hi): d = -1; lo = v
    return n / (len(y) / 40)
for name in ("show", "no show"):
    c = Core(); r = shows.Runner() if name == "show" else None; D = beats.Dancer(); t = 0.0; Q = []
    while t < end:
        for l in (sum(map(list, r.lines(100 + t, "k", d, t, True, 70, s)), []) if r else D.lines(100 + t, "k", d, t, True, 70)): c.line(l)
        for _ in range(2): c.run(25); t += .025; Q.append(c.led(120, 150))
    q = np.array(Q) @ [.2126, .7152, .0722]
    for part, a, b in (("whole strip", 0, 120), ("LED 0-29", 0, 30), ("LED 30-59", 30, 60), ("LED 60-89", 60, 90), ("LED 90-119", 90, 120)):
        y = q[:, a:b].mean(1); print(f"{name:8s} {part:12s} average {rate(y, np.percentile(y, 99)):.1f}/s, against full 255:", count(y, 255, .8), "| against this song's own brightest:", count(y, np.percentile(y, 99), .8))
