# Workshop > Servos > Channels in Chrome, phone and laptop size. page.py <pi folder> <port> <empty work folder> <phone|laptop>
import asyncio, base64, json, pathlib, shutil, subprocess, sys, tempfile, aiohttp
SRC, port, out, name = pathlib.Path(sys.argv[1]).resolve(), int(sys.argv[2]), pathlib.Path(sys.argv[3]).resolve(), sys.argv[4]; W, H, mob = (390, 844, True) if name == "phone" else (1366, 900, False); dbg = 9371 + mob; fails = 0
PI = out / ("pi_" + name); shutil.copytree(SRC, PI, ignore=shutil.ignore_patterns("logs", "music", "snapshots", "__pycache__"), dirs_exist_ok=True)
C = json.loads((PI / "config.json").read_text()); T = lambda **s: {"servos": s, "taught": True}; C["poses"].update(shoulder_pick=T(shoulder=150), shoulder_carry=T(shoulder=90), claw_open=T(claw_l=174, claw_r=60), claw_closed=T(claw_l=83, claw_r=130)); (PI / "config.json").write_text(json.dumps(C))
def ok(x, t):
    global fails; fails += not x; print("ok  " if x else "FAIL", name, t, flush=True)
async def main():
    errs, wait, n = [], {}, 0; srv = subprocess.Popen([sys.executable, "server.py", "--sim", "--http", str(port)], cwd=PI, stdout=open(out / f"srv_{name}.log", "w"), stderr=subprocess.STDOUT)
    ch = subprocess.Popen(["C:/Program Files/Google/Chrome/Application/chrome.exe", "--headless=new", f"--remote-debugging-port={dbg}", f"--user-data-dir={tempfile.mkdtemp()}", "--no-first-run", "--mute-audio", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        async with aiohttp.ClientSession() as s:
            for u in (f"http://127.0.0.1:{port}/", f"http://127.0.0.1:{dbg}/json"):
                for _ in range(100):
                    try:
                        async with s.get(u) as r: T = await r.text(); break
                    except aiohttp.ClientError: await asyncio.sleep(.25)
            ws = await s.ws_connect(next(t for t in json.loads(T) if t["type"] == "page")["webSocketDebuggerUrl"], max_msg_size=0)
            async def rd():
                async for m in ws:
                    d = json.loads(m.data)
                    if "id" in d: wait.pop(d["id"]).set_result(d)
                    elif d["method"] == "Runtime.exceptionThrown" or d["method"] == "Log.entryAdded" and d["params"]["entry"]["level"] == "error": errs.append(str(d["params"])[:300])
            t = asyncio.ensure_future(rd())
            async def c(m, **p):
                nonlocal n; n += 1; wait[n] = f = asyncio.get_running_loop().create_future(); await ws.send_str(json.dumps({"id": n, "method": m, "params": p})); return (await asyncio.wait_for(f, 30)).get("result", {})
            async def js(e): return (await c("Runtime.evaluate", expression=e, returnByValue=True, awaitPromise=True)).get("result", {}).get("value")
            async def shot(k, sel="#chRows"): await js(f"document.querySelector('{sel}').scrollIntoView({{block:'center'}})"); await asyncio.sleep(.6); (out / f"{name}_{k}.png").write_bytes(base64.b64decode((await c("Page.captureScreenshot", format="png"))["data"]))
            pick = lambda i, v: js(f"(()=>{{const e=document.querySelector('#chRows select[data-id={i}]'); e.value={v}; e.dispatchEvent(new Event('change')); return document.querySelector('#chState').textContent+'|'+document.querySelector('#chSave').disabled}})()")
            async def go():
                await c("Page.navigate", url=f"http://127.0.0.1:{port}/"); await asyncio.sleep(5); await js("openTab('shop'); document.querySelector('[data-sub=servos]').click()"); await asyncio.sleep(.7)
            for d in ("Page", "Runtime", "Log"): await c(d + ".enable")
            await c("Emulation.setDeviceMetricsOverride", width=W, height=H, deviceScaleFactor=2, mobile=mob); await go()
            st = "document.querySelector('#chState').textContent+'|'+document.querySelector('#chSave').disabled"; low = "[...document.querySelectorAll('#servoRows .sv')].map(r=>r.querySelector('small').textContent.split(' ')[0]+' '+r.querySelector('input').value).join(', ')"
            r = await js(low); ok(r.startswith("CH1 "), f"sliders: {r}"); r = await js(st); ok(r == "saved on the robot|true", r); await shot("0_channels")
            await js("Promise.all(['ARM 1','SERVO 1 120','SERVO 7 100'].map(x=>send(x)))"); await asyncio.sleep(1); r = await pick("shoulder", 5); ok(r == "switch ARM off to save|true", r); await shot("1_armed")
            await js("send('ARM 0')"); await asyncio.sleep(.8); r = await js(st); ok(r == "not saved yet|false", r)
            r = await pick("shoulder", 7); ok(r == "two servos on CH7|true", r); await shot("2_twice"); await js("document.querySelector('#chUndo').click()"); r = await js(st); ok(r == "saved on the robot|true", "Undo: " + r)
            await pick("shoulder", 7); r = await pick("claw_l", 1); ok(r == "not saved yet|false", "swapped: " + r); await js("document.querySelector('#chSave').click()"); await asyncio.sleep(1.2)
            r = await js(st); ok(r == "saved on the robot|true", r); r = await js(low); ok(r.startswith("CH7 120, CH1 100"), f"sliders went along with their servos: {r}"); await shot("3_saved"); await js("document.querySelector('#toasts').innerHTML=''"); await shot("4_sliders", "#servoPanel h2")
            await go(); r = await js(low); ok(r.startswith("CH7 120, CH1 100"), f"after loading the page again: {r}")
            await js("send('ARM 1')"); await js("(()=>{const e=document.querySelector('#servoRows input'); e.value=110; e.dispatchEvent(new Event('input'))})()")
            for _ in range(20):                              # the simulated songs are examined at the start, that can hold everything up
                await asyncio.sleep(.3); r = await js("tel.sv.join()")
                if "110" in r: break
            await asyncio.sleep(.6); r = await js("tel.sv.join()"); ok(r.split(",")[7] == "110" and r.split(",")[1] == "-1", f"the shoulder slider moves channel 7 only: {r}")
            r = await js("(()=>{const g=tel.sc; delete lastTel.sc; renderChannels(); const x=" + st + "; lastTel.sc=g; return x})()"); ok(r == "needs the new firmware|true", r)
            ok(not await js("document.documentElement.scrollWidth > innerWidth"), "fits the width of the screen"); ok(not errs, f"no errors in the console {errs}"); t.cancel()
    finally: ch.terminate(); srv.terminate()
    ok("Traceback" not in (out / f"srv_{name}.log").read_text(errors="replace"), "no errors in the server log"); print("SOMETHING FAILED" if fails else "ALL OK")
asyncio.run(main())
