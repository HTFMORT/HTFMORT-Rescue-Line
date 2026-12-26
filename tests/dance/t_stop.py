# every way the dance must end, and every way it must not start. t_stop.py <pi folder> <port>
import asyncio, json, os, pathlib, shutil, subprocess, sys, time, aiohttp
SRC, port = pathlib.Path(sys.argv[1]).resolve(), int(sys.argv[2]); H = pathlib.Path(__file__).parent.resolve(); PI = H / "run"; shutil.rmtree(PI, ignore_errors=True); shutil.copytree(SRC, PI, ignore=shutil.ignore_patterns("logs", "music", "__pycache__")); fails = 0
c = json.loads((PI / "config.json").read_text()); T = lambda **s: {"servos": s, "taught": True}
c["poses"] = {**c["poses"], "shoulder_pick": T(shoulder=164), "shoulder_carry": T(shoulder=103), "claw_open": T(claw_l=174, claw_r=60), "claw_closed": T(claw_l=83, claw_r=130)}; (H / "cfg.json").write_text(json.dumps(c))
def ok(x, t):
    global fails; fails += not x; print("ok  " if x else "FAIL", t, flush=True)
rd = lambda f: [l.split(" ", 1) for l in (PI / f).read_text().splitlines()]
async def main():
    srv = subprocess.Popen([sys.executable, str(H / "srv_dance.py"), "--sim", "--http", str(port), "--config", str(H / "cfg.json")], cwd=PI, stdout=open(H / "srv.log", "w"), stderr=subprocess.STDOUT)
    try:
        async with aiohttp.ClientSession() as s:
            for _ in range(100):
                try:
                    async with s.get(f"http://127.0.0.1:{port}/") as r: break
                except aiohttp.ClientError: await asyncio.sleep(.25)
            class C:                                               # a page
                async def open(q): q.ws = await s.ws_connect(f"http://127.0.0.1:{port}/ws", max_msg_size=0); q.w = {}; q.n = 0; q.d = q.a = None; q.beat = True; q.t = [asyncio.ensure_future(q.rd()), asyncio.ensure_future(q.hb())]; return q
                async def rd(q):
                    async for m in q.ws:
                        m = json.loads(m.data)
                        if m["type"] == "reply" and m.get("id") in q.w: q.w.pop(m["id"]).set_result(m)
                        if m["type"] == "dance": q.d = m
                        if m["type"] == "hello": q.d = m["dance"]
                async def hb(q):
                    while True:
                        await asyncio.sleep(.5)
                        if q.beat and q.d and (q.d["tracks"] or q.d["arm"]): await q.ws.send_str(json.dumps({"op": "dance_alive"}))
                async def do(q, **m): q.n += 1; q.w[q.n] = f = asyncio.get_running_loop().create_future(); await q.ws.send_str(json.dumps({"id": q.n, **m})); r = await asyncio.wait_for(f, 20); return r["ok"], r["data"]
                async def close(q): [t.cancel() for t in q.t]; await q.ws.close()
            p = await C().open(); await p.do(op="audio_info")
            D = lambda t=True, a=False: p.do(op="dance", tracks=t, arm=a)
            async def song(i=2): await p.do(op="audio_play", kind="song", key=i)
            r = await D(); ok(not r[0], f"no song: {r[1]}")
            for _ in range(60):
                await song(); await asyncio.sleep(.6); r = await D()
                if "armed" in str(r[1]): break
                await asyncio.sleep(1)
            ok(not r[0] and "armed" in r[1], f"not armed: {r[1]}"); ok(not any("ARM 1" in x[1] or "DRIVE" in x[1] and x[1] != "DRIVE 0 0" for x in rd("sent.log")), "nothing moved, nothing armed")
            await p.do(cmd="ARM 1"); await asyncio.sleep(.3); r = await D(False, True); ok(not r[0], f"arm in an unknown place: {r[1]}")
            async def ready(tracks=True, arm=False, wild=3):
                for f in ("VB", "TILT", "AMPS", "DEAD"): (PI / f).unlink(missing_ok=True)
                await asyncio.sleep(.4); await p.do(cmd="ARM 1"); [await p.do(cmd=x) for x in ("SERVO 0 103", "SERVO 7 174", "SERVO 4 60")]; await p.do(op="dance_set", params={"wild": wild}); await song(); await asyncio.sleep(.7); r = await D(tracks, arm)
                if not r[0]: ok(False, f"does not start: {r}"); return
                t0 = time.time()                                    # wait until the tracks really run (or the arm moves)
                while time.time() - t0 < 9:
                    o = rd("out.log")[-2][1].split()
                    if tracks and abs(float(o[0])) > 15 or not tracks and abs(float(o[2]) - 103) > 2: return
                    await asyncio.sleep(.02)
                ok(False, "it never moved")
            async def ends(name, do, limit, wait=1.2, **k):
                await ready(**k); t = time.time(); await do(); await asyncio.sleep(wait); O = [(float(a), [float(x) for x in b.split()]) for a, b in rd("out.log")]; O = [q for q in O if q[0] >= t]
                still = max((a for a, b in O if abs(b[0]) + abs(b[1]) > .5), default=t) - t; late = [x for x in rd("sent.log") if float(x[0]) > t + still + .02 and x[1].startswith("DRIVE") and x[1] != "DRIVE 0 0"]
                q = p.d; ok(still <= limit and not late and not (q["tracks"] or q["arm"]), f"{name}: tracks stand after {1000*still:.0f} ms, nothing after it ({len(late)}), off: {q['msg']!r}"); return O
            await ends("STOP on the page", lambda: p.do(cmd="ESTOP"), .1); ok(rd("out.log")[-1][1].split()[3] == "0", "STOP: disarmed")
            async def again(): await p.do(cmd="ARM 1"); await song(); await asyncio.sleep(3)
            n = len(rd("sent.log")); await again(); ok(not any(x[1].startswith("DRIVE") and x[1] != "DRIVE 0 0" for x in rd("sent.log")[n:]), "armed again, music again: it stays off")
            await ends("disarmed on the page", lambda: p.do(cmd="ARM 0"), .15)
            async def relay(): await p.do(cmd="RELAY 1 0")
            await ends("motor relay off", relay, .15); await ends("Dance pressed again", lambda: D(False), .25); await ends("song stopped", lambda: p.do(op="audio_stop"), .75); await ends("song paused", lambda: p.do(op="audio_pause", on=True), .75); await ends("another song", lambda: song(3), .9)
            async def silent(): p.beat = False
            await ends("the page does not call any more", silent, 2.9, 3.5); p.beat = True
            async def fl(n, v="1"): (PI / n).write_text(v)
            await ends("robot tilted", lambda: fl("TILT"), .4); await ends("battery empty", lambda: fl("VB", "10400"), .4)
            await ends("the pad takes over", lambda: p.do(cmd="DRIVE 0 0"), .2); await ends("moved with a slider", lambda: p.do(cmd="SERVO 3 40"), .25)
            O = await ends("arm: button pressed again", lambda: D(False, False), .25, 2.5, tracks=False, arm=True); ok(O[-1][1][2] == 103, f"the arm is back at Carry: {O[-1][1][2]}, slowly: at most {max(abs(b[1][2]-a[1][2]) for a, b in zip(O, O[1:])):.0f} deg at once"); ok(O[-1][1][3] == 1, "still armed, so it holds itself")
            await ends("arm: STOP", lambda: p.do(cmd="ESTOP"), .1, tracks=False, arm=True); n = len(rd("sent.log")); await asyncio.sleep(1); ok(not any(x[1].startswith("SERVO") for x in rd("sent.log")[n:]), "arm: no servo command after STOP")
            await ends("arm: servos draw too much", lambda: fl("AMPS", "5000"), .5, 2.0, tracks=False, arm=True)
            async def rs():
                r = await p.do(op="run_start", mode="line"); ok(r[0], f"RUN starts {r[1]}")
            await ready(True, True, 5); t = time.time(); await rs(); ok(not (p.d["tracks"] or p.d["arm"]), f"both: a run ends the dance first: {p.d['msg']!r}, run answered after {time.time()-t:.2f} s"); await asyncio.sleep(.5); r = await D(); ok(not r[0], f"during a run: {r[1]}"); await p.do(op="run_stop"); await asyncio.sleep(1)
            await ready(True, False); q = await C().open(); q.beat = False; t = time.time(); await p.close(); await asyncio.sleep(3.2); O = [(float(a), [float(x) for x in b.split()]) for a, b in rd("out.log")]; st = max((a for a, b in O if abs(b[0]) + abs(b[1]) > .5), default=t) - t; ok(st < 2.9 and not q.d["tracks"], f"the phone that started it is gone, another page is open: tracks stand after {st:.1f} s"); p = q; q.beat = True
            await ready(True, False); t = time.time(); await fl("DEAD"); await asyncio.sleep(1.5); O = [(float(a), [float(x) for x in b.split()]) for a, b in rd("out.log")]; st = max((a for a, b in O if abs(b[0]) + abs(b[1]) > .5), default=t) - t; ok(st < .55, f"the STM32 hears nothing any more: its dead-man stands it after {1000*st:.0f} ms"); (PI / "DEAD").unlink()
            await ready(True, False); await p.close(); await asyncio.sleep(.6); O = rd("out.log")[-1][1].split(); ok(float(O[0]) == 0, "last page closed: stands")
            cf = json.loads((H / "cfg.json").read_text()); ok(cf.get("dance") and set(cf["dance"]) == {"wild", "shift"}, f"in the config only the sliders: {cf.get('dance')}"); L = [l for l in (H / "srv.log").read_text().splitlines() if "Traceback" in l or "rror" in l]; ok(not L, f"no errors in the server {L[:3]}")
    finally: srv.kill()
    print("FAILS", fails)
asyncio.run(main())
