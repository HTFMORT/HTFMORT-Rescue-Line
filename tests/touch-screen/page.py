"""The web page's part of it, in Chrome with the simulated robot: slot values and win song shared with the touch screen, a calibration made on the screen shows on the page.
page.py <pi folder> <port> <work folder> <phone|laptop> [folder with "you win.mp4", "short fail.mp4" (1.6 s), "silent.mp4"]. Needs playwright, aiohttp, cv2. Works on a copy of the pi folder."""
import asyncio, json, pathlib, shutil, subprocess, sys, time, urllib.request, wave
import numpy as np
from playwright.async_api import async_playwright
SRC, port, out, name = pathlib.Path(sys.argv[1]).resolve(), int(sys.argv[2]), pathlib.Path(sys.argv[3]).resolve(), sys.argv[4]; W, H = {"phone": (390, 844), "laptop": (1366, 768)}[name]; fails = 0
out.mkdir(parents=True, exist_ok=True); PI = out / ("pi_" + name); shutil.rmtree(PI, ignore_errors=True); shutil.copytree(SRC, PI, ignore=shutil.ignore_patterns("logs", "music", "snapshots", "__pycache__")); (PI / "music").mkdir()
for n, hz in (("Bella Ciao", 440), ("Ya Lili", 330)):
    with wave.open(str(PI / "music" / f"{n}.wav"), "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100); w.writeframes((np.sin(np.arange(44100 * 20) / 44100 * hz * 6.283) * 8000).astype("<i2").tobytes())
def ok(x, t):
    global fails; fails += not x; print("ok  " if x else "FAIL", name, t, flush=True)
async def main():
    errs = []; srv = subprocess.Popen([sys.executable, "server.py", "--sim", "--http", str(port)], cwd=PI, stdout=open(out / f"srv_{name}.log", "w"), stderr=subprocess.STDOUT)
    try:
        for _ in range(100):
            try: urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1); break
            except OSError: await asyncio.sleep(.2)
        async with async_playwright() as pw:
            exe = next((x for x in ("/usr/bin/google-chrome", "/opt/pw-browsers/chromium") if pathlib.Path(x).exists()), None)
            b = await pw.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"], executable_path=exe)
            p = await b.new_page(viewport={"width": W, "height": H}, device_scale_factor=1.5, is_mobile=name == "phone", has_touch=name == "phone")
            p.on("pageerror", lambda e: errs.append("page: " + str(e))); p.on("console", lambda m: m.type == "error" and errs.append(m.text)); js = p.evaluate
            async def until(e, sec=6):
                t = time.time()
                while time.time() - t < sec:
                    if await js(e): return True
                    await asyncio.sleep(.1)
                return False
            async def shot(k): await js("document.querySelector('#toasts').innerHTML='';1"); await asyncio.sleep(.5); await p.screenshot(path=str(out / f"{name}_{k}.png"), full_page=True)
            await p.goto(f"http://127.0.0.1:{port}/#arcade"); ok(await until("tel&&cfg&&cfg.line&&lastVision&&robotAudio", 15), "page is alive"); await js("bootEnd(0)")
            ok(await until("slot.win===100&&document.querySelector('#slWin').value==='100'"), "sliders show the robot's values, not the page's old ones: " + str(await js("JSON.stringify([slot.win,slot.spins,slot.pow])")))
            await js("(()=>{const e=document.querySelector('#slWin');e.value=35;e.dispatchEvent(new Event('input'));e.dispatchEvent(new Event('change'))})()"); ok(await until("tel.sk[0]===35", 3), "slider here: the robot has it"); await asyncio.sleep(1.8)
            await js("send('SLOT 70 4 80')"); ok(await until("document.querySelector('#slSpins').value==='4'&&document.querySelector('#slWinTxt').textContent==='70%'", 4), "changed on the touch screen: the page follows"); await shot("arcade")
            ok(await js("[...document.querySelector('#slSong').options].map(o=>o.textContent).join()") == "Tetris,Bella Ciao,Ya Lili", "win song: Tetris and his own songs, no other melodies"); ok(await js("document.querySelector('#slSong').value") == "", "Tetris is chosen")
            ok(await js("[...document.querySelector('#slLose').options].map(o=>o.textContent).join()") == "Funeral march,Bella Ciao,Ya Lili", "lose song: funeral march and his own songs"); ok(await js("(()=>{const a=document.querySelector('.slotcard').getBoundingClientRect(),b=document.querySelector('#slSong').closest('.plate').getBoundingClientRect();return Math.abs(a.left-b.left)<2&&b.top>=a.bottom&&b.top-a.bottom<30})()"), "the plate is right under the slot machine"); ok(await js("!document.querySelector('#s-music #slSong')&&document.querySelectorAll('#slSound').length===1"), "and no longer in Music"); ok(await js("!!document.querySelector('#slWin').closest('.plate').querySelector('.slstake')"), "Play for chips is still in Jackpot settings")
            await js("(()=>{const e=document.querySelector('#slSong');e.value='Ya Lili';e.dispatchEvent(new Event('change'))})()"); ok(await until("cfg.jackpot&&cfg.jackpot.song==='Ya Lili'"), "Ya Lili saved on the Pi"); await js("(()=>{const e=document.querySelector('#slLose');e.value='Bella Ciao';e.dispatchEvent(new Event('change'))})()"); ok(await until("cfg.jackpot.lose==='Bella Ciao'&&cfg.jackpot.song==='Ya Lili'"), "lose song Bella Ciao saved on the Pi"); await asyncio.sleep(.5); await js("document.querySelector('#slSong').scrollIntoView({block:'center'})"); await shot("songs")
            await js("send('SLOT 0 2 55')"); await until("slot.win===0"); await asyncio.sleep(.3); await js("document.querySelector('#spinBtn').click()"); ok(await until("robotAudio.now&&robotAudio.now.id==='Bella Ciao'", 8), "lost: the robot plays Bella Ciao"); await until("!slot.busy"); ok(await js("songOsc.length") == 0, "the page itself stays quiet"); await shot("lost")
            await js("document.querySelector('#spinBtn').click()"); ok(await until("!robotAudio.now", 1.5), "pulled again: it stops"); ok(await until("robotAudio.now&&robotAudio.now.id==='Bella Ciao'", 8), "lost again: it plays again"); await until("!slot.busy"); await js("document.querySelector('#partyStop').click()"); ok(await until("!robotAudio.now", 4), "Stop: quiet")
            await js("op('audio_play',{kind:'file',key:'Ya Lili'},true)"); await until("robotAudio.now"); await js("op('jackpot_song',{song:''},true)"); await asyncio.sleep(.4); await js("document.querySelector('#spinBtn').click()"); await asyncio.sleep(.5); await until("!slot.busy"); await asyncio.sleep(.6); ok(await js("robotAudio.now&&robotAudio.now.id") == "Ya Lili", "his own music goes on when he loses"); await js("op('audio_stop',{},true)"); await js("op('jackpot_song',{song:'Ya Lili'},true)")
            await js("op('jackpot_song',{which:'lose',song:''},true)"); await until("cfg.jackpot.lose===''"); await js("document.querySelector('#spinBtn').click()"); ok(await until("songOsc.length>3", 8), "funeral march: the page plays it"); await until("!slot.busy")
            ok(await js("document.documentElement.scrollWidth<=innerWidth"), "fits the width"); await js("send('SLOT 100 2 55')"); await until("slot.win===100"); await asyncio.sleep(.3); await js("document.querySelector('#spinBtn').click()"); ok(await until("robotAudio.now&&robotAudio.now.id==='Ya Lili'", 8), "jackpot: the robot plays Ya Lili"); ok(await js("songOsc.length") == 0, "the page itself stays quiet"); await shot("jackpot")
            await js("document.querySelector('#partyStop').click()"); ok(await until("!robotAudio.now", 4), "Stop: the song stops too")
            s = await js("(async()=>JSON.stringify(await op('audio_delete',{name:'Ya Lili'})))()"); ok(await until("document.querySelector('#slSong').value===''&&document.querySelector('#slSong').options.length===2", 4), "song deleted: Tetris " + s[:60])
            await js("send('SLOT 100 2 55')"); await asyncio.sleep(1); await js("document.querySelector('#spinBtn').click()"); ok(await until("songOsc.length>10", 8), "Tetris: the page plays it too"); await js("document.querySelector('#partyStop').click()")
            # a video for a win and for a loss, added right there
            if len(sys.argv) > 5:
                VID = pathlib.Path(sys.argv[5]); opts = lambda k: js(f"[...document.querySelector('#{k}').options].map(o=>o.textContent).join()"); txt = lambda k: js(f"document.querySelector('#{k}Txt').textContent"); await js("document.querySelector('#slSong').scrollIntoView({block:'center'})")
                async def add(k, f):
                    async with p.expect_file_chooser() as c: await p.click(f"#{k}Add")
                    await (await c.value).set_files(str(VID / f))
                await add("slSong", "you win.mp4"); ok(await until("/Reading the video|Looking|Taking/.test(document.querySelector('#slSongTxt').textContent)&&document.querySelector('#slLoseAdd').disabled", 6), "a video is on its way: " + await txt("slSong")); await until("/Reading the video/.test(document.querySelector('#slSongTxt').textContent)", 15); await shot("video_way")
                ok(await until("cfg.jackpot.song_video&&document.querySelector('#slSong').value==='video/you win'", 60), "added and chosen: " + await txt("slSong")); ok((await opts("slSong")).endswith("you win,you win (video)"), "in both menus: " + await opts("slLose"))
                await add("slLose", "silent.mp4"); ok(await until("/no sound/.test(document.querySelector('#slLoseTxt').textContent)", 30), "a silent video: " + await txt("slLose")); await shot("video_silent")
                await add("slLose", "short fail.mp4"); ok(await until("cfg.jackpot.lose_video&&document.querySelector('#slLose').value==='video/short fail'", 60), "a 1.6 s video for losing: " + await txt("slLose")); await js("document.querySelector('#partyStop').click()"); await asyncio.sleep(5); await js("document.querySelector('#slSong').scrollIntoView({block:'center'})"); await shot("video")
                n = await js("robotAudio.files.length"); await add("slLose", "you win.mp4"); ok(await until("document.querySelector('#slLose').value==='video/you win'", 60) and await js("robotAudio.files.length") == n, "the same video again: it isn't there twice"); await js("(()=>{const e=document.querySelector('#slLose');e.value='video/short fail';e.dispatchEvent(new Event('change'))})()"); await until("cfg.jackpot.lose==='short fail'")
                ok(await js("cfg.jackpot.lose_video&&document.documentElement.scrollWidth<=innerWidth"), "fits the width"); await js("send('SLOT 0 2 55')"); await until("slot.win===0"); await asyncio.sleep(.3); await js("document.querySelector('#spinBtn').click()"); ok(await until("robotAudio.now&&robotAudio.now.id==='short fail'", 8), "lost: its sound on the robot"); ok(await until("!robotAudio.now", 4), "over after 1.6 s"); await until("!slot.busy")
                await js("send('SLOT 100 2 55')"); await until("slot.win===100"); await asyncio.sleep(.3); await js("document.querySelector('#spinBtn').click()"); ok(await until("robotAudio.now&&robotAudio.now.id==='you win'", 8), "won: the win video"); await until("!slot.busy"); await js("document.querySelector('#spinBtn').click()"); ok(await until("!robotAudio.now", 1.5), "pulled again: the video stops"); await until("!slot.busy"); await js("document.querySelector('#partyStop').click()")
                await js("(()=>{const e=document.querySelector('#slSong');e.value='you win';e.dispatchEvent(new Event('change'))})()"); ok(await until("cfg.jackpot.song==='you win'&&!cfg.jackpot.song_video", 4), "only its song: " + await txt("slSong")); await js("openTab('music')"); await asyncio.sleep(.8); ok("you win" in await js("document.querySelector('#ssList').textContent"), "Music > Song show has them too"); await shot("video_music"); await js("openTab('arcade')")
            # calibrated on the touch screen
            await js("openTab('cal')"); await js("send('SERVO 3 120')"); await js("op('line_set',{params:{pitch_deg:55}},true)"); await js("op('sim_reset',{scenario:'f_cross_R'},true)"); await js("send('SIMPOSE 0 100 0')"); await asyncio.sleep(1)
            await js("""send('SIMEVT {"ui":"cal","do":"black"}')"""); ok(await until("cfg.calib&&cfg.calib.black", 10), "black measured from the touch screen"); await asyncio.sleep(.6); ok("not calibrated" not in await js("document.querySelector('[data-cal=black] small').textContent"), "the page shows when: " + await js("document.querySelector('[data-cal=black] small').textContent"))
            await js("""send('SIMEVT {"ui":"cal","bent":0}')"""); ok(await until("!document.querySelector('#calStraight').classList.contains('on')", 3), "Refuse bent lines follows"); await js("openTab('shop')"); await asyncio.sleep(.7)
            await js("send('SERVO 7 150')"); await js("send('SERVO 4 70')"); await asyncio.sleep(.6); p0 = await js("tel.po"); r = await js("(async()=>JSON.stringify(await op('pose_save',{name:'claw_open'})))()"); ok(await until(f"tel.po!=={p0}", 4), "position saved here: on the robot's screen a moment later " + r[:80])
            ok(not errs, f"no errors in the console {errs[:4]}"); await b.close()
    finally: srv.terminate()
    ok("Traceback" not in (out / f"srv_{name}.log").read_text(errors="replace"), "no errors in the server log"); print("SOMETHING FAILED" if fails else "ALL OK")
asyncio.run(main())
