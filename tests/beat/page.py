# music tab in Chrome (headless) against server.py --sim, on a copy of the pi folder. page.py <phone|laptop> <port>
import asyncio, base64, json, os, pathlib, shutil, subprocess, sys, wave, aiohttp, numpy as np
name, port = sys.argv[1], int(sys.argv[2]); W, H, MOB = (390, 844, True) if name == "phone" else (1366, 768, False)
S = pathlib.Path(__file__).parent; PI = S / f"new_{name}"; M = PI / "music"
if PI.exists(): shutil.rmtree(PI)
shutil.copytree(S / "pi_new", PI); M.mkdir(exist_ok=True)
A, B = "8de4300079a7c7b0eb208c1c0c913658", "d88192f736cb6bb4b91c8a9b9864edd3"
def wav(p, hz, s):
    t = np.arange(int(44100 * s)); x = (np.sin(t * hz * 6.283 / 44100) * (9000 * (t % 22050 < 9000))).astype("<i2")
    with wave.open(str(p), "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100); w.writeframes(x.tobytes())
[shutil.copy(S.parent / "live/pi/music" / f"{k}.wav", M / f"{k}.wav") for k in (A, B)]; wav(S / f"up_{name}.wav", 520, 6)
(M / "index.json").write_text(json.dumps({A: {"len": 28.7, "bpm": 109.91, "off": .203}, B: {"len": 34.7, "bpm": 115.05, "off": .226}}))
raw = {k: (M / f"{k}.wav").read_bytes() for k in (A, B)}
cfg = S / f"ncfg_{name}.json"; shutil.copy(PI / "config.json", cfg)
fails = 0
def ok(c, t):
    global fails; fails += not c; print("ok  " if c else "FAIL", name, t, flush=True)
async def main():
    env = {**os.environ, "PYTHONPATH": str(S.parent / "cvlib")}
    srv = subprocess.Popen([sys.executable, "server.py", "--sim", "--http", str(port), "--config", str(cfg)], cwd=PI, env=env, stdout=open(S / f"nsrv_{name}.log", "w"), stderr=subprocess.STDOUT)
    prof = S / f"nprof_{name}"; shutil.rmtree(prof, ignore_errors=True)
    ch = subprocess.Popen(["C:/Program Files/Google/Chrome/Application/chrome.exe", "--headless=new", f"--remote-debugging-port={port + 1000}", f"--user-data-dir={prof}", "--no-first-run", "--mute-audio", "--autoplay-policy=no-user-gesture-required", "--enable-unsafe-swiftshader", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    errs, wait, n = [], {}, 0
    try:
        async with aiohttp.ClientSession() as s:
            async def up(u):
                for _ in range(60):
                    try:
                        async with s.get(u) as r: return await r.text()
                    except aiohttp.ClientError: await asyncio.sleep(.25)
                raise SystemExit("no answer: " + u)
            await up(f"http://127.0.0.1:{port}/"); T = json.loads(await up(f"http://127.0.0.1:{port + 1000}/json"))
            ws = await s.ws_connect(next(t for t in T if t["type"] == "page")["webSocketDebuggerUrl"], max_msg_size=0)
            async def reader():
                async for m in ws:
                    d = json.loads(m.data)
                    if "id" in d: wait.pop(d["id"]).set_result(d)
                    elif d["method"] == "Runtime.exceptionThrown": errs.append(d["params"]["exceptionDetails"].get("exception", {}).get("description", "?")[:300])
                    elif d["method"] == "Runtime.consoleAPICalled" and d["params"]["type"] in ("error", "warning"): errs.append("console " + str([a.get("value") for a in d["params"]["args"]])[:300])
                    elif d["method"] == "Log.entryAdded" and d["params"]["entry"]["level"] == "error": errs.append("log " + d["params"]["entry"]["text"][:200] + " " + d["params"]["entry"].get("url", ""))
            rd = asyncio.ensure_future(reader())
            async def c(m, **p):
                nonlocal n; n += 1; wait[n] = f = asyncio.get_running_loop().create_future(); await ws.send_str(json.dumps({"id": n, "method": m, "params": p})); return (await asyncio.wait_for(f, 25)).get("result", {})
            async def js(e):
                r = await c("Runtime.evaluate", expression=e, awaitPromise=True, returnByValue=True, userGesture=True)
                if "exceptionDetails" in r: raise RuntimeError(e[:80] + " -> " + r["exceptionDetails"]["exception"]["description"][:300])
                return r["result"].get("value")
            async def until(e, t=8):
                for _ in range(int(t / .1)):
                    if await js(e): return True
                    await asyncio.sleep(.1)
                return False
            async def click(sel):      # a real mouse click in the middle of it
                x, y, hit = await js(f"(()=>{{const e={sel};e.scrollIntoView({{block:'center',behavior:'instant'}});const r=e.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2,h=document.elementFromPoint(x,y);return [x,y,!!h&&(h===e||e.contains(h)||h.contains(e))]}})()")
                if not hit: ok(False, "something covers " + sel + " " + str(await js(f"(()=>{{const h=document.elementFromPoint({x},{y});return [{x},{y},innerWidth,innerHeight,h&&h.outerHTML.slice(0,160)]}})()")))
                for t in ("mousePressed", "mouseReleased"): await c("Input.dispatchMouseEvent", type=t, x=x, y=y, button="left", clickCount=1)
                await asyncio.sleep(.15)
            async def typ(sel, text): await js(f"{sel}.focus();{sel}.select()"); await c("Input.insertText", text=text)
            async def shot(f, sel=None):
                await js("document.querySelectorAll('.toast').forEach(t=>t.remove())"); await js(f"({sel or 'document.body'}).scrollIntoView({{block:'start',behavior:'instant'}});scrollBy(0,-110)"); await asyncio.sleep(.5)
                (S / "shots" / f"{name}_{f}.png").write_bytes(base64.b64decode((await c("Page.captureScreenshot", format="png"))["data"]))
            for d in ("Runtime", "Log", "Page", "DOM"): await c(d + ".enable")
            await c("Emulation.setDeviceMetricsOverride", width=W, height=H, deviceScaleFactor=2, mobile=MOB)
            await c("Page.addScriptToEvaluateOnNewDocument", source="window.__sent=[];const s0=WebSocket.prototype.send;WebSocket.prototype.send=function(d){__sent.push(d);return s0.call(this,d)}")
            Q = "document.querySelector"; own = lambda i: f"document.querySelectorAll('#mpMine .own')[{i}]"; names = "[...document.querySelectorAll('#mpMine .grp,#mpMine .own>button:first-child b')].map(e=>e.className==='grp'?'# '+e.firstChild.data:e.textContent)"
            async def go():
                await c("Page.navigate", url=f"http://127.0.0.1:{port}/#music"); ok(await until(f"document.readyState==='complete'&&{Q}('#mpMine')?.children.length>0", 15), "page open, songs there"); await js("document.querySelector('#boot')?.click()"); await until("!document.querySelector('#boot')||getComputedStyle(document.querySelector('#boot')).display==='none'||document.querySelector('#boot').hidden", 10); await asyncio.sleep(.8)
            await go(); st = "(()=>{const t=lastTel;return {dn:t.dn||null,led:t.led,fc:t.fc,scr:t.scr}})()"
            ok(await js("!!mpLeds && !mpLeds.classList.contains('on') && mpLeds.getBoundingClientRect().right<=innerWidth"), "LEDs button there, off at first"); await shot("a_player")
            await click(f"{Q}('#mpLeds')"); ok(await until("mpLeds.classList.contains('on')"), "LEDs on"); ok(json.loads(cfg.read_text())["audio"]["leds"] is True, "kept in the config of the test"); await shot("b_leds_on")
            await until("!!lastTel", 5); await asyncio.sleep(14)
            # robot speaker
            await click(f"{Q}('#mpOut [data-o=robot]')"); await click(own(0) + ".firstChild"); ok(await until("lastTel.dn && lastTel.led.mus", 8), "song on the robot: face dances, LEDs follow " + str(await js(st)))
            d1 = await js("lastTel.dn"); await asyncio.sleep(1.5); d2 = await js("lastTel.dn"); ok(1500 < d2[1] - d1[1] < 4500, f"the beat runs on: {d1} {d2}")
            await click(own(1) + ".firstChild"); await asyncio.sleep(1.5); d3 = await js("lastTel.dn"); ok(d3 and (d3[0], d3[4]) != (d2[0], d2[4]), f"the other song: another dance {d3}")
            await js("ledMa.scrollIntoView&&0"); ok("with the music" in await js("ledMa.textContent"), "LED card says it")
            await click(f"{Q}('#mpLeds')"); ok(await until("!lastTel.led.mus && lastTel.dn", 5), "LEDs off: own light, the face goes on dancing"); await click(f"{Q}('#mpLeds')"); await click(f"{Q}('#mpStop')"); ok(await until("!lastTel.dn && !lastTel.led.mus", 5), "stop: both over")
            # this device
            await click(f"{Q}('#mpOut [data-o=here]')"); await js("__sent.length=0"); await click(own(0) + ".firstChild"); ok(await until("lastTel.dn", 8), "song on this device: the face on the robot dances too"); await asyncio.sleep(5)
            sent = [json.loads(x) for x in await js("__sent.filter(x=>x.includes('audio_here'))")]; ok(2 <= len(sent) <= 8, f"{len(sent)} reports in 5 s"); ok(all(isinstance(x.get("id"), int) and x.get("key") for x in sent) and not await js("/timeout/.test(document.querySelector('.toasts')?.textContent||'')"), "the Pi answers them: " + str(sent[1]))
            await js("mpSeek.value=600;mpSeek.onchange()"); await asyncio.sleep(.6); p = json.loads((await js("__sent.filter(x=>x.includes('audio_here'))"))[-1]); ok(abs(p.get("pos", 0) - .6 * 28.7) < 1.2, f"after a jump it is told at once: {p.get('pos')}")
            await click(f"{Q}('#mpStop')"); ok(await until("!lastTel.dn", 4), "stop on this device: the face stops dancing")
            await go(); 
            # the face on the page
            await click(f"{Q}('#mpOut [data-o=robot]')")
            for i in (0, 1): await click(own(i) + ".firstChild"); await asyncio.sleep(1.2); await js("document.querySelector('[data-tab=shop],[data-t=shop]')?.click(); typeof show==='function'&&0"); await js("location.hash='#shop'"); await asyncio.sleep(.8); await js("fcCv.scrollIntoView({block:'center'})"); [ (S / "shots" / f"{name}_c_face{i}{k}.png").write_bytes(base64.b64decode((await c("Page.captureScreenshot", format="png"))["data"])) or await asyncio.sleep(.12) for k in range(2) ]; await js("location.hash='#music'"); await asyncio.sleep(.8)
            ok(all("vol" in x for x in sent), "the volume of this device is told: " + str(sent[-1].get("vol")))
            t = await js("(async()=>{const t0=performance.now();const r=await send('ESTOP');return [r.ok,Math.round(performance.now()-t0)]})()"); ok(t[0] and t[1] < 400, f"STOP is confirmed after {t[1]} ms")
            await js("estop()"); await asyncio.sleep(.3); ok(not await js("/NO ANSWER/.test(document.querySelector('#banner').textContent)"), "STOP with an answer: no warning")
            await js("window.__s=window.send; window.send=async()=>({ok:false,data:'NO_ANSWER'})"); await js("estop()"); await asyncio.sleep(.4); w = await js("document.querySelector('#banner').textContent"); ok("NO ANSWER" in w, "STOP without an answer: " + w); (S / "shots" / f"{name}_stop.png").write_bytes(base64.b64decode((await c("Page.captureScreenshot", format="png"))["data"])); await js("window.send=window.__s")
            ok(await js("/^\\d+$/.test(document.querySelector('#crcErr').textContent)"), "bad lines: " + await js("document.querySelector('#crcErr').textContent")); ok("DMA" in await js("document.querySelector('#fwInfo').title"), "LED strip: " + (await js("document.querySelector('#fwInfo').title")).replace(chr(10), " | "))
            await click(f"{Q}('#mpStop')"); ok(not errs, "no errors in the console " + str(errs)); rd.cancel()
    finally:
        ch.kill(); srv.kill()
    print(name, "FAILED" if fails else "all fine", fails)
asyncio.run(main())
