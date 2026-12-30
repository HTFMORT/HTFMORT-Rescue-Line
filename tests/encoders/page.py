# Drive > Encoders in Chrome. page.py <port of sim_m1.py> <its current folder> <folder for the pictures> <phone|laptop|tablet>
import asyncio, base64, json, pathlib, subprocess, sys, tempfile, aiohttp
port, work, out, name = int(sys.argv[1]), pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3]), sys.argv[4]; out.mkdir(exist_ok=True); W, H, mob = (390, 844, True) if name == "phone" else (1100, 800, False) if name == "tablet" else (1366, 900, False); dbg = 9361 + ["laptop", "phone", "tablet"].index(name)
IDS = "['T','C','M','V','S'].map(i=>document.querySelector('#enc'+i+S).textContent).join(' | ')"
fails = 0
def ok(x, t):
    global fails; fails += not x; print("ok  " if x else "FAIL", name, t, flush=True)
async def main():
    errs, wait, n = [], {}, 0; dead, both = work / "DEAD", work / "BOTH"; dead.unlink(missing_ok=True); both.unlink(missing_ok=True)
    ch = subprocess.Popen(["C:/Program Files/Google/Chrome/Application/chrome.exe", "--headless=new", f"--remote-debugging-port={dbg}", f"--user-data-dir={tempfile.mkdtemp()}", "--no-first-run", "--mute-audio", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        async with aiohttp.ClientSession() as s:
            for _ in range(60):
                try:
                    async with s.get(f"http://127.0.0.1:{dbg}/json") as r: T = await r.json(content_type=None); break
                except aiohttp.ClientError: await asyncio.sleep(.25)
            ws = await s.ws_connect(next(t for t in T if t["type"] == "page")["webSocketDebuggerUrl"], max_msg_size=0)
            async def rd():
                async for m in ws:
                    d = json.loads(m.data)
                    if "id" in d: wait.pop(d["id"]).set_result(d)
                    elif d["method"] == "Runtime.exceptionThrown" or d["method"] == "Log.entryAdded" and d["params"]["entry"]["level"] == "error": errs.append(str(d["params"])[:300])
            t = asyncio.ensure_future(rd())
            async def c(m, **p):
                nonlocal n; n += 1; wait[n] = f = asyncio.get_running_loop().create_future(); await ws.send_str(json.dumps({"id": n, "method": m, "params": p})); return (await asyncio.wait_for(f, 30)).get("result", {})
            async def js(e): return (await c("Runtime.evaluate", expression=e, returnByValue=True, awaitPromise=True)).get("result", {}).get("value")
            async def shot(k): (out / f"{name}_{k}.png").write_bytes(base64.b64decode((await c("Page.captureScreenshot", format="png"))["data"]))
            async def row(): return [(await js(IDS.replace("S)", f"'{s}')"))).split(" | ") for s in "LR"]
            async def drive(l, r, sec): await js(f"driveS.set('DRIVE {l} {r}')"); await asyncio.sleep(sec); v = await row(); return v
            async def halt(): await js("driveS.stop('DRIVE 0 0')"); await asyncio.sleep(1); return await row()
            for d in ("Page", "Runtime", "Log"): await c(d + ".enable")
            await c("Emulation.setDeviceMetricsOverride", width=W, height=H, deviceScaleFactor=2, mobile=mob)
            await c("Page.navigate", url=f"http://127.0.0.1:{port}/"); await asyncio.sleep(6); await js("openTab('drive')"); await js("send('ARM 0')"); await asyncio.sleep(1)
            see = "document.querySelector('.encp').scrollIntoView({block:'end'}); scrollBy(0,90)" if mob else "scrollTo(0,0)"
            await js(see); v = await row(); ok(v[0][4] == v[1][4] == "motor relay off", f"not armed: {v}"); await asyncio.sleep(.6); await shot("1_off")
            await js("send('ARM 1')"); await asyncio.sleep(1.5); await js("document.querySelector('#encZero').click()"); v = await row(); ok(v[1][2] == "--", f"armed, standing: {v}")
            v = await drive(50, 50, 2); await shot("2_forward"); ok(int(v[0][0]) < 0 and v[0][2][0] != "-" and int(v[0][3].split()[0]) > 50 and v[0][4] == "counting", f"forward: {v}"); ok(v[1][2:] == ["--", "--", "no signal"], "right track: no way, no speed, no signal")
            v = await halt(); a = float(v[0][2].split()[0]); ok(v[0][3] == "0 mm/s", f"stopped: {v}"); ok(abs(a + int(v[0][1]) * .00859) < .06, "cm fit the counts")
            v = await drive(-50, -50, 1); ok(v[0][3][0] == "-", f"backwards: {v}"); await halt()
            await js("document.querySelector('#encZero').click()"); v = await row(); ok(v[0][1:3] == ["0", "0.0 cm"] and v[0][0] != "0", f"Set to 0: {v}")
            await drive(50, 50, 1); v = await halt(); a = v[0][2]; await js("send('ARM 0')"); await asyncio.sleep(1); await js("send('ARM 1')"); await asyncio.sleep(2); w = await row(); ok(w[0][2] == a, f"motor power off and on: {a} stays {w[0][2]}, reading {v[0][0]} -> {w[0][0]}")
            await drive(50, 50, 1); dead.write_text(""); v = await drive(50, 50, 2); ok(v[0][3:] == ["--", "no signal"], f"M1 comes off: {v}"); await shot("3_m1_off"); dead.unlink(); v = await drive(50, 50, 1); ok(v[0][4] == "counting", f"and back: {v}"); await halt()
            print("    hint:", await js("document.querySelector('#encHint').textContent")); print("    Robot page, as before:", await js("document.querySelector('#encs').textContent"))
            both.write_text(""); await drive(50, 50, 2); await js("document.querySelector('#encZero').click()"); v = await drive(50, 50, 1.5); ok(all(x[2][0] != "-" and int(x[3].split()[0]) > 50 and x[4] == "counting" for x in v), f"both count, M1 the other way round: {v}"); await halt(); both.unlink()
            await js("send('ARM 0')"); await js("ws.onmessage = () => {}"); await asyncio.sleep(2.5); v = await row(); ok(v[0][3:] == ["--", "no data"], f"no telemetry: {v}")
            ok(not await js("document.documentElement.scrollWidth > innerWidth"), "not wider than the screen"); ok(not errs, f"console: {errs}"); t.cancel()
    finally: ch.terminate(); both.unlink(missing_ok=True); dead.unlink(missing_ok=True)
    print("SOMETHING FAILED" if fails else "ALL OK")
asyncio.run(main())
