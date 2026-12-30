"""Calibration measured on the recorded real runs.  recordings.py <pi folder> <old pi folder or -> [folder with rl3, rl4, rl5]
1. Old and new linevision.py must see exactly the same in every recorded picture (only with an old pi folder).
2. Black and red calibrated on ONE picture, then used for the whole recording: is the line found as often as with Mohamed's own values?"""
import glob, importlib.util, json, math, os, pathlib, re, sys
import cv2, numpy as np
D = sys.argv[3] if len(sys.argv) > 3 else str(pathlib.Path(__file__).resolve().parent.parent / "line" / "real-robot")
f = 320 / math.tan(math.radians(34.5)); K = [f, f, 320, 240]
def load(d, n):
    s = importlib.util.spec_from_file_location(n, os.path.join(d, "linevision.py")); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
def frames(p):
    b, i, F = open(p, "rb").read(), 0, []
    while (a := b.find(b"\xff\xd8\xff", i)) >= 0:
        h = b[max(0, a - 200):a]; n = int(re.findall(rb"(?i)content-length:\s*(\d+)", h)[-1]); F.append((float(re.findall(rb"(?i)x-t:\s*([\d.]+)", h)[-1]), b[a:a + n])); i = a + n
    return F
new = load(sys.argv[1], "new"); old = load(sys.argv[2], "old") if sys.argv[2] != "-" else None
cl = lambda o: json.dumps(o, default=lambda x: x.tolist() if hasattr(x, "tolist") else str(x), sort_keys=True)
for p in sorted(glob.glob(D + "/rl*/*/rec.mjpg")):
    run, cfg = p.replace("\\", "/").split("/")[-2], json.load(open(os.path.join(os.path.dirname(p), "settings.json")))
    F = [(t, cv2.imdecode(np.frombuffer(j, np.uint8), 1)[:, :640]) for t, j in frames(p)]
    if old:
        a, b = old.LineVision(cfg), new.LineVision(cfg)
        print(run, len(F), "pictures,", sum(cl(a.process(i, None, K, t, k)) != cl(b.process(i, None, K, t, k)) for k, (t, i) in enumerate(F)), "seen differently")
    F = F[::3]
    def go(c):
        lv = new.LineVision(c); return [bool(lv.process(i, None, K, t, k).get("entry")) for k, (t, i) in enumerate(F)]
    base = go(cfg); print(f"   his values {cfg['black_ratio']} {cfg['black_max_v']}: line in {sum(base)} of {len(F)}"); lv, n = new.LineVision(cfg), 0
    for t, i in F[::max(1, len(F) // 12)]:
        ok, why, r = lv.calibrate_black(i, K)
        if ok and not r["warn"] and n < 4:
            n += 1; x = go(dict(cfg, black_ratio=r["black_ratio"], black_max_v=r["black_max_v"])); print(f"   calibrated at {t:.1f} s {r['black_ratio']} {r['black_max_v']}: line in {sum(x)}, same as his in {sum(a == b for a, b in zip(base, x))}")
