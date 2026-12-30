# Workshop in Chrome: servos, motors, lights, face, console. Then every button that was there before must send the same as in the old page.
# page.py <pi folder> <port> <empty work folder> <phone|laptop> [buttons]   (without: look at the new page; "buttons": press them all and write buttons.json, to compare with an old version)
import asyncio, base64, json, pathlib, shutil, subprocess, sys, tempfile, aiohttp
SRC, port, out, name = pathlib.Path(sys.argv[1]).resolve(), int(sys.argv[2]), pathlib.Path(sys.argv[3]).resolve(), sys.argv[4]; only = len(sys.argv) > 5
W, H, mob = (390, 844, True) if name == "phone" else (1366, 900, False); dbg = port + 1000; fails = 0; out.mkdir(parents=True, exist_ok=True)
PI = out / "pi"; shutil.copytree(SRC, PI, ignore=shutil.ignore_patterns("logs", "music", "snapshots", "__pycache__"), dirs_exist_ok=True)
C = json.loads((PI / "config.json").read_text(encoding="utf-8")); T = lambda **s: {"servos": s, "taught": True}; C["poses"].update(shoulder_pick=T(shoulder=150), shoulder_carry=T(shoulder=90), claw_open=T(claw_l=174, claw_r=60)); (PI / "config.json").write_text(json.dumps(C))
def ok(x, t):
    global fails; fails += not x; print("ok  " if x else "FAIL", name, t, flush=True)
BTN = """(async()=>{const R={},w=ms=>new Promise(r=>setTimeout(r,ms)),fire=(e,v,...ev)=>{e.value=v;for(const x of ev)e.dispatchEvent(new Event(x,{bubbles:true}))};
const run=async(k,f)=>{const e=[];window.__sent=e;try{await f()}catch(x){e.push('ERROR '+x)}await w(260);window.__sent=null;R[k]=e.filter(x=>!/"op":"(cam|ping|line_stream|vis)/.test(x)).map(x=>{const o=JSON.parse(x);delete o.id;return JSON.stringify(o)}).filter((x,i,a)=>a.indexOf(x)===i)};
const C=s=>document.querySelector(s),click=s=>()=>{const e=C(s);if(!e)throw 'missing '+s;e.click()};
await send('ARM 1');await w(500);
const S=[...document.querySelectorAll('#servoRows .sv')];for(let i=0;i<S.length;i++){const e=S[i].querySelector('input');await run('slider'+i,()=>fire(e,100+i,'input','change'));await run('home'+i,()=>S[i].querySelector('[data-a=home]').click());await w(200)}
for(let i=0;i<document.querySelectorAll('#poses .pose').length;i++){await run('poseSave'+i,()=>document.querySelectorAll('#poses [data-a=save]')[i].click());await run('poseGo'+i,()=>document.querySelectorAll('#poses [data-a=go]')[i].click())}
for(let i=0;i<S.length;i++)await run('relax'+i,()=>document.querySelectorAll('#servoRows [data-a=relax]')[i].click());
await run('any',()=>{fire(C('#xCh'),9,'change');fire(C('#xVal'),70,'input')});
for(const b of ['#relaxAll','#gdZero','#gdReset','#lnTiltSave','#lnArmSave','#teachPick','#clearPick','#seqSave','#colSave','#ledNSet','#bzBtn','#scanBtn','#infoBtn','#modes .chip:nth-child(3)','#swatches button:nth-child(2)','#fcMoods .chip','#fcActs .chip','#snapBtn'])await run(b,click(b));
await run('gdLim',()=>fire(C('#gdLim'),1.9,'input','change'));await run('ledBri',()=>fire(C('#ledBri'),50,'input','change'));
for(let i=1;i<=4;i++)await run('raw'+i,()=>fire(C('#rawIn'+i),30,'input','change'));
await run('sled',()=>C('#sleds').querySelector('button,[onclick],div,span').click());await run('console',()=>{C('#cmdIn').value='BEEP 900 50';C('#cmdSend').click()});
await send('ARM 0');await w(400);await run('channels',()=>{fire(C('#chRows select'),5,'change');C('#chSave').click()});await run('stop',click('#estop'));return JSON.stringify(R)})()"""
async def main():
    errs, wait, n = [], {}, 0; srv = subprocess.Popen([sys.executable, "server.py", "--sim", "--http", str(port)], cwd=PI, stdout=open(out / "srv.log", "w"), stderr=subprocess.STDOUT)
    ch = subprocess.Popen(["C:/Program Files/Google/Chrome/Application/chrome.exe", "--headless=new", f"--remote-debugging-port={dbg}", f"--user-data-dir={tempfile.mkdtemp()}", "--no-first-run", "--mute-audio", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        async with aiohttp.ClientSession() as s:
            for u in (f"http://127.0.0.1:{port}/", f"http://127.0.0.1:{dbg}/json"):
                for _ in range(120):
                    try:
                        async with s.get(u) as r: X = await r.text(); break
                    except aiohttp.ClientError: await asyncio.sleep(.25)
            ws = await s.ws_connect(next(t for t in json.loads(X) if t["type"] == "page")["webSocketDebuggerUrl"], max_msg_size=0)
            async def rd():
                async for m in ws:
                    d = json.loads(m.data)
                    if "id" in d: wait.pop(d["id"]).set_result(d)
                    elif d["method"] == "Runtime.exceptionThrown" or d["method"] == "Log.entryAdded" and d["params"]["entry"]["level"] == "error": errs.append(json.dumps(d["params"])[:500])
            t = asyncio.ensure_future(rd())
            async def c(m, **p):
                nonlocal n; n += 1; wait[n] = f = asyncio.get_running_loop().create_future(); await ws.send_str(json.dumps({"id": n, "method": m, "params": p})); return (await asyncio.wait_for(f, 60)).get("result", {})
            async def js(e):
                r = await c("Runtime.evaluate", expression=e, returnByValue=True, awaitPromise=True)
                if "exceptionDetails" in r: errs.append("js: " + json.dumps(r["exceptionDetails"])[:400])
                return r.get("result", {}).get("value")
            async def shot(k, full=False):
                await js("document.querySelector('#toasts').innerHTML=''"); await asyncio.sleep(.5); p = {}
                if full: h = await js("Math.ceil(document.documentElement.scrollHeight)"); p = {"captureBeyondViewport": True, "clip": {"x": 0, "y": 0, "width": W, "height": h, "scale": 1}}
                (out / f"{name}_{k}.png").write_bytes(base64.b64decode((await c("Page.captureScreenshot", format="png", **p))["data"]))
            async def go(h=""): await c("Page.navigate", url="about:blank"); await c("Page.navigate", url=f"http://127.0.0.1:{port}/{h}"); await asyncio.sleep(5)
            async def until(e, sec=6):
                for _ in range(int(sec / .2)):
                    if await js(e): return True
                    await asyncio.sleep(.2)
                return False
            sub = lambda s: js(f"document.querySelector('.subs[data-group=shop] [data-sub={s}]').click()"); txt = lambda q: js(f"document.querySelector('{q}').textContent"); fits = lambda: js("document.documentElement.scrollWidth <= innerWidth")
            for d in ("Page", "Runtime", "Log"): await c(d + ".enable")
            await c("Page.addScriptToEvaluateOnNewDocument", source="const S0=WebSocket.prototype.send;WebSocket.prototype.send=function(x){window.__sent&&typeof x==='string'&&window.__sent.push(x);return S0.call(this,x)}")
            await c("Emulation.setDeviceMetricsOverride", width=W, height=H, deviceScaleFactor=2, mobile=mob); await go("#shop")
            if not only:
                ok(await txt("#s-shop .subs .sel") == "Workshop" and await js("['#fcCv','#modes','#sleds','#rawRows','#gmLim','#scanBtn','#log'].every(q=>document.querySelector(q).offsetParent)"), "Workshop opens with everything on one page"); await js("scrollTo(0,0)"); await shot("0_workshop", True); ok(await fits(), "fits the width"); ok(await js("(()=>{const a=document.querySelector('#rail button.sel').getBoundingClientRect(),b=document.querySelector('#railSel').getBoundingClientRect();return Math.abs(a.top-b.top)<2&&Math.abs(a.left-b.left)<2&&Math.abs(a.height-b.height)<2})()"), "the red marker is on Workshop after loading"); await sub("servos"); ok(await js("!!document.querySelector('#servoPanel').closest('.servoslot[data-servo=shop]')"), "the sliders are there")
                await js("send('ARM 1')"); ok(await until("tel.rl[1]"), "ARM"); await js("Promise.all(['SERVO 1 120','SERVO 7 100','SERVO 4 90','SERVO 3 35'].map(x=>send(x)))"); await until("tel.sv[3]==35"); await asyncio.sleep(.5)
                row = lambda i: f"#slRows [data-id={i}]"; num = lambda i, k, v: js(f"(()=>{{const e=document.querySelector('{row(i)} [data-k=\"{k}\"]');e.value={v};e.dispatchEvent(new Event('change'))}})()"); lim = lambda i: js(f"tel.sl[{i}].join()")
                await js(f"document.querySelector('{row('shoulder')} [data-n=\"1\"]').click()"); ok(await until("tel.sl[0][1]==120"), "Now under Max: shoulder 120"); await num("shoulder", 0, 40); ok(await until("tel.sl[0].join()=='40,120,1'"), "typed: shoulder min 40")
                await num("claw_l", 0, 80); await until("tel.sl[1][0]==80"); await num("claw_l", 1, 170); ok(await until("tel.sl[1].join()=='80,170,1'"), "claw left 80 to 170"); ok(await lim(3) == "0,180,0" and await lim(2) == "0,180,0", "the others stay open")
                await asyncio.sleep(.5); r = await js("[...document.querySelectorAll('#servoRows input')].map(e=>e.min+'-'+e.max).join(' ')"); ok(r.startswith("40-120 80-170"), f"the sliders end there: {r}")
                r = await txt("#shWarn"); ok("Shoulder down (pick)" in r and "150" in r and "Claw open" in r, f"warning: {r}")
                await num("claw_l", 1, 82); await asyncio.sleep(.8); ok(await lim(1) == "80,170,1", "min and max closer than 5 degrees: refused"); await js("document.activeElement.blur()")
                r = await txt("#slState"); ok(r == "2 of 4 set", r); r = await js("[...document.querySelectorAll('#poses .pn')].length"); ok(r == 7, f"{r} positions"); ok(await fits(), "fits the width"); await js("scrollTo(0,0)"); await shot("1_servos"); await shot("1_servos_all", True)
                await js(f"document.querySelector('{row('claw_l')} [data-a=clear]').click()"); ok(await until("tel.sl[1].join()=='0,180,0'"), "Clear opens it again")
                await sub("all"); see = lambda: js("document.querySelector('#gmState').scrollIntoView({block:'start'}); scrollBy(0,-180)"); await see(); r = await txt("#gmState"); ok(r == "off", f"motor limit at the start: {r}"); setm = lambda v: js(f"(()=>{{const e=document.querySelector('#gmLim');e.value={v};e.dispatchEvent(new Event('input'));e.dispatchEvent(new Event('change'))}})()")
                await setm(.5); ok(await until("tel.mg.lim==1000"), "0.5 becomes 1 A"); await setm(6); ok(await until("tel.mg.lim==6000"), "limit 6 A"); await js("send('SIMMOT 4400')"); await asyncio.sleep(2); ok(await until("tel.mg.top>4000") and not await js("tel.mg.st"), "4.4 A: goes on"); await shot("2_motors"); ok(await fits(), "fits the width")
                await js("document.querySelector('#gmZero').click()"); await js("send('SIMMOT 7300')"); ok(await until("tel.mg.st==1"), "7.3 A: off"); await asyncio.sleep(.6); await shot("3_motors_off"); r = await txt("#alerts"); ok("Motors off: 7.30 A" in r, r); r = await js("tel.rl.join()+' '+tel.sv[1]+' '+document.querySelector('#armBtn').textContent"); ok(r == "0,1 120 PART ARMED", f"servos still hold: {r}"); r = await txt("#gmWhy"); ok("6.00 A" in r, r)
                await js("send('SIMMOT -1')"); await js("document.querySelector('#armBtn').click()"); ok(await until("tel.rl.join()=='1,1' && !tel.mg.st"), "ARM: on again"); await setm(0); ok(await until("tel.mg.lim==0"), "all the way left: off")
                await js("send('SIMAMPS 3400')"); ok(await until("tel.sg.st==1"), "servo limit still works"); await js("send('SIMAMPS -1')"); await sub("servos"); await asyncio.sleep(6); await js("document.querySelector('#gdTrip').scrollIntoView({block:'center'})"); await shot("4_servos_relaxed"); await js("document.querySelector('#gdReset').click()"); ok(await until("tel.sg.st==0"), "Servos may move again")
                await go(); ok(await js("document.querySelector('.subs[data-group=shop] .sel').textContent") == "Servos", "the page remembers the last one")
                for i, (tab, s) in enumerate((("rescue", "arm"), ("line", "campos"), ("drive", ""))):
                    await js(f"openTab('{tab}')"); s and await js(f"document.querySelector('#s-{tab} [data-sub={s}]').click()"); await asyncio.sleep(1); ok(await js("!!document.querySelector('#servoPanel').closest('.screen:not([hidden])')") and await fits(), f"{tab}: sliders there, fits the width"); await shot(f"{8 + i}_{tab}", True)
                await js("document.querySelector('#servoPanel [data-go]').click()"); ok(await js("tab") == "shop" and await txt("#s-shop .subs .sel") == "Servos", "Servo settings opens Workshop, Servos")
                r = await js("(()=>{const o=structuredClone(tel);delete o.sl;delete o.mg;try{renderGuard(o);alerts()}catch(e){return 'ERROR '+e}return document.querySelector('#gmState').textContent})()"); ok(r == "needs the new firmware", f"old firmware: {r}")
                await js("Promise.all(['ARM 0','SVLIM 0 CLEAR'].map(x=>send(x)))"); await asyncio.sleep(.5)
            r = json.loads(await js(BTN) or "{}") if only else {}; only and (out / "buttons.json").write_text(json.dumps(r, indent=1)); only and ok(len(r) > 40 and not any("ERROR" in str(v) for v in r.values()), f"{len(r)} buttons pressed {[k for k, v in r.items() if 'ERROR' in str(v) or not v]}")
            ok(not errs, f"no errors in the console {errs}"); t.cancel()
    finally: ch.terminate(); srv.terminate()
    ok("Traceback" not in (out / "srv.log").read_text(errors="replace"), "no errors in the server log"); print("SOMETHING FAILED" if fails else "ALL OK")
asyncio.run(main())
