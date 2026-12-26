# the lines the Pi sends for a show: lines.py <pi> <music> <song> <out.txt> [seconds]
import sys, pathlib, json; sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
import shows, beats
M = pathlib.Path(sys.argv[2]); d = beats.load(next((M/"beats").glob("f_*.npz"))); L = json.loads((M/"beats/looks.json").read_text()); d["dance"], d["palette"] = L[next(k for k in L if k[0] == "f")]
h = json.loads((M/"shows"/f"{sys.argv[3]}.json").read_text("utf-8")); h.update(look="video", offset=0, style="sharp"); s = shows.Show(h, d, M/"shows"/h["bin"]); r = shows.Runner(); r.sharp = True; t = 0; n = 0
with open(sys.argv[4], "w", encoding="utf-8", newline="\n") as f:
    while t < min(float(sys.argv[5]) if len(sys.argv) > 5 else 12, d["meta"]["len"] - .5):
        x, y = r.lines(100 + t, "k", d, t, True, 70, s)
        for l in x + y: f.write(f"{round(t*1000)} {l}\n"); n += 1
        t += .05
print(n, "lines")
