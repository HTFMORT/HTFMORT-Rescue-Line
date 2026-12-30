# The Pi server with the simulated robot: protection, limits, log of the current. t_server.py <pi folder> <port> <empty work folder>
import asyncio, csv, json, pathlib, shutil, subprocess, sys, aiohttp
SRC, port, W = pathlib.Path(sys.argv[1]).resolve(), int(sys.argv[2]), pathlib.Path(sys.argv[3]).resolve(); PI = W / "pi"
shutil.copytree(SRC, PI, ignore=shutil.ignore_patterns("logs", "music", "snapshots", "__pycache__"), dirs_exist_ok=True); fails = 0
def ok(x, t):
    global fails; fails += not x; print("ok  " if x else "FAIL", t, flush=True)
async def main():
    srv = subprocess.Popen([sys.executable, "server.py", "--sim", "--http", str(port)], cwd=PI, stdout=open(W / "srv.log", "w"), stderr=subprocess.STDOUT)
    try:
        async with aiohttp.ClientSession() as s:
            for _ in range(100):
                try:
                    async with s.get(f"http://127.0.0.1:{port}/") as r: break
                except aiohttp.ClientError: await asyncio.sleep(.25)
            ws = await s.ws_connect(f"http://127.0.0.1:{port}/ws", max_msg_size=0); wait, tel, evt, n = {}, [None], [], 0
            async def rd():
                async for m in ws:
                    m = json.loads(m.data)
                    if m["type"] == "reply" and m.get("id") in wait: wait.pop(m["id"]).set_result(m)
                    if m["type"] == "tel": tel[0] = m["data"]
                    if m["type"] == "evt": evt.append(m["data"])
            t = asyncio.ensure_future(rd())
            async def do(**m):
                nonlocal n; n += 1; wait[n] = f = asyncio.get_running_loop().create_future(); await ws.send_str(json.dumps({"id": n, **m})); r = await asyncio.wait_for(f, 20); return r["ok"], r["data"]
            c = lambda x: do(cmd=x)
            await asyncio.sleep(1); await c("ARM 1"); await c("SERVO 1 100"); await c("SERVO 3 35"); await asyncio.sleep(1.5)
            ok(tel[0]["sg"]["st"] == 0 and tel[0]["sg"]["held"] > 0, f"watching: {tel[0]['sg']['held']} mA held")
            await c("SIMAMPS 3400"); await asyncio.sleep(1.8); g = tel[0]["sg"]; ok(g["st"] == 1 and max(tel[0]["sv"]) == -1, f"3.4 A: relaxed, {g['tr']} {g['ts']}")
            ok(any(e.get("guard") == 1 for e in evt), str([e for e in evt if e.get("guard")][:1])); r = await c("SERVO 1 90"); ok(not r[0], f"servo command refused: {r[1]}")
            await c("SIMAMPS -1"); r = await do(op="pose_go", name="shoulder_pick"); ok(not r[0], f"pose: {r[1]}")
            await c("GUARD RESET"); r = await c("SERVO 1 90"); ok(r[0], "after GUARD RESET it moves again")
            r = await c("SHLIM 60 120"); ok(r[0], "limits 60..120"); await c("SERVO 1 170"); await asyncio.sleep(.5); ok(tel[0]["sv"][1] == 120, "170 asked, stops at 120"); r = await c("SHLIM 100 90"); ok(not r[0], f"nonsense refused: {r[1]}")
            r = await c("GUARD LIMIT 100"); ok(not r[0], "0.1 A refused"); await c("GUARD LIMIT 1800"); await asyncio.sleep(.5); ok(tel[0]["sg"]["lim"] == 1800, "limit 1.8 A")
            await c("ARM 0"); await asyncio.sleep(.8); L = list(csv.DictReader(open(sorted((PI / "logs").glob("servo_2*.csv"))[-1]))); dt = [float(b["t"]) - float(a["t"]) for a, b in zip(L, L[1:])]
            ok(len(L) > 60 and any(x["protection"] == "relaxed" for x in L) and any(x["shoulder"] == "120" for x in L) and max(map(int, (x["ma"] for x in L))) == 3400, f"log: {len(L)} lines, one every {sum(dt) / len(dt):.3f} s, longest gap {max(dt):.2f} s"); print("    ", (PI / "logs/servo_runs.csv").read_text().split("\n")[1])
            async with s.get(f"http://127.0.0.1:{port}/logs") as r: h = await r.text(); ok("servo_2" in h and "relaxed" in h, "list of logs")
            async with s.get(f"http://127.0.0.1:{port}/logs/servo_runs.csv") as r: ok(r.status == 200, "file can be opened")
            async with s.get(f"http://127.0.0.1:{port}/logs/server.py") as r: ok(r.status == 404, "nothing else can")
            t.cancel(); await ws.close()
    finally: srv.terminate(); srv.wait()
    ok("Traceback" not in (W / "srv.log").read_text(errors="replace"), "no errors in the server log"); print("SOMETHING FAILED" if fails else "ALL OK")
asyncio.run(main())
