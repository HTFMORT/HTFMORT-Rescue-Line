# how much work a picture of every scene is, against the dancing face (which runs on the robot today). cost.py <pi folder> <music folder>
import sys, time, pathlib; sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
import beats, shows; from core import Core
d = beats.load(next(pathlib.Path(sys.argv[2], "beats").glob("f_*.npz"))); d["dance"] = 9; d["palette"] = 0; res = {}
for sc in [-1, 1, 2, 3, 4, 5]:
    c = Core(); D = beats.Dancer(); t = 0.0; T = n = b = 0; top = 0
    while t < 9:
        for l in D.lines(1 + t, "k", d, 21 + t, True, 70): c.line(l)
        if sc >= 0 and int(t * 20) % 10 == 0: c.line(f"FP 1 -5 {sc} -1 3fe6d4 ff6fa8 1")
        if sc == 1 and int(t * 20) % 2 == 0: [c.line(f"FI {int(t*20)} {p} 0 " + "d7" * 256 + "/Kc3" * 128) for p in (0, 1)]
        f0, b0 = c.info(3), c.info(5); q = time.perf_counter(); c.run(50); q = time.perf_counter() - q; t += .05
        if t > 1: T += q; n += c.info(3) - f0; b += c.info(5) - b0; top = max(top, q / max(1, c.info(3) - f0))
    res[sc] = T / n * 1000; send = b / n * 8 / 30e6 * 1060; print(f"{'face dances' if sc < 0 else shows.SCENES[sc]:12s} {T/n*1000:5.2f} ms a picture here = {res[sc]/res[-1]:.2f} x the dancing face, sending {send:4.0f} ms")
