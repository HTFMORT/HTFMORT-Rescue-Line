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
            C = "!ssView.hidden && !ssMake.disabled && ssSay.textContent.startsWith('Done')"
            await js("""window.busy=async(type,sec,name)=>{const ac=new AudioContext(),b=await ac.decodeAudioData(await(await fetch('/game/mat.wav')).arrayBuffer()),s=ac.createBufferSource(),d=ac.createMediaStreamDestination(),c=document.createElement('canvas');c.width=640;c.height=360;const g=c.getContext('2d'),t=setInterval(()=>{const x=ac.currentTime,q=g.createLinearGradient(0,0,640,360);q.addColorStop(0,`hsl(${x*40},80%,55%)`);q.addColorStop(1,`hsl(${x*40+120},80%,20%)`);g.fillStyle=q;g.fillRect(0,0,640,360);for(let i=0;i<60;i++){g.fillStyle=`hsl(${i*31+x*50},90%,${30+i%5*12}%)`;g.beginPath();g.arc(320+280*Math.sin(i*2.4+x*(1+i%3)),180+160*Math.cos(i*1.7+x),6+i%7*4,0,7);g.fill()}g.fillStyle='#fff';g.font='bold 60px sans-serif';g.fillText('HTFMORT '+x.toFixed(1),120,200)},40);s.buffer=b;s.connect(d);const m=new MediaRecorder(new MediaStream([...c.captureStream(25).getTracks(),...d.stream.getTracks()]),{mimeType:type,videoBitsPerSecond:6e6}),P=[];m.ondataavailable=e=>P.push(e.data);const o=new Promise(r=>m.onstop=r);m.start();s.start(0,8);await new Promise(r=>setTimeout(r,sec*1000));m.stop();await o;clearInterval(t);return new File([new Blob(P)],name,{type:type.split(';')[0]})}""")
            await js("busy('video/webm;codecs=vp8,opus',16,'Party.webm').then(give)"); ok(await until(C + " && ssSong.value==='Party'", 90), "made: " + await js("ssSay.textContent"))
            f = json.loads((PI / "music/shows/Party.json").read_text("utf-8")); z = f["video"].get("sharp"); ok(bool(z) and len(z["sizes"]) == f["video"]["n"], "every picture is there sharp too"); 
            if z: print(f"     {len(z['sizes'])} JPEGs, average {sum(z['sizes'])/len(z['sizes']):.0f} bytes, biggest {max(z['sizes'])}, gains {min(z['gain'])}..{max(z['gain'])} %"); B = (PI / "music/shows" / f["bin"]).read_bytes(); q = z["at"]; (S / "shots/sample.jpg").write_bytes(B[q + sum(z["sizes"][:60]):q + sum(z["sizes"][:61])])
            ok(await js("document.querySelector('#ssStyle .sel').dataset.k") == "dots", "dots at first"); await click("#ssLook .chip[data-k=video]"); await until("!ssMix.disabled"); await click("#ssPlay"); await asyncio.sleep(4); await shot("s1_dots")
            await click("#ssStyle .chip[data-k=sharp]"); ok(await until("document.querySelector('#ssStyle .sel').dataset.k==='sharp' && !ssMix.disabled"), "sharp chosen"); await asyncio.sleep(3); await shot("s2_sharp"); ok(await js("Music.now().pos>1"), "it plays on")
            L = (PI / "sent.log").read_text("utf-8").splitlines(); ok(sum(" FJ " in l for l in L) > 20 , f"the server sends {sum(' FJ ' in l for l in L)} sharp lines"); await click("#ssSave"); ok(await until("ssState.textContent==='saved on the robot'"), "saved with the style"); f = json.loads((PI / "music/shows/Party.json").read_text("utf-8")); ok(f["style"] == "sharp" and f["saved"]["style"] == "sharp", "in the file")
            await click("#ssLook .chip[data-k=all]"); ok(await until("!ssMix.disabled && !ssStyleRow.hidden"), "everything together, sharp"); await click("#ssLook .chip[data-k=face]"); ok(await until("ssStyleRow.hidden"), "only the face: no choice of video")
            ok(await js("document.documentElement.scrollWidth<=innerWidth"), "nothing wider than the screen"); ok(not errs, "no errors in the console " + str(errs[:4]))
    finally: ch.kill(); srv.kill()
    print(name, "FAILS", fails)
asyncio.run(main())
