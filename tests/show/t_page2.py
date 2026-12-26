# second step: a video alone, video formats, save / back / list, only the video, a run is on. Chrome (headless) against server.py --sim, on a copy of the pi folder. t_page.py <pi folder> <phone|laptop> <port> 
import asyncio, base64, json, os, pathlib, shutil, subprocess, sys, aiohttp
SRC, name, port = pathlib.Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]); plain = "plain" in sys.argv; W, H, MOB = (390, 844, True) if name == "phone" else (1366, 768, False)
S = pathlib.Path(__file__).parent.resolve(); PI = S / f"run_{name}"; shutil.rmtree(PI, ignore_errors=True); shutil.copytree(SRC, PI, ignore=shutil.ignore_patterns("music", "logs", "__pycache__")); shutil.copy(S / "mat/song.wav", PI / "static/game/mat.wav"); (S / "shots").mkdir(exist_ok=True); cfg = S / f"cfg_{name}.json"; shutil.copy(PI / "config.json", cfg); fails = 0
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
            await js("""window.rec=async(type,snd,sec,name)=>{const ac=new AudioContext(),b=await ac.decodeAudioData(await(await fetch('/game/mat.wav')).arrayBuffer()),s=ac.createBufferSource(),d=ac.createMediaStreamDestination(),c=document.createElement('canvas');c.width=320;c.height=180;const g=c.getContext('2d'),t=setInterval(()=>{const x=ac.currentTime;g.fillStyle='#123';g.fillRect(0,0,320,180);g.fillStyle='#fd8';g.beginPath();g.arc(160+110*Math.sin(x*2),90+50*Math.cos(x*3),30,0,7);g.fill()},40);s.buffer=b;s.connect(d);const m=new MediaRecorder(new MediaStream([...c.captureStream(25).getTracks(),...(snd?d.stream.getTracks():[])]),{mimeType:type}),P=[];m.ondataavailable=e=>P.push(e.data);const o=new Promise(r=>m.onstop=r);m.start();s.start(0,8);await new Promise(r=>setTimeout(r,sec*1000));m.stop();await o;clearInterval(t);return new File([new Blob(P)],name,{type:type.split(';')[0]})};window.give=(f)=>{const d=new DataTransfer();d.items.add(f);ssNewVid.files=d.files;ssNewVid.dispatchEvent(new Event('change'))}""")
            print("     this Chrome plays:", await js("Object.entries({'mp4 h264':'video/mp4; codecs=\"avc1.640028,mp4a.40.2\"','mp4 hevc (iPhone)':'video/mp4; codecs=\"hvc1.1.6.L120.90,mp4a.40.2\"','mov':'video/quicktime','webm vp9':'video/webm; codecs=\"vp9,opus\"','av1':'video/mp4; codecs=\"av01.0.05M.08\"','mkv':'video/x-matroska'}).map(([k,v])=>k+': '+(document.createElement('video').canPlayType(v)||'no')).join(', ')"))
            r = await js("['video/mp4;codecs=avc1.42E01E,mp4a.40.2','video/mp4;codecs=avc1,opus','video/mp4;codecs=vp9,opus','video/webm;codecs=vp8,opus'].filter(t=>MediaRecorder.isTypeSupported(t))"); print("     can record", r); mp4 = next((x for x in r if "mp4" in x), None)
            done = "!ssView.hidden && !ssMake.disabled && ssSay.textContent.startsWith('Done')"
            for i, (t, nm) in enumerate(([(mp4, "My clip.mp4")] if mp4 else []) + [("video/webm;codecs=vp8,opus", "Second one.webm")]):
                await js(f"rec('{t}',true,14,'{nm}').then(give)"); g = await until(done + f" && ssSong.value==='{nm.rsplit('.')[0]}'", 80); ok(g, f"only a video, {t}: " + await js("ssSay.textContent")); 
                f = json.loads((PI / "music/shows" / (nm.rsplit(".")[0] + ".json")).read_text("utf-8")); ok(f["video"]["shift"] == 0 and not f["video"]["loop"] and not f["lines"], f"the video is the song: {f['video']['n']/10} s of pictures, song {await js('ssParts.children.length')} parts"); await js("ssSay.textContent=''")
            if mp4:
                await js(f"rec('{mp4}',true,4,'iphone.mov').then(async f=>{{const b=new Uint8Array(await f.arrayBuffer());b.set([0x71,0x74,0x20,0x20],8);give(new File([b],'iPhone.mov',{{type:'video/quicktime'}}))}})"); ok(await until(done + " && ssSong.value==='iPhone'", 60), "a .mov file: " + await js("ssSay.textContent"))
            nf = await js("Music.files().length"); await js("rec('video/webm;codecs=vp8',false,4,'silent.webm').then(give)"); ok(await until("/no sound|or it has none/.test(ssSay.textContent)", 30), "without sound: " + await js("ssSay.textContent")); await js("ssSay.textContent='';give(new File([new Uint8Array(50000)],'bad.mp4',{type:'video/mp4'}))"); ok(await until("/can't show the picture/.test(ssSay.textContent)", 30), "not readable: " + await js("ssSay.textContent")); ok(await js("Music.files().length") == nf, "nothing of the bad ones is on the Pi")
            await click("#ssList .chip:last-child"); ok(await until("!ssView.hidden"), "a saved show opened from the list, " + str(await js("[...ssList.children].map(b=>b.textContent)"))); await asyncio.sleep(2); nm = await js("ssSong.value"); ok(await js("ssState.textContent") == "saved on the robot" and "Saved" in await js("ssSave.textContent"), "says saved: " + await js("ssSaved.textContent")); await shot("6_saved")
            await click("#ssLook .chip[data-k=video]"); ok(await until("[...ssParts.children].every(b=>b.textContent==='Video') && ssState.textContent==='changed, not saved'"), "only the video, not saved yet: " + await js("ssSaved.textContent")); await shot("7_changed"); await click("#ssPlay"); await asyncio.sleep(3); await shot("8_video"); ok(await js("Music.now().pos>1"), "it plays")
            await click("#ssBack"); ok(await until("ssState.textContent==='saved on the robot' && ssBack.hidden && !ssMix.disabled"), "back to the saved one"); await click("#ssLook .chip[data-k=video]"); ok(await until("!ssBack.hidden && !ssMix.disabled"), "changed again"); await click("#ssSave"); ok(await until("ssState.textContent==='saved on the robot'"), "saved")
            await c("Page.reload"); await until("document.readyState==='complete'&&window.Music&&!!document.querySelector('#ssPlate')", 20); await js("document.querySelector('#boot')?.click()"); ok(await until(f"!ssView.hidden && ssSong.value==={json.dumps(nm)} && ssState.textContent==='saved on the robot' && document.querySelector('#ssLook .sel').dataset.k==='video'", 10), "after opening the page again: still there, only the video " + str(await js("[ssView.hidden,ssSong.value,ssState.textContent,ssSay.textContent,[...document.querySelectorAll(\"#ssLook .sel\")].map(b=>b.dataset.k)]")))
            (PI / "RUN").write_text(""); await asyncio.sleep(.6); q = await js("Promise.all([fetch('/shows'),fetch('/show/'+encodeURIComponent(ssSong.value)+'/script'),fetch('/show/'+encodeURIComponent(ssSong.value)+'/wall'),fetch('/show/'+encodeURIComponent(ssSong.value)+'/lines',{method:'POST',body:'{}'}),fetch('/music/new',{method:'POST',body:new Uint8Array(100000)})].map(p=>p.then(r=>r.status)))"); ok(q == [409] * 5, "a run is on: the Pi refuses all work for shows and songs " + str(q))
            await js("ssList.children[0].click()"); ok(await until("ssSay.textContent.startsWith('A run is on')"), "the page says so"); (PI / "RUN").unlink(); ok(await until("!ssView.hidden", 9), "afterwards the show comes back by itself"); ok(await js("document.documentElement.scrollWidth<=innerWidth"), "nothing wider than the screen"); errs[:] = [e for e in errs if '409' not in e]; ok(not errs, "no errors in the console " + str(errs[:4]))
    finally: ch.kill(); srv.kill()
    print(name, "FAILS", fails)
asyncio.run(main())
