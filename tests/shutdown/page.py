# Types SHUTDOWN in the console in Chrome (headless), phone and laptop at once. page.py <port of a running srv_shutdown.py> <folder for the pictures>
import asyncio, base64, json, pathlib, shutil, subprocess, sys, tempfile, aiohttp
port, out = int(sys.argv[1]), pathlib.Path(sys.argv[2]); out.mkdir(exist_ok=True)
async def one(name, W, H, mob, scale, dbg):
    prof = tempfile.mkdtemp(); errs, wait, n = [], {}, 0
    ch = subprocess.Popen(["C:/Program Files/Google/Chrome/Application/chrome.exe", "--headless=new", f"--remote-debugging-port={dbg}", f"--user-data-dir={prof}", "--no-first-run", "--mute-audio", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
                    elif d["method"] == "Runtime.exceptionThrown": errs.append(str(d["params"])[:300])
                    elif d["method"] == "Runtime.consoleAPICalled" and d["params"]["type"] == "error" or d["method"] == "Log.entryAdded" and d["params"]["entry"]["level"] == "error": errs.append(str(d["params"])[:300])
            t = asyncio.ensure_future(rd())
            async def c(m, **p):
                nonlocal n; n += 1; wait[n] = f = asyncio.get_running_loop().create_future(); await ws.send_str(json.dumps({"id": n, "method": m, "params": p})); return (await asyncio.wait_for(f, 30)).get("result", {})
            js = lambda e: c("Runtime.evaluate", expression=e, returnByValue=True, awaitPromise=True)
            for d in ("Page", "Runtime", "Log"): await c(d + ".enable")
            await c("Emulation.setDeviceMetricsOverride", width=W, height=H, deviceScaleFactor=scale, mobile=mob)
            await c("Page.navigate", url=f"http://127.0.0.1:{port}/"); await asyncio.sleep(9)
            await js("openTab('shop')"); await asyncio.sleep(1)
            await js("document.querySelector('#cmdIn').scrollIntoView({block:'center'}); document.querySelector('#cmdIn').focus()"); await asyncio.sleep(.6)
            await c("Input.insertText", text="SHUTDOWN")
            await c("Input.dispatchKeyEvent", type="keyDown", key="Enter", code="Enter", windowsVirtualKeyCode=13, text="\r"); await c("Input.dispatchKeyEvent", type="keyUp", key="Enter", code="Enter", windowsVirtualKeyCode=13)
            await asyncio.sleep(1)
            (out / f"{name}.png").write_bytes(base64.b64decode((await c("Page.captureScreenshot", format="png"))["data"]))
            print(name, "log:", (await js("[...document.querySelectorAll('#log div')].slice(-3).map(e=>e.textContent).join(' | ')"))["result"].get("value")); print(name, "errors:", errs, "| wider than the screen:", (await js("document.documentElement.scrollWidth > innerWidth"))["result"]["value"]); t.cancel()
    finally: ch.terminate()
async def main(): await asyncio.gather(one("phone", 390, 844, True, 2, 9341), one("laptop", 1366, 768, False, 2, 9342))
asyncio.run(main())
