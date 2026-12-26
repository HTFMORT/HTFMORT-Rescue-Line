import sys, pathlib, json; sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
import shows, beats
M = pathlib.Path(sys.argv[2]); d = beats.load(next((M/"beats").glob("f_*.npz"))); L = json.loads((M/"beats/looks.json").read_text()); d["dance"], d["palette"] = L[next(k for k in L if k[0] == "f")]
h = json.loads((M/"shows/Party.json").read_text("utf-8")); h["lines"] = shows.parse(h["text"])[0]; h.update(look="scenes", offset=0, style=sys.argv[4]); s = shows.Show(h, d, M/"shows"/h["bin"]); r = shows.Runner(); r.sharp = True; t = 0
print([(c["scene"], round(c["t"],1)) for c in s.cues], "moved", s.moved, "after", s.after)
with open(sys.argv[3], "w", encoding="utf-8", newline="\n") as f:
    while t < d["meta"]["len"] - .5:
        x, y = r.lines(100 + t, "k", d, t, True, 70, s)
        for l in x + y: f.write(f"{round(t*1000)} {l}\n")
        t += .05
