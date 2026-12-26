# the sharp video on the robot's own program: which picture is on the screen, how late, how many a second. t_sharp.py <pi> <music> <song> [n ms of the robot's time that a line is late]
import sys, pathlib, json; sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
import numpy as np, cv2, shows, beats; from core import Core; from PIL import Image
M = pathlib.Path(sys.argv[2]); d = beats.load(next((M/"beats").glob("f_*.npz"))); L = json.loads((M/"beats/looks.json").read_text()); d["dance"], d["palette"] = L[next(k for k in L if k[0] == "f")]
h = json.loads((M/"shows"/f"{sys.argv[3]}.json").read_text("utf-8")); h.update(look="video", offset=0, style="sharp"); s = shows.Show(h, d, M/"shows"/h["bin"]); B = open(s.bin, "rb").read(); a = s.sharp
J = [cv2.resize(cv2.cvtColor(cv2.imdecode(np.frombuffer(B[a[i]:a[i+1]], np.uint8), 1), cv2.COLOR_BGR2RGB), (80, 60), interpolation=cv2.INTER_AREA).astype(np.float32) for i in range(len(a)-1)]
c = Core(); r = shows.Runner(); t = 0.0; seen = []; late = []; mixd = 0; n = 0; err = []
while t < d["meta"]["len"] - .5:
    x, y = r.lines(100 + t, "k", d, t, True, 70, s)
    for l in x + y: c.line(l)
    for _ in range(5):
        c.run(10); t += .01
        if t < 1.5: continue
        im = cv2.resize(c.rgb(), (80, 60), interpolation=cv2.INTER_AREA).astype(np.float32); k0 = int(t * 10); K = range(max(0, k0 - 6), min(len(J), k0 + 3))
        E = [(np.abs(im[4:26] - J[k][4:26]).mean(), np.abs(im[34:56] - J[k][34:56]).mean()) for k in K]; u, v = min(range(len(E)), key=lambda i: E[i][0]), min(range(len(E)), key=lambda i: E[i][1]); n += 1
        if u != v: mixd += 1
        else: seen.append(K[u]); late.append(t - K[u] / 10); err.append(E[u][0])
print(f"different pictures shown {len(set(seen))} of {int((t-1.5)*10)}, on the screen {1000*np.median(late):.0f} ms after their time (0-100 = right), worst {1000*max(late):.0f}; two pictures at once in {100*mixd/n:.0f} % of the moments; colour error {np.mean(err):.1f} of 255")
