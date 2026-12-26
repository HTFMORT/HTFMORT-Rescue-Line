# the song show from upload to show in Chrome (headless) against server.py --sim, on a copy of the pi folder. t_page.py <pi folder> <phone|laptop> <port> [plain]
import asyncio, base64, json, os, pathlib, shutil, subprocess, sys, aiohttp
SRC, name, port = pathlib.Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]); plain = "plain" in sys.argv; W, H, MOB = (390, 844, True) if name == "phone" else (1366, 768, False)
S = pathlib.Path(__file__).parent.resolve(); PI = S / f"run_{name}"; shutil.rmtree(PI, ignore_errors=True); shutil.copytree(SRC, PI, ignore=shutil.ignore_patterns("music", "logs", "__pycache__")); (S / "shots").mkdir(exist_ok=True); cfg = S / f"cfg_{name}.json"; shutil.copy(PI / "config.json", cfg); fails = 0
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
            await file("#ssSongFile", "song.wav"); ok(await until("ssForm.hidden===false && ssSay.textContent.includes('Now the lyrics')", 30), "song added from the show section: " + await js("ssSay.textContent"))
            await file("#ssTxtFile", "plain.txt" if plain else "song.lrc"); ok(await until("ssText.value.length>100"), "lyrics file read"); await file("#ssVidFile", "clip.webm"); await asyncio.sleep(.3); await shot("1_form"); await click("#ssMake")
            ok(await until("!ssView.hidden", 90), "show made: " + await js("ssSay.textContent")); print("    ", await js("ssTimes.textContent"), "|", await js("[...ssParts.children].map(b=>b.textContent).join(' ')")); await asyncio.sleep(1.5); await shot("2_show")
            h = json.loads(next((PI / "music/shows").glob("*.json")).read_text("utf-8")); print("     video", {k: v for k, v in (h["video"] or {}).items()}, "cards", len(h["cards"])); ok(h["video"] and abs(h["video"]["shift"]) < .15 or name == "none", "video lined up or looped"); ok(any(k.startswith("0 ") and any("\u0600" <= x <= "\u06ff" for x in k) for k in h["cards"]), "Arabic lines have pictures")
            shutil.rmtree(S / f"shows_{name}", ignore_errors=True); shutil.copytree(PI / "music", S / f"shows_{name}")
            await click("#ssPlay"); ok(await until("Music.now()&&Music.now().pos>1"), "it plays"); await js("Music.seek(12.6)"); await asyncio.sleep(1.2); await shot("3_arabic"); await js("Music.seek(33)"); await asyncio.sleep(1.0); await shot("4_loud")
            fps = await js("new Promise(r=>{const s=document.querySelector('#ssScreen').getContext('2d'),o=s.putImageData;let n=0;s.putImageData=function(...a){n++;return o.apply(s,a)};setTimeout(()=>{delete s.putImageData;r(n/2)},2000)})"); ok(fps > 15, f"preview {fps:.0f} pictures/s"); ok(await js("lastTel?.dn?.length===5"), "the robot (simulated) dances to it")
            log = lambda: [l.split(" ", 2) for l in (PI / "sent.log").read_text("utf-8").splitlines()]; K = [l[1] for l in log()]; ok(all(K.count(k) > 3 for k in ("FM", "FK", "FV", "FP", "FY", "FZ", "FI")), "lines to the robot: " + " ".join(f"{k} {K.count(k)}" for k in sorted(set(K))))
            (PI / "RUN").write_text(""); await asyncio.sleep(1); t1 = float(log()[-1][0]); await asyncio.sleep(2); q = [l for l in log() if float(l[0]) > t1 and l[1] in ("FM", "FK", "FV", "FP", "FY", "FZ", "FI")]; ok(not q, "a run is on: nothing of the show is sent " + str(q[:2])); e = await js("fetch('/show/song/change',{method:'POST',body:'{}'}).then(r=>r.status)"); ok(e == 409, "and nothing can be changed"); (PI / "RUN").unlink(); await asyncio.sleep(1.5); ok([l[1] for l in log()][-60:].count("FV") > 5, "after the run it goes on")
            if name == "phone":                                  # a video whose sound begins 5 s into the song
                await js("""(async()=>{Music.play('file','song');document.querySelector('#mpStop').click();const ac=new AudioContext(),b=await ac.decodeAudioData(await(await fetch('/music/song')).arrayBuffer()),s=ac.createBufferSource(),d=ac.createMediaStreamDestination(),c=document.createElement('canvas');c.width=160;c.height=120;const g=c.getContext('2d'),t=setInterval(()=>{g.fillStyle='#000';g.fillRect(0,0,160,120);g.fillStyle='#fff';g.fillRect(ac.currentTime*40%160,40,30,30)},40);s.buffer=b;s.connect(d);const m=new MediaRecorder(new MediaStream([...c.captureStream(25).getTracks(),...d.stream.getTracks()])),P=[];m.ondataavailable=e=>P.push(e.data);const o=new Promise(r=>m.onstop=r);m.start();s.start(0,5);await new Promise(r=>setTimeout(r,16000));m.stop();await o;clearInterval(t);const f=new DataTransfer();f.items.add(new File([new Blob(P)],'rec.webm',{type:'video/webm'}));document.querySelector('#ssEdit').click();const q=document.querySelector('#ssVidFile');q.files=f.files;q.dispatchEvent(new Event('change'))})()""")
                await click("#ssMake"); ok(await until("!ssView.hidden", 60), "made again with another video: " + await js("ssSay.textContent")); h = json.loads(next((PI / "music/shows").glob("*.json")).read_text("utf-8")); print("     video", h["video"]); ok(abs(h["video"]["shift"] - 5) < .15 and not h["video"]["loop"], "its place in the song found by the sound")
            await until("!ssMix.disabled")
            if plain or name == "laptop":
                await click("#ssTapGo"); await asyncio.sleep(.8); await shot("5_tap"); k = await js("(document.querySelector('#ssTapAt').textContent.match(/of (\\d+)/)||[])[1]")
                for i in range(int(k)): await click("#ssTapNow"); await asyncio.sleep(.12)
                ok(await until("ssTimes.textContent==='tapped by you'", 6), "tapped once through: times kept"); await js("Music.seek(1)")
            m = await js("[...ssParts.children].map(b=>b.textContent).join()"); await click("#ssMix"); await asyncio.sleep(1.2); ok(m != await js("[...ssParts.children].map(b=>b.textContent).join()"), "another mix"); await click("#ssLook .chip[data-k=face]"); ok(await until("[...ssParts.children].every(b=>b.textContent==='Face')"), "only the face")
            await click("#ssLate"); ok(await until("ssOff.textContent==='+0.1 s'"), "later 0.1 s"); await click("#ssEdit"); ok(await js("!ssForm.hidden && ssText.value.length>100"), "edit shows the lyrics"); await click("#ssCancel"); ok(await js("document.documentElement.scrollWidth<=innerWidth"), "nothing wider than the screen")
            keep = PI / "music/shows"; await click("#ssDel"); await click("#ssDel"); ok(await until("ssView.hidden && !ssForm.hidden"), "show deleted"); ok(not list(keep.glob("*")), "its files are gone, the song is there"); errs[:] = [e for e in errs if '409' not in e]; ok(not errs, "no errors in the console " + str(errs[:4]))
    finally: ch.kill(); srv.kill()
    print(name, "FAILS", fails)
asyncio.run(main())
