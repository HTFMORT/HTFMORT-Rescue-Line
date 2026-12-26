# lyrics of the whole song under a short clip (times after the end), the note about it, tapping when the song ends too early, sharp video with Arabic words. t_words.py <pi folder> <phone|laptop> <port>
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
            C = "!ssView.hidden && !ssMake.disabled && ssSay.textContent.startsWith('Done')"
            await js("""window.busy=async(type,sec,name)=>{const ac=new AudioContext(),b=await ac.decodeAudioData(await(await fetch('/game/mat.wav')).arrayBuffer()),s=ac.createBufferSource(),d=ac.createMediaStreamDestination(),c=document.createElement('canvas');c.width=640;c.height=360;const g=c.getContext('2d'),t=setInterval(()=>{const x=ac.currentTime,q=g.createLinearGradient(0,0,640,360);q.addColorStop(0,`hsl(${x*40},80%,55%)`);q.addColorStop(1,`hsl(${x*40+120},80%,20%)`);g.fillStyle=q;g.fillRect(0,0,640,360);for(let i=0;i<60;i++){g.fillStyle=`hsl(${i*31+x*50},90%,${30+i%5*12}%)`;g.beginPath();g.arc(320+280*Math.sin(i*2.4+x*(1+i%3)),180+160*Math.cos(i*1.7+x),6+i%7*4,0,7);g.fill()}g.fillStyle='#fff';g.font='bold 60px sans-serif';g.fillText('HTFMORT '+x.toFixed(1),120,200)},40);s.buffer=b;s.connect(d);const m=new MediaRecorder(new MediaStream([...c.captureStream(25).getTracks(),...d.stream.getTracks()]),{mimeType:type,videoBitsPerSecond:6e6}),P=[];m.ondataavailable=e=>P.push(e.data);const o=new Promise(r=>m.onstop=r);m.start();s.start(0,8);await new Promise(r=>setTimeout(r,sec*1000));m.stop();await o;clearInterval(t);return new File([new Blob(P)],name,{type:type.split(';')[0]})}""")
            await js("busy('video/webm;codecs=vp8,opus',16,'Party.webm').then(give)"); ok(await until(C + " && ssSong.value==='Party'", 90), "made: " + await js("ssSay.textContent"))
            T = "\\n".join(f"[0{(56+k*2.6)//60:.0f}:{(56+k*2.6)%60:05.2f}]{w}" for k, w in enumerate(["\u0647\u0630\u0627 \u0631\u0648\u0628\u0648\u062a \u0635\u063a\u064a\u0631", "\u064a\u0645\u0634\u064a \u0639\u0644\u0649 \u0627\u0644\u062e\u0637", "\u0648\u064a\u0631\u0642\u0635 \u0645\u0639 \u0627\u0644\u0645\u0648\u0633\u064a\u0642\u0649", "\u0648\u0627\u062d\u062f \u0627\u062b\u0646\u0627\u0646 \u062b\u0644\u0627\u062b\u0629", "HTFMORT", "\u0646\u062d\u0648 \u0627\u0644\u0646\u0647\u0627\u064a\u0629", "\u0633\u0637\u0631 \u0633\u0627\u0628\u0639", "\u0633\u0637\u0631 \u062b\u0627\u0645\u0646"]))
            await click("#ssEdit"); await js(f"ssText.value='{T}'"); await click("#ssMake"); ok(await until(C, 60), "with lyrics: " + await js("ssSay.textContent")); print("     note:", await js("ssWords.textContent")); ok(await js("!ssWords.hidden && ssWords.textContent.includes('0:56')"), "the page says what is wrong with the times")
            F = json.loads((PI / "music/shows/Party.json").read_text("utf-8")); ok(F["lines"][0]["t"] == 56, "the file keeps his own times")
            for st in ("dots", "sharp"):
                (PI / "sent.log").read_text("utf-8"); a = len((PI / "sent.log").read_text("utf-8").splitlines()); await click(f"#ssStyle .chip[data-k={st}]"); await until("!ssMix.disabled"); await click("#ssPlay"); await js("Music.seek(0)"); await asyncio.sleep(5.2); await shot(f"w_{st}"); await asyncio.sleep(3); await click("#ssPlay"); l = (PI / "sent.log").read_text("utf-8").splitlines()[a:]; ok(sum(" FY " in x for x in l) >= 3 and sum(" FZ " in x for x in l) >= 3, f"{st}: {sum(' FY ' in x for x in l)} cards and {sum(' FZ ' in x for x in l)} pieces of words go to the robot")
            await click("#ssLook .chip[data-k=video]"); ok(await until("!ssWords.hidden && ssWords.textContent.startsWith('\"Only the video')"), "only the video: says that the words are hidden"); await click("#ssLook .chip[data-k=all]"); await until("!ssMix.disabled && !ssTiming.hidden")
            await click("#ssTapGo"); await asyncio.sleep(1.5); await js("ssTapNow.dispatchEvent(new PointerEvent('pointerdown'))"); await asyncio.sleep(2); await js("ssTapNow.dispatchEvent(new PointerEvent('pointerdown'))"); await asyncio.sleep(1); await js("Music.seek(S_LEN-3)".replace("S_LEN", str(await js("Music.now().len")))); ok(await until("ssTap.hidden", 12), "the song ends while tapping: tapping is over"); await until("!ssMix.disabled"); await asyncio.sleep(.5)
            r = json.loads(await up(f"http://127.0.0.1:{port}/show/Party"))["show"]; t = [x["t"] for x in r["lines"]]; ok(r["timing"] == "tap" and .5 < t[0] < 2.5 and 1 < t[1] - t[0] < 4 and r["moved"] == 0 and r["after"] == 6, f"the two tapped lines are kept {t}"); print("     note:", await js("ssWords.textContent"))
            ok(await js("document.documentElement.scrollWidth<=innerWidth"), "nothing wider than the screen"); ok(not errs, "no errors in the console " + str(errs[:4]))
    finally: ch.kill(); srv.kill()
    print(name, "FAILS", fails)
asyncio.run(main())
