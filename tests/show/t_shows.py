# shows.py without a page: lyrics, times, scenes, and all lines through the firmware. t_shows.py <pi folder>
import sys, re; sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
import numpy as np, wave, shows, beats, time
w = wave.open("mat/song.wav"); d = beats.analyse(np.frombuffer(w.readframes(w.getnframes()), "<i2")); d["dance"] = 0; d["palette"] = 3
lrc = open("mat/song.lrc", encoding="utf-8").read(); truth = [float(m[0]) * 60 + float(m[1]) for m in re.findall(r"\[(\d+):(\d+\.\d+)\]", lrc)]
ls, k = shows.parse(lrc); print(k, len(ls)); T = shows.timed(ls, d["meta"]["len"]); print(T[0], T[4])
assert [round(l["t"], 2) for l in T] == [round(t, 2) for t in truth]
pl, k = shows.parse(open("mat/plain.txt", encoding="utf-8").read()); shows.guess(pl, d); e = np.array([l["t"] for l in pl]) - truth; print("guess:", k, "error median %.2f s, worst %.2f s" % (np.median(abs(e)), abs(e).max()), np.round(e, 1))
a, k = shows.parse("[00:01.00]<00:01.00>One <00:01.50>two <00:02.00>three\n[00:03.00]\n[00:05.00][00:09.00]again and again"); print(k, shows.timed(a, 20)); assert k == "words" and len([l for l in a if l["w"]]) == 3
a, k = shows.parse("WEBVTT\n\n00:01.000 --> 00:03.000\nHello <i>you</i>\n\n2\n00:00:04,500 --> 00:00:06,000\nline two\n"); print(k, shows.timed(a, 20)); assert len(a) == 2
a, k = shows.parse("[00:10.00]" + "this is a very long line of a song that never ends and goes on " * 2 + "\n[00:20]end"); T = shows.timed(a, 30); print([(l["t"], l["end"], len(" ".join(l["w"]))) for l in T])
for bad in ("", "\n\n", "[00:00.00]", "[ti:x]", "\u202e\u0000<<<>>> [99:99.99]", "x" * 5000): r, k = shows.parse(bad); shows.timed(r, 10); shows.guess([l for l in r if "part" not in l], d) if r and k == "none" else 0
for look in shows.LOOKS:
    for mix in range(3): print(look, mix, " ".join(f"{shows.SCENES[c['scene']]}{'!' if c['led'] < 0 else ''}@{c['t']:.0f}" for c in shows.direct(d, shows.timed(ls, 49), mix, look, {"n": 480, "shift": 0, "loop": False} if mix else None)))
m = np.abs(np.sin(np.arange(200) * 1.6)); c = shows.calm(m); print("flicker before %.2f after %.2f" % (np.abs(np.diff(m)).mean(), np.abs(np.diff(c)).mean())); slow = .5 + .4 * np.sin(np.arange(200) * .5); print("slow change kept: %.3f" % np.abs(shows.calm(slow) - slow).max())
t0 = time.time(); big = {k: d[k] for k in d}; print("guess of 80 lines on a long song: ", end=""); L = {"beats": np.arange(0, 240, .5), "energy": np.full(480, 60), "strong": np.full(480, 50), "bands": np.random.default_rng(1).integers(0, 255, (6000, 8)).astype(np.uint8), "meta": {**d["meta"], "len": 240}, "dance": 1, "palette": 1}; shows.guess([{"t": None, "w": [[None, "a"]]} for _ in range(80)], L); print("%.2f s" % (time.time() - t0))
