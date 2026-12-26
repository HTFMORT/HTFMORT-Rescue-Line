# damaged lines: nothing may crash, and afterwards a good show must work. Needs core_f.dll = core.cpp with checks for every array and shift (build.sh ... fuzz)
import sys, random; sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
from core import Core; import json, pathlib, beats, shows, os
M = pathlib.Path(sys.argv[2]); d = beats.load(next((M / "beats").glob("f_*.npz"))); d["dance"] = 2; d["palette"] = 4; h = json.loads(next((M / "shows").glob("*.json")).read_text("utf-8")); s = shows.Show(h, d, M / "shows" / h["bin"])
c = Core(os.path.join(os.path.dirname(os.path.abspath(__file__)), "core_f.dll")); r = shows.Runner(); rnd = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 1); t = 0; n = 0; NUM = ["-1", "0", "99999999999", "-99999999999", "2147483647", "-2147483648", "1e9", "x", "", "320", "25", "nan"]
while t < min(46, d["meta"]["len"] - 1):
    a, b = r.lines(100 + t, "k", d, t, True, 70, s)
    for l in a + b:
        k = rnd.random()
        if k < .35:
            q = list(l)
            for _ in range(rnd.randint(1, 5)): i = rnd.randrange(1, len(q)); q[i] = chr(rnd.randrange(32, 127))
            l = "".join(q)
        elif k < .5: l = l[:rnd.randrange(2, len(l) + 1)]
        elif k < .7:
            q = l.split(" ")
            if len(q) > 1: q[rnd.randrange(1, min(len(q), 40))] = rnd.choice(NUM)
            l = " ".join(q)
        elif k < .75: l = l + l
        c.line(l); n += 1
        if k > .97: c.line(rnd.choice(["FP -1", "FP", "FY", "FZ", "FI", "FP 1 0 1", "FY 3 1 0 500 1 1 1 0 0 1 1 0", "FI 5 0 0 !!", "FJ 5 0 1 900 0 100 /9j/AAAA", "FJ 5 0 9 99999 0 -1 x", "FJ 7 1 2 1100 0 100 AAAA", "FM -1"]))
    c.run(rnd.choice([1, 20, 50, 50, 90])); t += .05
print("lines", n, "survived"); c.d.start(); r = shows.Runner(); t = 8.0; seen = 0
while t < min(20, d["meta"]["len"] - 1):
    for q in r.lines(200 + t, "k", d, t, True, 70, s): [c.line(l) for l in q]
    c.run(50); t += .05; seen += c.info(2)
print("afterwards a good show works:", "ok" if c.info(7) and (seen > 60 or not s.cards) else "FAIL", seen)
