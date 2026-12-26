# second step: a video alone, video formats, save / back / list, only the video, a run is on. Chrome (headless) against server.py --sim, on a copy of the pi folder. t_page.py <pi folder> <phone|laptop> <port> 
import asyncio, base64, json, os, pathlib, shutil, subprocess, sys, aiohttp
SRC, name, port = pathlib.Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]); plain = "plain" in sys.argv; W, H, MOB = (390, 844, True) if name == "phone" else (1366, 768, False)
S = pathlib.Path(__file__).parent.resolve(); PI = S / f"run_{name}"; shutil.rmtree(PI, ignore_errors=True); shutil.copytree(SRC, PI, ignore=shutil.ignore_patterns("music", "logs", "__pycache__")); shutil.copy(S / "mat/song.wav", PI / "static/game/mat.wav"); (S / "shots").mkdir(exist_ok=True); cfg = S / f"cfg_{name}.json"; shutil.copy(S.parent / "dance/cfg0.json", cfg); fails = 0
def ok(c, t):
    global fails; fails += not c; print("ok  " if c else "FAIL", name, t, flush=True)
async def main():
    srv = subprocess.Popen([sys.executable, str(S / "srv.py"), "--sim", "--no-camera", "--http", str(port), "--config", str(cfg)], cwd=PI, stdout=open(S / f"srv_{name}.log", "w"), stderr=subprocess.STDOUT); prof = S / f"prof_{name}"; shutil.rmtree(prof, ignore_errors=True)
    ch = subprocess.Popen(["C:/Program Files/Google/Chrome/Application/chrome.exe", "--headless=new", f"--remote-debugging-port={port + 1000}", f"--user-data-dir={prof}", "--no-first-run", "--mute-audio", "--autoplay-policy=no-user-gesture-required", "--enable-unsafe-swiftshader", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); errs, wait, n = [], {}, 0
    try:
        async with aiohttp.ClientSession() as s:
            async def up(u):
                for _ in range(80):
                    try:
                        async with s.get(u) as r: return await r.text()
                    except aiohttp.ClientError: await asyncio.sleep(.25)
                raise SystemExit("no answer: " + u)
            await up(f"http://127.0.0.1:{port}/"); T = json.loads(await up(f"http://127.0.0.1:{port + 1000}/json")); ws = await s.ws_connect(next(t for t in T if t["type"] == "page")["webSocketDebuggerUrl"], max_msg_size=0)
            async def reader():
                async for m in ws:
                    d = json.loads(m.data)
                    if "id" in d: wait.pop(d["id"]).set_result(d)
                    elif d["method"] == "Runtime.exceptionThrown": errs.append(d["params"]["exceptionDetails"].get("exception", {}).get("description", "?")[:300])
                    elif d["method"] == "Runtime.consoleAPICalled" and d["params"]["type"] in ("error", "warning"): errs.append("console " + str([a.get("value") or a.get("description") for a in d["params"]["args"]])[:300])
                    elif d["method"] == "Log.entryAdded" and d["params"]["entry"]["level"] == "error": errs.append("log " + d["params"]["entry"]["text"][:200] + " " + d["params"]["entry"].get("url", ""))
            asyncio.ensure_future(reader())
            async def c(m, **p):
                nonlocal n; n += 1; wait[n] = f = asyncio.get_running_loop().create_future(); await ws.send_str(json.dumps({"id": n, "method": m, "params": p})); return (await asyncio.wait_for(f, 40)).get("result", {})
            async def js(e):
                r = await c("Runtime.evaluate", expression=e, awaitPromise=True, returnByValue=True, userGesture=True)
                if "exceptionDetails" in r: raise RuntimeError(e[:80] + " -> " + r["exceptionDetails"]["exception"]["description"][:300])
                return r["result"].get("value")
            async def until(e, t=8):
                for _ in range(int(t / .1)):
                    if await js(e): return True
                    await asyncio.sleep(.1)
                return False
            async def click(sel):
                x, y, hit = await js(f"(()=>{{const e=document.querySelector('{sel}');e.scrollIntoView({{block:'center',behavior:'instant'}});const r=e.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2,h=document.elementFromPoint(x,y);return [x,y,!!h&&(h===e||e.contains(h))]}})()")
                if not hit: ok(False, "something covers " + sel)
                for t in ("mousePressed", "mouseReleased"): await c("Input.dispatchMouseEvent", type=t, x=x, y=y, button="left", clickCount=1)
                await asyncio.sleep(.15)
            async def file(sel, f):
                o = await c("Runtime.evaluate", expression=f"document.querySelector('{sel}')"); await c("DOM.setFileInputFiles", files=[str((S / "mat" / f).resolve())], objectId=o["result"]["objectId"])
            async def shot(f, sel="#ssPlate"):
                await js("document.querySelectorAll('.toasts div').forEach(t=>t.remove())"); await js(f"document.querySelector('{sel}').scrollIntoView({{block:'start',behavior:'instant'}});scrollBy(0,-90)"); await asyncio.sleep(.4); (S / "shots" / f"{name}_{f}.png").write_bytes(base64.b64decode((await c("Page.captureScreenshot", format="png"))["data"]))
            for d in ("Runtime", "Log", "Page", "DOM"): await c(d + ".enable")
            await c("Emulation.setDeviceMetricsOverride", width=W, height=H, deviceScaleFactor=2 if MOB else 1, mobile=MOB); await c("Page.navigate", url=f"http://127.0.0.1:{port}/#music")
            ok(await until("document.readyState==='complete'&&window.Music&&!!document.querySelector('#ssPlate')", 20), "page open"); await js("document.querySelector('#boot')?.click()"); await asyncio.sleep(1.2); ok(await js("!ssNone.hidden && ssView.hidden && ssForm.hidden"), "no song yet: only the hint")
            await js("document.querySelector('#mpOut .chip[data-o=robot]').click()"); ok(await until("dnSay.textContent.startsWith('Arm the robot')"), "at first: " + await js("dnSay.textContent")); await shot("d1_off", "#dnPlate")
            await click("#dnTracks"); ok(await until("dnSay.classList.contains('e')"), "no song: " + await js("dnSay.textContent")); await js("Music.play('song',2)")
            for _ in range(40):
                await asyncio.sleep(1); await click("#dnTracks"); await asyncio.sleep(.3)
                if "armed" in await js("dnSay.textContent"): break
                if await js("!Music.now()"): await js("Music.play('song',2)")
            ok("armed" in await js("dnSay.textContent"), "not armed: " + await js("dnSay.textContent")); await shot("d2_no", "#dnPlate")
            await js("(async()=>{for(const c of ['ARM 1','SERVO 0 103','SERVO 7 174','SERVO 4 60'])await cmd(c)})()"); await asyncio.sleep(1); await js("Music.play('song',2)"); await asyncio.sleep(1); await click("#dnTracks"); ok(await until("dnTracks.classList.contains('on') && dnState.textContent==='dancing'"), "tracks dance: " + await js("dnSay.textContent")); await asyncio.sleep(3.5); ok(await js("dnTracks.classList.contains('on')"), "still after 3.5 s: the page keeps it alive")
            await click("#dnArm"); ok(await until("dnArm.classList.contains('on')&&dnTracks.classList.contains('on')"), "both: " + await js("dnSay.textContent")); await shot("d3_both", "#dnPlate"); await click("#dnTracks"); ok(await until("dnArm.classList.contains('on')&&!dnTracks.classList.contains('on')"), "only the arm")
            await js("dnWild.value=4;dnWild.dispatchEvent(new Event('input'));dnWild.dispatchEvent(new Event('change'))"); await click("#dnLate"); ok(await until("dnShift.textContent==='+20 ms' && dnWildTxt.textContent==='Wild'"), "sliders"); t = await js("[...document.querySelectorAll('button')].find(b=>b.textContent.trim()==='STOP').click()"); ok(await until("dnState.textContent==='off'"), "STOP: " + await js("dnSay.textContent")); await shot("d4_stop", "#dnPlate")
            await c("Page.reload"); await until("document.readyState==='complete'&&window.Music&&!!document.querySelector('#dnPlate')", 20); ok(await until("dnShift.textContent==='+20 ms' && dnState.textContent==='off'"), "opened again: off, sliders kept"); ok(await js("document.documentElement.scrollWidth<=innerWidth"), "nothing wider than the screen"); ok(not errs, "no errors in the console " + str(errs[:4]))
    finally: ch.kill(); srv.kill()
    print(name, "FAILS", fails)
asyncio.run(main())
