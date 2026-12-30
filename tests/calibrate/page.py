"""Calibrate page in a browser with the simulated robot.  page.py <pi folder> <port> <work folder> <phone|laptop|tablet>
Needs playwright, aiohttp, cv2. Works on a copy of the pi folder, nothing on the robot is touched."""
import asyncio, json, pathlib, shutil, subprocess, sys, time, urllib.request
from playwright.async_api import async_playwright
SRC, port, out, name = pathlib.Path(sys.argv[1]).resolve(), int(sys.argv[2]), pathlib.Path(sys.argv[3]).resolve(), sys.argv[4]
W, H = {"phone": (390, 844), "laptop": (1366, 768), "tablet": (1024, 768)}[name]; fails = 0
out.mkdir(parents=True, exist_ok=True); PI = out / ("pi_" + name); shutil.rmtree(PI, ignore_errors=True)
shutil.copytree(SRC, PI, ignore=shutil.ignore_patterns("logs", "music", "snapshots", "__pycache__"))
def ok(x, t):
    global fails; fails += not x; print("ok  " if x else "FAIL", name, t, flush=True)
async def main():
    errs = []; srv = subprocess.Popen([sys.executable, "server.py", "--sim", "--http", str(port)], cwd=PI, stdout=open(out / f"srv_{name}.log", "w"), stderr=subprocess.STDOUT)
    try:
        for _ in range(100):
            try: urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1); break
            except OSError: await asyncio.sleep(.2)
        async with async_playwright() as pw:
            b = await pw.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"], executable_path="/opt/pw-browsers/chromium" if pathlib.Path("/opt/pw-browsers/chromium").exists() else None)
            p = await b.new_page(viewport={"width": W, "height": H}, device_scale_factor=1.5, is_mobile=name == "phone", has_touch=name == "phone")
            p.on("pageerror", lambda e: errs.append("page: " + str(e))); p.on("console", lambda m: m.type == "error" and errs.append(m.text))
            js = p.evaluate; txt = lambda q: js("q=>document.querySelector(q).textContent", q)
            async def until(e, sec=8):
                t = time.time()
                while time.time() - t < sec:
                    if await js(e): return True
                    await asyncio.sleep(.15)
                return False
            async def shot(k, full=False):
                await js("document.querySelector('#toasts').innerHTML='';1"); await asyncio.sleep(.5); await p.screenshot(path=str(out / f"{name}_{k}.png"), full_page=full)
            async def place(field, x=0, y=0, yaw=0):              # the simulated robot somewhere on a field (mm, degrees)
                await js("f=>op('sim_reset',{scenario:f},true)", field); await js("a=>send('SIMPOSE '+a.join(' '))", [x, y, yaw]); await asyncio.sleep(.8)
            async def do(w, sec=14):
                card = "camera" if w == "tilt" else w; await js("w=>document.querySelector(`[data-do=${w}]`).click()", w); await asyncio.sleep(.2)
                await until(f"!document.querySelector('[data-do={w}]').disabled", sec); await asyncio.sleep(.4); return await txt(f"[data-out={card}]")
            L = lambda *k: js("k=>k.map(q=>JSON.stringify(cfg.line[q])).join(' ')", list(k)); fits = lambda: js("document.documentElement.scrollWidth<=innerWidth")
            await p.goto(f"http://127.0.0.1:{port}/#cal"); ok(await until("tel&&cfg&&cfg.line&&lastVision", 15), "page is alive"); await js("bootEnd(0)")
            ok(await js("tab") == "cal" and await js("!!document.querySelector('#s-cal #slotLine')"), "opens on Calibrate, the stage is there"); ok(await fits(), "fits the width")
            before = await js("JSON.stringify(cfg.line)"); ok(await txt("[data-cal=black] small") == "not calibrated here yet", "nothing calibrated yet")
            await js("send('SERVO 3 120')"); await js("op('line_set',{params:{pitch_deg:55}},true)"); await place("f_cross_R", 0, 100)
            await js("document.querySelector('#calPrev').click()"); ok(await until("lnPreview&&document.querySelector('#calSee .line')"), "Preview: black line seen"); ok(await until("document.querySelector('#calSee .green')"), "green seen: " + await txt("#calSee")); await asyncio.sleep(1); await shot("1_top")
            for v in ("map", "cam", "top", "side", "3d"):
                await js("v=>document.querySelector(`#lineViews [data-v=\"${v}\"]`).click()", v); await asyncio.sleep(1.2)
                ok(await js({"map": "!document.querySelector('#flatMap').hidden&&mapCv.width>50", "cam": "!!document.querySelector('#camPanel').closest('#s-cal')&&document.querySelector('#camImg').naturalWidth>50"}.get(v, "!!document.querySelector('#s-cal .r3c')||!!Robot3D.failed")), "view " + v); v in ("map", "cam") and await shot("2_" + v)
            r = await do("black"); ok("Saved" in r, "black: " + r); print("     ", await L("black_ratio", "black_max_v")); ok("not calibrated" not in await txt("[data-cal=black] small"), "stamp: " + await txt("[data-cal=black] small"))
            v1 = await L("black_ratio", "black_max_v"); await js("document.querySelector('[data-undo=black]').click()"); await asyncio.sleep(.6); v0 = await L("black_ratio", "black_max_v"); b0 = json.loads(before)
            ok(v0 == f"{b0['black_ratio']:g} {b0['black_max_v']}" and v0 != v1, f"Undo: {v1} back to {v0}"); ok(await txt("[data-undo=black]") == "Redo", "then Redo"); await js("document.querySelector('[data-undo=black]').click()"); await asyncio.sleep(.6); ok(await L("black_ratio", "black_max_v") == v1, "Redo")
            r = await do("green"); ok("Saved" in r, "green: " + r); r = await do("red"); ok(r.startswith("Not calibrated"), "no red here: " + r); r = await do("silver"); ok(r.startswith("Not calibrated"), "no silver here: " + r)
            await js("document.querySelector('#calBlack input').closest('details').open=true"); await js("(()=>{const e=document.querySelector('#calBlack input');e.value=.7;e.dispatchEvent(new Event('input'))})()"); await asyncio.sleep(.8); ok((await L("black_ratio")) == "0.7" and "by hand" in await txt("[data-cal=black] small"), "slider: " + await txt("[data-cal=black] small"))
            await place("f_X_red", 0, 420); r = await do("red"); ok("Saved" in r, "red: " + r); ok(await until("document.querySelector('#calSee .red')"), "red seen: " + await txt("#calSee")); await js("document.querySelector('[data-cal=red]').scrollIntoView({block:'center'})"); await shot("2_red")
            await place("f_silver", 0, 520); await do("black"); r = await do("silver"); ok("Saved" in r, "silver: " + r); ok(await until("document.querySelector('#calSee .silver')"), "silver seen: " + await txt("#calSee"))
            await place("f_curves"); cam = await L("yaw_deg", "cam_x_mm"); r = await do("camera"); print("      curve start:", r)
            await place("f_zigzag", 0, 700); cam = await L("pitch_deg", "yaw_deg", "cam_x_mm", "cam_h_mm"); r = await do("camera"); ok(r.startswith("Not calibrated") and await L("pitch_deg", "yaw_deg", "cam_x_mm", "cam_h_mm") == cam, "zigzag refused, nothing changed: " + r); await js("document.querySelector('[data-cal=camera]').scrollIntoView({block:'center'})"); await shot("3_refused")
            await js("document.querySelector('#calStraight').click()"); await asyncio.sleep(.6); ok(await L("cal_straight") == "false", "Refuse bent lines off"); r = await do("camera"); ok("⚠" in r or "Not" in r, "zigzag anyway: " + r); await js("document.querySelector('#calStraight').click()"); await asyncio.sleep(.6)
            r = await do("tilt"); ok("Saved" in r, "tilt only: " + r)
            await place("f_cross_R", 0, -100); r = await do("camera"); ok("Saved" in r, "straight line: " + r)
            await js("ENC.left.c=-11641;ENC.left.n=-11641;1"); r = await do("way"); ok("0.0859" in r, "1 m: " + r); await js("document.querySelector('#calMm').value=100"); r = await do("way"); ok(r.startswith("Not"), "100 mm: " + r); await js("document.querySelector('#calZero').click()"); await js("document.querySelector('#calMm').value=1000"); ok((await txt("#calCnt")).startswith("0 counts") or "no counts" in await txt("#calCnt"), "Start here: " + await txt("#calCnt")); r = await do("way"); ok(r.startswith("Not"), "no counts: " + r)
            await js("document.querySelector('#calBlack').closest('details').open=false"); await js("scrollTo(0,0)"); ok(await fits(), "fits the width"); await shot("4_all", True)
            for t in ("line", "drive", "line", "cal", "robot", "shop", "rescue", "arcade", "music", "war", "cal"): await js("t=>openTab(t)", t); await asyncio.sleep(.5); await js("document.documentElement.scrollWidth<=innerWidth+8") or ok(False, "width of " + t)      # 8: the cards still fly in, clipped
            await js("openTab('line')"); await js("document.querySelector('#lnPrev').classList.contains('on')||document.querySelector('#lnPrev').click()"); ok(await until("!!document.querySelector('#s-line #slotLine')&&mapCv.width>50"), "the stage goes back to Line"); await js("document.querySelector('.subs[data-group=line] [data-sub=seeing]').click()"); await asyncio.sleep(.6); await shot("5_line_seeing", True)
            await js("document.querySelector('.subs[data-group=line] [data-sub=campos]').click()"); await asyncio.sleep(.4); await shot("6_line_campos", True); await js("document.querySelector('[data-pane=\"line:campos\"] [data-go=cal]').click()"); ok(await js("tab") == "cal", "the button on Line opens Calibrate")
            await p.keyboard.press("5"); ok(await js("tab") == "shop", "key 5 is still Workshop"); await p.keyboard.press("9"); ok(await js("tab") == "cal", "key 9 = Calibrate")
            ok(not errs, f"no errors in the console {errs[:4]}"); await b.close()
        c = json.loads((PI / "config.json").read_text()); ok(set(c["calib"]) >= {"black", "green", "camera", "way"}, "saved in config.json")
    finally: srv.terminate()
    ok("Traceback" not in (out / f"srv_{name}.log").read_text(errors="replace"), "no errors in the server log"); print("SOMETHING FAILED" if fails else "ALL OK")
asyncio.run(main())
