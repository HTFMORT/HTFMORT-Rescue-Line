# SHUTDOWN in the console, three servers at once (port, +1, +2). t_shutdown.py <pi folder> <port>     (nothing is switched off, see srv_shutdown.py)
import asyncio, json, pathlib, shutil, subprocess, sys, tempfile, time, aiohttp
SRC, port = pathlib.Path(sys.argv[1]).resolve(), int(sys.argv[2]); H = pathlib.Path(__file__).parent.resolve(); fails = 0
def note(x, t):
    global fails; fails += not x; print("ok  " if x else "FAIL", t, flush=True)
async def one(mode, port):
    ok = lambda x, t: note(x, f"{mode:7}{t}"); d = pathlib.Path(tempfile.mkdtemp()) / "pi"; shutil.copytree(SRC, d, ignore=shutil.ignore_patterns("logs", "music", "snapshots", "__pycache__"))
    srv = subprocess.Popen([sys.executable, str(H / "srv_shutdown.py"), mode, "--sim", "--http", str(port), "--config", str(d / "config.json")], cwd=d, stdout=open(d / "srv.log", "w"), stderr=subprocess.STDOUT)
    calls = lambda: [l.split(" ", 1) for l in (d / "calls.log").read_text().splitlines()]
    sudo = lambda: [c for c in calls() if c[1].startswith("sudo")]
    try:
        async with aiohttp.ClientSession() as s:
            for _ in range(120):
                try: ws = await s.ws_connect(f"http://127.0.0.1:{port}/ws", max_msg_size=0); break
                except aiohttp.ClientError: await asyncio.sleep(.25)
            w, logs, tel, n = {}, [], {}, 0
            async def rd():
                async for m in ws:
                    m = json.loads(m.data)
                    if m["type"] == "reply" and m["id"] in w: w.pop(m["id"]).set_result(m)
                    if m["type"] == "log": logs.append(m["text"])
                    if m["type"] == "tel": tel.update(m["data"])
            t = asyncio.ensure_future(rd())
            async def do(**m):
                nonlocal n; n += 1; w[n] = f = asyncio.get_running_loop().create_future(); await ws.send_str(json.dumps({"id": n, **m})); r = await asyncio.wait_for(f, 8); return r["ok"], r["data"]
            await asyncio.sleep(3)
            r = await do(cmd="SHUTDOWN now"); await asyncio.sleep(1); ok(not sudo(), f"'SHUTDOWN now' is not the word: {r}")
            r = await do(cmd="BEEP 1000 200"); ok(r[0], "other commands still go to the STM32")
            await do(cmd="ARM 1"); r = await do(op="run_start"); print("     run_start:", r); await asyncio.sleep(3)
            ok(any("DRIVE" in c[1] and c[1] != "stm DRIVE 0 0" for c in calls()), "a line run is driving")
            t0 = time.time(); r = await do(cmd="SHUTDOWN"); t1 = time.time(); ok(r[0], f"answer after {1000 * (t1 - t0):.0f} ms: {r[1]}")
            await asyncio.sleep(1.5); c = calls(); k = sudo()
            if mode == "sim": ok(not k, "simulator: nothing called")
            else:
                ok(len(k) == 1 and k[0][1] == "sudo -n /usr/bin/systemctl poweroff", f"called once: {k[0][1] if k else None}")
                ok(k and float(k[0][0]) > t1, "the page has its answer before the Pi goes off"); ok("armed" in r[1], "it says that the robot is still armed")
            i = max(j for j, x in enumerate(c) if x[1] == "stm STOP"); ok(not [x for x in c[i:] if "DRIVE" in x[1] and x[1] != "stm DRIVE 0 0"], "nothing drives after the STOP")
            ok(not [x for x in c if "ESTOP" in x[1] or x[1] == "stm ARM 0"], "servo power not cut"); ok(not any(x[1].startswith("stm SHUTDOWN") and "now" not in x[1].lower() for x in c), "the STM32 never gets the word")
            ok(all(abs(x) < .5 for x in tel["out"]), f"tracks stand: {tel['out']}")
            ok(any("still ON" in x for x in logs) == (mode == "denied"), f"log: {[x for x in logs if 'SHUTDOWN' in x]}")
            await do(cmd="ARM 0"); await asyncio.sleep(.6); r = await do(cmd="shutdown"); ok(r[0] and "armed" not in r[1], f"small letters, not armed: {r[1]}")
            t.cancel(); await ws.close()
        ok("Traceback" not in (d / "srv.log").read_text(errors="replace"), f"server log clean ({d / 'srv.log'})")
    finally: srv.terminate()
async def main():
    await asyncio.gather(*(one(m, port + i) for i, m in enumerate(("ok", "denied", "sim"))))
    print("FAILED:", fails) if fails else print("all ok")
asyncio.run(main())
