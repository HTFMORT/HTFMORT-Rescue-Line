# The page when the protection fires, phone and laptop, in Chrome. page.py <port of server.py --sim> <folder for the pictures> <phone|laptop>
import asyncio, base64, json, pathlib, subprocess, sys, tempfile, aiohttp
port, out, name = int(sys.argv[1]), pathlib.Path(sys.argv[2]), sys.argv[3]; out.mkdir(exist_ok=True); W, H, mob = (390, 844, True) if name == "phone" else (1366, 900, False); dbg = 9351 + mob
async def main():
    errs, wait, n = [], {}, 0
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
            for d in ("Page", "Runtime", "Log"): await c(d + ".enable")
            await c("Emulation.setDeviceMetricsOverride", width=W, height=H, deviceScaleFactor=2, mobile=mob)
            await c("Page.navigate", url=f"http://127.0.0.1:{port}/"); await asyncio.sleep(6)
            see = "document.querySelector('#gdLim').scrollIntoView({block:'center'}); scrollBy(0,60)"
            await js("openTab('shop'); document.querySelector('[data-sub=servos]').click()"); await js("Promise.all(['SHLIM CLEAR','GUARD LIMIT 2500','ARM 0','ARM 1','SERVO 1 120','SERVO 3 35'].map(x=>send(x)))"); await asyncio.sleep(1.5)
            await js("document.querySelector('[data-id=shoulder] [data-n=\"1\"]').click()"); await asyncio.sleep(.6); await js("send('SERVO 1 60')"); await asyncio.sleep(.6); await js("document.querySelector('[data-id=shoulder] [data-n=\"0\"]').click()"); await asyncio.sleep(3)
            await js(see); await asyncio.sleep(.8); await shot("1_watching"); print(name, "limits:", await js("tel.sl[0].join()+' slider '+document.querySelector('#servoRows input').min+'..'+document.querySelector('#servoRows input').max"))
            await js("send('SIMAMPS 3400')"); await asyncio.sleep(1.75); await shot("2_banner"); await js("send('SIMAMPS -1')"); await asyncio.sleep(6); await js(see); await asyncio.sleep(.7); await shot("3_relaxed"); print(name, "why:", await js("gdWhy.name ? document.querySelector('#gdWhy').textContent : ''"))
            await js("openTab('robot'); scrollTo(0,0)"); await asyncio.sleep(1.2); await shot("4_robot_tab"); await js("document.querySelector('#gdReset').click()"); await asyncio.sleep(1); print(name, "after the button:", await js("tel.sg.st + ' ' + document.querySelector('#gdTrip').hidden + ' ' + document.querySelector('#alerts').textContent"))
            await js("document.querySelector('#gdLim').value=1.9; document.querySelector('#gdLim').dispatchEvent(new Event('change'))"); await asyncio.sleep(1); print(name, "limit:", await js("tel.sg.lim"))
            await js("openTab('shop'); document.querySelector('[data-sub=servos]').click()"); await js("Promise.all(['ARM 1','SHLIM 95 120'].map(x=>send(x)))"); await asyncio.sleep(1.5); await js(see); await asyncio.sleep(.7); await shot("5_pose_outside")
            print(name, "old firmware:", await js("(()=>{const g=tel.sg; delete tel.sg; try{renderGuard(tel)}catch(e){return 'ERROR '+e} const t=document.querySelector('#gdState').textContent; tel.sg=g; return t})()"))
            print(name, "wider than the screen:", await js("document.documentElement.scrollWidth > innerWidth"), "| errors:", errs); t.cancel()
    finally: ch.terminate()
asyncio.run(main())
