import sys; sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
import beats, pathlib, numpy as np; from core import Core
d = beats.load(next(pathlib.Path(sys.argv[2], "beats").glob("f_*.npz"))); bad = n = 0
for dance in range(0, 10, 3):
    a, b = Core(), Core("old/core.dll"); d["dance"] = dance; d["palette"] = dance; D = beats.Dancer(); t = 0.0
    for c in (a, b): c.line("SONG Test")
    while t < 25:
        for l in (D.lines(1 + t, "k", d, 8 + t, True, 70) if 4 < t < 18 else D.stop()): a.line(l); b.line(l)
        if abs(t - 20) < .02:
            for c in (a, b): c.line("FX love 2400 hu I like you", True)
        a.run(50); b.run(50); t += .05; n += 1; bad += not np.array_equal(a.rgb(), b.rgb())
print("pictures", n, "different from before", bad)
