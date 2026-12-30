# Motor current limit during a line run, on the real server with the simulated robot. t_motor.py <pi folder> <port> <empty work folder>
import asyncio, json, pathlib, shutil, subprocess, sys, aiohttp
SRC, port, W = pathlib.Path(sys.argv[1]).resolve(), int(sys.argv[2]), pathlib.Path(sys.argv[3]).resolve(); PI = W / "pi"; fails = 0
shutil.copytree(SRC, PI, ignore=shutil.ignore_patterns("logs", "music", "snapshots", "models", "__pycache__"), dirs_exist_ok=True)
def ok(x, t):
    global fails; fails += not x; print("ok  " if x else "FAIL", t, flush=True)
async def main():
    srv = subprocess.Popen([sys.executable, "server.py", "--sim", "--http", str(port)], cwd=PI, stdout=open(W / "srv.log", "w"), stderr=subprocess.STDOUT)
    try:
        async with aiohttp.ClientSession() as s:
            for _ in range(120):
                try:
                    async with s.get(f"http://127.0.0.1:{port}/") as r: break
                except aiohttp.ClientError: await asyncio.sleep(.25)
            ws = await s.ws_connect(f"http://127.0.0.1:{port}/ws", max_msg_size=0); wait, n, S = {}, 0, {"tel": {}, "line": {}, "evt": []}
            async def rd():
                async for m in ws:
                    if m.type != aiohttp.WSMsgType.TEXT: continue
                    m = json.loads(m.data); k = m.get("type")
                    if k == "reply" and m.get("id") in wait: wait.pop(m["id"]).set_result(m)
                    if k == "tel": S["tel"] = m["data"]
                    if k == "evt": S["evt"].append(m["data"])
                    if k == "vision" and m.get("line"): S["line"] = m["line"]
            t = asyncio.ensure_future(rd())
            async def do(**m):
                nonlocal n; n += 1; wait[n] = q = asyncio.get_running_loop().create_future(); await ws.send_str(json.dumps({"id": n, **m})); r = await asyncio.wait_for(q, 25); return r["ok"], r["data"]
            c = lambda x: do(cmd=x)
            async def until(f, sec=8):
                for _ in range(int(sec / .1)):
                    if f(): return True
                    await asyncio.sleep(.1)
                return False
            await asyncio.sleep(3); await c("ARM 1"); await c("SERVO 1 100"); await do(op="sim_reset", scenario="f_tour"); await asyncio.sleep(1.5); r = await do(op="run_start", mode="line"); ok(r[0], f"line run started {r[1]}")
            ok(await until(lambda: any(S["tel"]["out"][:2]), 12), f"the tracks drive: {S['tel']['out'][:2]}"); st = lambda: (S["line"].get("state"), S["line"].get("msg")); print("    ", st())
            await c("SIMMOT 9000"); await asyncio.sleep(2.5); ok(S["tel"]["rl"] == [1, 1] and any(S["tel"]["out"][:2]), "limit off (as delivered): 9 A for 2.5 s changes nothing in a run"); await c("GUARD MZERO")
            ok(not (await c("GUARD MOTOR 500"))[0] and not (await c("GUARD MOTOR 16000"))[0], "nonsense refused"); await c("GUARD MOTOR 6000")
            ok(await until(lambda: S["tel"]["mg"]["st"] == 1), "limit 6 A: motors off"); await asyncio.sleep(1); print("    ", st()); ok(S["tel"]["rl"] == [0, 1] and S["tel"]["sv"][1] == 100, "only the motor relay, the arm holds"); ok(sum(1 for e in S["evt"] if e.get("mguard")) == 1, "told once")
            ok("current limit" in str(st()), "the run has ended and says why"); await c("SIMMOT -1"); await c("ARM 1"); await asyncio.sleep(2.5); ok(S["tel"]["rl"] == [1, 1] and not any(S["tel"]["out"]), "ARM: power again, but nothing drives on by itself"); t.cancel(); await ws.close()
    finally: srv.terminate(); srv.wait()
    ok("Traceback" not in (W / "srv.log").read_text(errors="replace"), "no errors in the server log"); print("SOMETHING FAILED" if fails else "ALL OK")
asyncio.run(main())
