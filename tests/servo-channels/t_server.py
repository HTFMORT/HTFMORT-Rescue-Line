# The Pi server with the simulated robot: channels of the servos. t_server.py <pi folder> <port> <empty work folder>
import asyncio, json, pathlib, shutil, subprocess, sys, aiohttp
SRC, port, W = pathlib.Path(sys.argv[1]).resolve(), int(sys.argv[2]), pathlib.Path(sys.argv[3]).resolve(); PI = W / "pi"
shutil.copytree(SRC, PI, ignore=shutil.ignore_patterns("logs", "music", "snapshots", "__pycache__"), dirs_exist_ok=True); fails = 0
def ok(x, t):
    global fails; fails += not x; print("ok  " if x else "FAIL", t, flush=True)
CFG = PI / "config.json"; c0 = json.loads(CFG.read_text()); chs = lambda c: [s["ch"] for s in c["servos"]]
c0["servos"][0]["ch"] = 0; c0["poses"]["shoulder_pick"] = {"servos": {"shoulder": 150}, "taught": True}; c0["collect"]["pickup"] = {"u": .7, "v": .69, "dist_mm": 227, "diam_mm": 54}      # like the Pi today
CFG.write_text(json.dumps(c0, indent=2))
# the simulated STM32 has its own channels, like the real one with the new firmware (server.py --sim would take them from config.json)
(PI / "s.py").write_text("import server, os, json\nL = server.SimLink; t = L._tel; p = 'stm.json'\nst = json.load(open(p)) if os.path.exists(p) else [1, 7, 4, 3, 1]\n"
  "def tel(s):\n    if not hasattr(s, 'mine'): s.ch, s.mine = list(st), 1\n    json.dump(s.ch, open(p, 'w')); d = t(s)\n    if os.path.exists('OLD'): d.pop('sc')\n    if os.path.exists('BAD'): d['sc'][4] = 0; d['sc'][0] = 9\n    return d\nL._tel = tel; server.main()\n")
async def session(f):
    log = open(W / "srv.log", "a"); srv = subprocess.Popen([sys.executable, "s.py", "--sim", "--no-camera", "--http", str(port)], cwd=PI, stdout=log, stderr=subprocess.STDOUT)
    try:
        async with aiohttp.ClientSession() as s:
            for _ in range(100):
                try:
                    async with s.get(f"http://127.0.0.1:{port}/") as r: break
                except aiohttp.ClientError: await asyncio.sleep(.25)
            ws = await s.ws_connect(f"http://127.0.0.1:{port}/ws", max_msg_size=0); wait, n = {}, 0; S = {"tel": None, "cfg": None, "log": [], "last": None}
            async def rd():
                async for m in ws:
                    m = json.loads(m.data); k = m["type"]
                    if k == "reply" and m.get("id") in wait: wait.pop(m["id"]).set_result(m)
                    if k == "tel": S["tel"] = m["data"]
                    if k in ("hello", "config"): S["cfg"] = m["config"]; S["last"] = m.get("sv_last", S["last"])
                    if k == "log": S["log"].append(m["text"])
            t = asyncio.ensure_future(rd())
            async def do(**m):
                nonlocal n; n += 1; wait[n] = q = asyncio.get_running_loop().create_future(); await ws.send_str(json.dumps({"id": n, **m})); r = await asyncio.wait_for(q, 20); return r["ok"], r["data"]
            await asyncio.sleep(1.5); await f(S, do, lambda x: do(cmd=x)); t.cancel(); await ws.close()
    finally: srv.terminate(); srv.wait()
async def one(S, do, c):
    disk = lambda: json.loads(CFG.read_text())
    ok(chs(disk()) == [1, 7, 4, 3] and chs(S["cfg"]) == [1, 7, 4, 3], "config.json said 0: the shoulder follows the robot to channel 1")
    ok(disk()["poses"]["shoulder_pick"] == c0["poses"]["shoulder_pick"] and disk()["collect"]["pickup"] == c0["collect"]["pickup"], "taught pose and pickup spot are still in config.json")
    await c("SHLIM 60 160"); await c("ARM 1"); await c("SERVO 1 100"); await asyncio.sleep(.5)
    r = await do(op="servo_ch", ch={"shoulder": 5}); ok(not r[0] and "ARM off" in r[1], f"with power: {r[1]}")
    await c("ARM 0"); await asyncio.sleep(.5)
    for bad, w in (({"shoulder": 7}, "both on CH7"), ({"shoulder": 16}, "0 to 15"), ({"tail": 2}, "0 to 15"), ({"shoulder": "5"}, "0 to 15"), ({"shoulder": -1}, "0 to 15")):
        r = await do(op="servo_ch", ch=bad); ok(not r[0] and w in r[1] and chs(disk()) == [1, 7, 4, 3], f"{bad}: {r[1]}")
    r = await do(op="servo_ch", ch={"shoulder": 7, "claw_l": 1, "claw_r": 4, "cam_tilt": 3}); await asyncio.sleep(.5)
    ok(r[0] and chs(disk()) == [7, 1, 4, 3] and S["tel"]["sc"] == [7, 1, 4, 3, 2], f"shoulder and claw swapped: {r[1]}"); ok(max(S["tel"]["sv"]) == -1, "no servo has a signal")
    await c("ARM 1"); await asyncio.sleep(.4); ok(max(S["tel"]["sv"]) == -1, "ARM: nothing moves")
    await do(op="pose_go", name="shoulder_pick"); await asyncio.sleep(.4); ok(S["tel"]["sv"][7] == 150 and S["tel"]["sv"][1] == -1, "the pose moves channel 7 only"); await c("SERVO 7 175"); await asyncio.sleep(.4); ok(S["tel"]["sv"][7] == 160, "limited there")
    r = await do(op="pose_save", name="shoulder_pick"); ok(r[0] and disk()["poses"]["shoulder_pick"]["servos"]["shoulder"] == 160, "saving a pose reads channel 7")
    await c("ARM 0"); await asyncio.sleep(.4)
    (PI / "BAD").touch(); await asyncio.sleep(.6); ok(chs(disk()) == [7, 1, 4, 3], "robot can't read its channels: the Pi keeps the last ones"); (PI / "BAD").unlink()
    (PI / "OLD").touch(); await asyncio.sleep(.6); r = await do(op="servo_ch", ch={"shoulder": 5}); ok(not r[0] and "firmware" in r[1], f"old firmware: {r[1]}"); (PI / "OLD").unlink()
async def two(S, do, c): ok(chs(S["cfg"]) == [7, 1, 4, 3] and S["tel"]["sc"][4] == 2 and not any("channel" in str(x) for x in S["log"]), "after a restart of the Pi: still the saved ones")
asyncio.run(session(one)); asyncio.run(session(two))
ok("Traceback" not in (W / "srv.log").read_text(errors="replace"), "no errors in the server log"); print("SOMETHING FAILED" if fails else "ALL OK")
