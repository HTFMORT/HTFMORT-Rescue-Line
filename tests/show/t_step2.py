# save / back / list, only the video, wall as before, everything stops when a run starts. t_step2.py <pi folder> <old pi folder> <music folder of a show>
import sys, pathlib, shutil, json, time, importlib.util; sys.dont_write_bytecode = True; sys.path.insert(0, sys.argv[1])
import numpy as np, beats, shows
sp = importlib.util.spec_from_file_location("old", sys.argv[2] + "/shows.py"); old = importlib.util.module_from_spec(sp); sp.loader.exec_module(old)
rnd = np.random.default_rng(1)
for n in (5, 49, 50, 51, 480, 1203):
    g = (np.cumsum(rnd.normal(0, 9, (n, 48, 64)), 0) % 256).astype(np.uint8)
    if n == 480: g[100:160:2] = 0
    print("wall", n, "same as before" if shows.wall(g) == old.wall(g) else "FAIL")
M = pathlib.Path("tmp_music"); shutil.rmtree(M, ignore_errors=True); shutil.copytree(sys.argv[3], M); d = beats.load(next((M / "beats").glob("f_*.npz"))); L = json.loads((M / "beats/looks.json").read_text()); d["dance"], d["palette"] = L[next(k for k in L if k[0] == "f")]
class P: dir = M; meta = {"song": {}}; beats = type("B", (), {"get": lambda s, k: d})(); _beat_key = lambda s, a, b: "k"; title = lambda s, n: n
S = shows.Shows(P()); ok = lambda c, t: print("ok  " if c else "FAIL", t)
i = S.info("song")["show"]; ok(i["same"], "a show from before the Save button counts as saved"); h0 = S.head("song"); ok(len(S.list()) == 1 and S.list()[0]["same"], "in the list")
S.change("song", {"mix": 7}); S.change("song", {"offset": .3}); S.change("song", {"starts": [1.0 + 2 * k for k in range(len(i["lines"]))]}); ok(not S.info("song")["show"]["same"] and not S.list()[0]["same"], "changed, not saved")
S.change("song", {"back": True}); h = S.head("song"); ok(S.same(h) and all(h[k] == h0[k] for k in shows.KEEP), "back: exactly as saved")
S.change("song", {"mix": 9, "look": "video"}); S.change("song", {"save": True}); S2 = shows.Shows(P()); q = S2.info("song"); ok(q["show"]["same"] and q["show"]["mix"] == 9, "saved, still there after a restart"); ok({c["scene"] for c in q["cues"]} == {"video"}, "only the video"); s = S2.get("song"); ok(not s.cards, "no words")
print("LEDs", [c["led"] for c in s.cues], "FP/FY lines", {l.split()[0] for _, l in shows.script(s, "x")})
t0 = time.perf_counter(); shows.script(s, "x"); t1 = time.perf_counter(); print(f"script {1000*(t1-t0):.0f} ms for {d['meta']['len']:.0f} s")
n = [0]
def busy(): n[0] += 1; return n[0] > 3
S.busy = busy
for name, f in (("wall", lambda: shows.wall(np.zeros((9000, 48, 64), np.uint8), S.check)), ("script", lambda: shows.script(s, "x", check=S.check))):
    n[0] = 0; t0 = time.perf_counter()
    try: f(); print("FAIL", name)
    except shows.Busy: print("ok  ", name, f"stops when a run starts, after {1000*(time.perf_counter()-t0)/3:.1f} ms a step")
shutil.rmtree(M)
