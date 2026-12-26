# a finished show through the robot's own program: what the STM32 gets, and what screen and LEDs do. t_play.py <pi folder> <music folder> <song> [mix] [look] [pictures.png] [gif from to out.gif]
import sys, os, pathlib, time; sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
import numpy as np, wave, json, shows, beats; from core import Core; from PIL import Image
M, song = pathlib.Path(sys.argv[2]), sys.argv[3]; mix = int(sys.argv[4]) if len(sys.argv) > 4 else 0; look = sys.argv[5] if len(sys.argv) > 5 else "all"
w = wave.open(str(M / f"{song}.wav")); d = beats.load(next((M / "beats").glob("f_*.npz"))); L = json.loads((M / "beats/looks.json").read_text()); d["dance"], d["palette"] = L[next(k for k in L if k[0] == "f")]
h = json.loads((M / "shows" / f"{song}.json").read_text("utf-8")); h["mix"], h["look"], h["offset"] = mix, look, 0; s = shows.Show(h, d, M / "shows" / h["bin"]); print("scenes", " ".join(f"{shows.SCENES[c['scene']]}@{c['t']:.0f}" for c in s.cues), "| big words", sum(c[2] for c in s.cards), "lines", sum(1 - c[2] for c in s.cards))
c = Core(); r = shows.Runner(); t = 0.0; B, left, seen, ma, scr, leds, longest, slowest = [], 0, {}, 0, [], [], 0, 0; end = d["meta"]["len"]; pics = []
gif = sys.argv.index("gif") if "gif" in sys.argv else 0; G = []; miss = 0
while t < end:
    q = time.perf_counter(); a, b = r.lines(100 + t, "k", d, t, True, 70, s); slowest = max(slowest, time.perf_counter() - q)
    for l in a + b: c.line(l); longest = max(longest, len(l))
    B.append(sum(len(l) + 1 for l in a + b))
    for _ in range(2):
        c.run(25); t += .025; im = c.rgb(); scr.append(im[::6, ::6].astype(np.float32) @ [.2126, .7152, .0722]); leds.append(c.led(120, 150)); ma = max(ma, c.info(4)); k = c.d.check()
        if k > 0 and t - s.cues[s.cue(t)]["t"] > .45: left += 1; print("leftover", k, "px at %.2f s" % t)
        if gif and float(sys.argv[gif + 1]) <= t < float(sys.argv[gif + 2]) and len(scr) % 4 == 0:
            x = Image.fromarray(im); y = Image.new("RGB", (320, 252), (13, 4, 7)); y.paste(x, (0, 0)); y.paste(Image.fromarray(np.clip(255 * (leds[-1] / 255.0) ** .5, 0, 255).astype(np.uint8)[None]).resize((320, 8), 0), (0, 244)); G.append(y)
    on = next((k for k in s.cards if k[0] + .3 < t < k[1] - .3), None)
    if on and s.cues[s.cue(t)]["t"] + .5 < t and not c.info(2): miss += 1
    if len(pics) < len(s.cards) and t > min(s.cards[len(pics)][0] + 1.0, s.cards[len(pics)][1] - .12): pics.append(im)
b = np.array(B); per = np.convolve(b, np.ones(20), "valid"); print(f"to the STM32: average {b.sum() / end / 1000:.1f} kB/s, busiest second {per.max() / 1000:.1f} kB (the line carries 92), longest line {longest}, slowest step {slowest * 1000:.1f} ms | pictures/s {c.info(3) / end:.0f}, {c.info(5) / c.info(3) / 1024:.0f} kB each | words missing {miss} | leftovers {left} | LED {ma} mA")
def flashes(y, top, fps=40):                                       # up and down again by more than a tenth of the brightest, the dark side clearly darker
    lo = hi = y[0]; T = []; dd = 0
    for i, v in enumerate(y):
        hi = max(hi, v); lo = min(lo, v)
        if dd <= 0 and v > lo + max(.1 * top, .25 * lo): dd = 1; T.append(i); hi = v
        elif dd >= 0 and v < hi - max(.1 * top, .2 * hi): dd = -1; lo = v
    return max([sum(1 for q in T if i <= q < i + fps) for i in T], default=0)
Y = np.array(scr); print("screen: most flashes in a second: whole", flashes(Y.mean((1, 2)), 255), "a quarter", max(flashes(Y[:, a:a + 20, b:b + 27].mean((1, 2)), 255) for a in (0, 20) for b in (0, 26)), end=" | "); q = np.array(leds) @ [.2126, .7152, .0722]; print("LEDs", flashes(q.mean(1), np.percentile(q.mean(1), 99)))
if len(sys.argv) > 6 and sys.argv[6].endswith(".png"): n = 5; pics += [np.zeros_like(pics[0])] * (-len(pics) % n); Image.fromarray(np.vstack([np.hstack(pics[i:i + n]) for i in range(0, len(pics), n)])).save(sys.argv[6])
if G: G[0].save(sys.argv[gif + 3], save_all=True, append_images=G[1:], duration=100, loop=0, optimize=True); print("gif", os.path.getsize(sys.argv[gif + 3]) // 1024, "kB")
if "base" in sys.argv:                                             # the same song without a show, as it is today
    c = Core(); D = beats.Dancer(); t = 0.0; q = []
    while t < end:
        for l in D.lines(100 + t, "k", d, t, True, 70): c.line(l)
        for _ in range(2): c.run(25); t += .025; q.append(c.led(120, 150))
    q = np.array(q) @ [.2126, .7152, .0722]; print("without a show: LEDs", flashes(q.mean(1), np.percentile(q.mean(1), 99)))

if "around" in sys.argv:
    a = float(sys.argv[sys.argv.index("around") + 1]); c = Core(); r = shows.Runner(); t = 0.0; P = []
    while t < a + 1.1:
        x, y = r.lines(100 + t, "k", d, t, True, 70, s)
        for l in x + y: c.line(l)
        c.run(50); t += .05
        if a - .2 <= t and len(P) < 12 and round(t * 20) % 2 == 0: P.append(c.rgb())
    Image.fromarray(np.vstack([np.hstack(P[i:i + 4]) for i in (0, 4, 8)])).save("around.png")
