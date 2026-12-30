"""Touch screen and Pi program together, both as they are on the robot: the real server.py on a serial line to the real ui.cpp, comms.cpp, show.cpp, poses.cpp (bothbin, made by both.sh).
both.py <pi folder> <bothbin> <http port> <work folder> <sync|music|lose|film|shows|cal>. Needs aiohttp, numpy, cv2, pyserial, Pillow. Works on a copy of the pi folder."""
import asyncio, base64, io, json, os, pathlib, pty, shutil, struct, subprocess, sys, threading, time, tty, wave
import aiohttp, numpy as np
from PIL import Image
SRC, BIN, PORT, OUT = pathlib.Path(sys.argv[1]).resolve(), str(pathlib.Path(sys.argv[2]).resolve()), int(sys.argv[3]), pathlib.Path(sys.argv[4]).resolve(); here = pathlib.Path(__file__).resolve().parent
PART = sys.argv[5]; OUT = OUT / PART; OUT.mkdir(parents=True, exist_ok=True); PI = OUT / "pi"; shutil.rmtree(PI, ignore_errors=True); shutil.copytree(SRC, PI, ignore=shutil.ignore_patterns("logs", "music", "snapshots", "__pycache__")); (PI / "music").mkdir()
fails = 0
def ok(x, t):
    global fails; fails += not x; print("ok  " if x else "FAIL", t, flush=True); return x
R = 44100
def song(name, hz, sec=20):
    t = np.arange(sec * R) / R; b = (t * 2) % 1; x = .5 * np.sin(2 * np.pi * 55 * t) * np.exp(-b * 8) + .2 * np.sin(2 * np.pi * hz * t)
    with wave.open(str(PI / "music" / f"{name}.wav"), "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(R); w.writeframes((x * 20000).astype("<i2").tobytes())
for n, hz in (("Bella Ciao", 440), ("Phonk night drive with a really long name", 220), ("Ya Lili", 330), ("Industry Baby", 550)): song(n, hz)
if PART == "film": song("Win clip", 500, 5); song("Lose clip", 180, 5)
def video(sys_path):
    import cv2
    sys.path.insert(0, str(PI)); import shows
    n, g, j = 60, [], []
    for i in range(n):
        im = np.zeros((144, 192, 3), np.uint8); im[:] = (60, 20 + i, 90); cv2.circle(im, (30 + i * 2, 72), 26, (60, 200, 255), -1); cv2.putText(im, "TEST CLIP", (40, 130), 0, .6, (255, 255, 255), 2)
        g.append(cv2.resize(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), (shows.VW, shows.VH)).tobytes()); j.append(cv2.imencode(".jpg", im, [1, 60])[1].tobytes())
    return g, j
def show(vid):
    q = {"lines": [], "cards": [], "look": "all", "text": "", "video": None}; tail = b""
    if vid: g, j = video(0); q.update(look="video", style="sharp", video={"n": len(g), "shift": 0, "loop": True, "name": "test.mp4", "sharp": [len(x) for x in j]}); tail = b"".join(g) + b"".join(j)
    else: q["lines"] = [{"t": 1.0, "w": [[1.0, "la"], [1.5, "la"]]}]
    b = json.dumps(q).encode(); return struct.pack("<I", len(b)) + b + tail
c = json.loads((PI / "config.json").read_text())
for k, v in (("shoulder_carry", {"shoulder": 100}), ("shoulder_pick", {"shoulder": 160}), ("claw_open", {"claw_l": 170, "claw_r": 55}), ("claw_closed", {"claw_l": 88, "claw_r": 126})): c["poses"][k] = {"servos": v, "taught": True}
(PI / "config.json").write_text(json.dumps(c))
m, s = pty.openpty(); tty.setraw(m); tty.setraw(s); fr, fw = os.pipe(); er, ew = os.pipe()
def child(): os.dup2(fr, 3)
ui = subprocess.Popen([BIN], stdin=m, stdout=m, stderr=ew, pass_fds=(3,) if fr == 3 else (), preexec_fn=child, close_fds=False); err = os.fdopen(er)
srv = subprocess.Popen([sys.executable, str(here / "srv.py"), "--port", os.ttyname(s), "--fake-camera", "--http", str(PORT), "--config", str(PI / "config.json")], cwd=PI, stdout=open(OUT / "srv.log", "w"), stderr=subprocess.STDOUT)
def say(t): os.write(fw, (t + "\n").encode())
shots = []
async def shot(name, title):
    f = OUT / f"{name}.ppm"; f.unlink(missing_ok=True); say(f"shot {f}"); await asyncio.get_running_loop().run_in_executor(None, err.readline); Image.open(f).save(OUT / f"{name}.png"); f.unlink(); shots.append((name, title))
async def state():
    say("state"); return json.loads((await asyncio.get_running_loop().run_in_executor(None, err.readline))[6:])
async def tap(x, y, ms=80, wait=.35): say(f"tap {x} {y} {ms}"); await asyncio.sleep(ms / 1000 + wait)
async def rail(i): await tap(22, 49 + i * 34, wait=.6)
async def tab(i, n=4): await tap(44 + 276 // n * i + 138 // n, 46, wait=.5)
async def main():
    async with aiohttp.ClientSession() as H:
        for _ in range(100):
            try: ws = await H.ws_connect(f"http://127.0.0.1:{PORT}/ws"); break
            except aiohttp.ClientError: await asyncio.sleep(.2)
        S, wait, no = {"tel": {}, "cfg": {}, "log": []}, {}, 0
        async def read():
            async for q in ws:
                d = json.loads(q.data)
                if d["type"] == "tel": S["tel"] = d["data"]
                elif d["type"] == "vision": S["see"] = d["line"].get("see"); S["n"] = S.get("n", 0) + 1
                elif d["type"] in ("config", "hello"): S["cfg"] = d["config"]
                elif d["type"] == "log": S["log"].append(d["text"])
                elif d["type"] == "reply" or "id" in d: (wait.pop(d.get("id"), None) or asyncio.Future()).set_result(d)
        asyncio.ensure_future(read())
        async def op(name_, **k):
            nonlocal no; no += 1; f = wait[no] = asyncio.get_running_loop().create_future(); await ws.send_str(json.dumps({"id": no, "op": name_, **k})); return await asyncio.wait_for(f, 25)
        async def cmd(t):
            nonlocal no; no += 1; f = wait[no] = asyncio.get_running_loop().create_future(); await ws.send_str(json.dumps({"id": no, "cmd": t})); return await asyncio.wait_for(f, 10)
        async def until(fn, sec=8):
            t = time.time()
            while time.time() - t < sec:
                try:
                    if fn(): return True
                except (KeyError, TypeError, IndexError): pass
                await asyncio.sleep(.05)
            return False
        info = lambda: _info(); 
        async def _info(): return json.loads((await op("t_info"))["data"])
        await asyncio.sleep(6.5); PART != "shows" and say("noface")                # the start picture
        # ---- positions
        ok(await until(lambda: S["tel"]["scr"] >= 10 and S["tel"]["po"] != 1, 15), "the screen answers"); await asyncio.sleep(1.5); I = await info(); h = 7
        for x in I["poses"]: h = (h * 31 + x + 2) % 30000
        ok(S["tel"]["po"] == h + 1, f"positions of the page are on the STM32 by themselves: {I['poses']}")
        if PART == "sync": await sync(S, cmd, op, until, info)
        if PART == "music": await music(S, cmd, op, until, info)
        if PART == "lose": await lose(S, cmd, op, until, info)
        if PART == "film": await film(S, cmd, op, until, info, H)
        if PART == "shows": await shows_(S, cmd, op, until, info, H)
        if PART == "cal": await cal(S, cmd, op, until, info)
        I = await info(); print("      link", I["stats"], "err", S["tel"]["err"]); ok(I["stats"]["errors"] == 0 and S["tel"]["err"]["crc"] == 0, "no damaged lines")
async def sync(S, cmd, op, until, info):
        say("arm 1"); await rail(5); await tab(3); await tap(90, 189); await asyncio.sleep(.3); st = await state(); ok(st["sv"][1:3] == [170, 55], f"Claw open on the screen: {st['sv']}")
        await cmd("SERVO 7 150"); await cmd("SERVO 4 70"); await asyncio.sleep(.5); r = await op("pose_save", name="claw_open"); ok(r["ok"], "page: Claw open saved again: " + str(r.get("data"))); p0 = S["tel"]["po"]
        ok(await until(lambda: S["tel"]["po"] != p0, 4), "the STM32 has another number"); await tap(181, 189); a = (await state())["sv"]; await tap(90, 189); b = (await state())["sv"]
        ok(a[1:3] == [88, 126] and b[1:3] == [150, 70], f"screen: close {a}, open {b}"); await shot("arm", "Tools > Arm: positions as on the web page"); say("arm 0"); await asyncio.sleep(.3)
        n = len([x for x in S["log"] if "saved positions" in x]); await asyncio.sleep(3); ok(n == len([x for x in S["log"] if "saved positions" in x]) <= 2, "sent once, not again and again")
        # ---- slot machine
        await rail(4); await tab(2); r = await cmd("SLOT 40 3 70"); ok(r["ok"] and await until(lambda: S["tel"]["sk"] == [40, 3, 70], 3), "page: win chance 40, 3 x 360, 70 %"); await asyncio.sleep(.4); await shot("jack_tetris", "Arcade > Jackpot, values set on the web page")
        say("drag 230 75 300"); ok(await until(lambda: S["tel"]["sk"][0] > 60, 4), "slider on the screen: the page reads " + str(S["tel"]["sk"])); await asyncio.sleep(.8)
        r = await cmd("TOUCHMIN 450"); ok(r["ok"] and (await state())["touch"] == 450, "TOUCHMIN 450"); r = await cmd("TOUCHMIN 5000"); ok(not r["ok"], "TOUCHMIN 5000 refused"); r = await cmd("POSES 1 2 3"); ok(not r["ok"], "POSES with 3 numbers refused")
async def music(S, cmd, op, until, info):
        await rail(4); await tab(2)
        L = sorted(["Bella Ciao", "Phonk night drive with a really long name", "Ya Lili", "Industry Baby"], key=str.casefold); await tap(296, 157); await tap(296, 157); ok(await until(lambda: S["cfg"]["jackpot"]["song"] == L[1], 5), "arrow twice on the screen: the Pi has " + str(S["cfg"].get("jackpot"))); await asyncio.sleep(.6); await shot("jack_song", "Arcade > Jackpot, a song as win music")
        n0 = (await state())["notes"]; await cmd("JACKPOT 2 55"); await asyncio.sleep(1.5); I = await info(); st = await state(); ok(I["track"] == L[1], "jackpot: the speaker plays " + str(I["track"])); await asyncio.sleep(2.5); st = await state(); ok(st["notes"] == n0 and st["tune"] == "", f"the buzzer stays quiet {st}")
        await tab(0); await tap(274, 219); await asyncio.sleep(.8); I = await info(); ok(I["track"] is None and not (await state())["party"], "End party: light and song stop")
        r = await op("jackpot_song", song="Ya Lili"); ok(r["ok"], "page: Ya Lili"); await tab(2); await asyncio.sleep(1); await shot("jack_page", "Arcade > Jackpot, song chosen on the web page"); r = await op("jackpot_song", song="nope"); ok(not r["ok"], "a song that doesn't exist: " + str(r.get("error") or r.get("data")))
        await op("t_dead", on=1); await cmd("JACKPOT 0 55"); await asyncio.sleep(1); a = await state(); await asyncio.sleep(3); b = await state(); ok(a["tune"] == "" and b["tune"] == "Tetris", f"the song doesn't start: Tetris after 2.5 s ({b['tune']})"); await cmd("PARTY OFF"); await op("t_dead", on=0)
        await op("t_mute", on=1); await asyncio.sleep(1.5); await cmd("JACKPOT 0 55"); await asyncio.sleep(2.2); b = await state(); ok(b["tune"] in ("Charge", "Tetris"), "no speaker: at once " + b["tune"]); await cmd("PARTY OFF"); await op("t_mute", on=0)
        await op("audio_delete", name="Ya Lili"); await asyncio.sleep(4); I = await info(); ok(I["jack"] == "", "the song is deleted: Tetris"); await cmd("JACKPOT 0 55"); await asyncio.sleep(2.5); ok((await state())["tune"] == "Tetris", "and it plays"); await asyncio.sleep(14); st = await state(); print("     ", st); await cmd("PARTY OFF")
async def lose(S, cmd, op, until, info):
        L = sorted(["Bella Ciao", "Phonk night drive with a really long name", "Ya Lili", "Industry Baby"], key=str.casefold); await rail(4); await tab(2); await tap(296, 185); await tap(296, 185); await tap(296, 185)
        ok(await until(lambda: S["cfg"]["jackpot"]["lose"] == L[2], 5) and not S["cfg"]["jackpot"].get("song"), "arrow three times on the screen: lose song on the Pi " + str(S["cfg"].get("jackpot"))); await asyncio.sleep(.6); await shot("lose_song", "Arcade > Jackpot, a lose song")
        async def spin(x=130, y=219): await tap(x, y); await asyncio.sleep(.6)
        async def track(name, sec=6):
            t = time.time()
            while time.time() - t < sec:
                if (await info())["track"] == name: return True
                await asyncio.sleep(.1)
            return False
        await cmd("SLOT 0 1 55"); await tab(0); say("face"); n0 = (await state())["notes"]; await spin(); ok(await track(L[2]), "lost: the speaker plays " + L[2]); await asyncio.sleep(8.5); st = await state(); ok(not st["face"], "8 s later the lever is still there, the face doesn't cover it"); ok(st["notes"] == n0, "the buzzer stays quiet"); await shot("lost", "Arcade > Slot, the lose song plays"); say("noface")
        await spin(); ok(await track(None, 1), "pulled again: it stops"); ok(await track(L[2]), "lost again: it starts again"); await tap(274, 219); ok(await track(None, 2), "End party stops it")
        await op("audio_play", kind="file", key="Bella Ciao"); await asyncio.sleep(1.3); await spin(); await asyncio.sleep(3.5); I = await info(); st = await state(); ok(I["track"] == "Bella Ciao" and st["notes"] == n0, f"his own music goes on when he loses: {I['track']}"); await op("audio_stop"); await asyncio.sleep(1.3)
        await op("jackpot_song", song="Ya Lili"); await cmd("SLOT 100 0 55"); await asyncio.sleep(3.4); await spin(); ok(await track("Ya Lili"), "won: the win song"); await cmd("SLOT 0 0 55"); await asyncio.sleep(1.5); await spin(); ok(await track(L[2]), "lost while it plays: the lose song"); await tap(274, 219); await asyncio.sleep(1.5)
        await op("t_dead", on=1); n1 = (await state())["notes"]; await spin(); await asyncio.sleep(3); a = await state(); await asyncio.sleep(4.5); b = await state(); ok(a["tune"] == "" and b["tune"] == "Funeral" and b["notes"] > n1 + 2, f"the song doesn't start: funeral march after 2.5 s ({b['tune']}, {b['notes'] - n1} notes)"); await op("t_dead", on=0); await asyncio.sleep(5)
        r = await op("jackpot_song", which="lose", song=""); ok(r["ok"] and S["cfg"]["jackpot"]["song"] == "Ya Lili", f"page: funeral march again, the win song stays: {r.get('data')}"); await asyncio.sleep(3.4); await tab(2); await shot("lose_march", "Arcade > Jackpot, funeral march"); await tab(0); n1 = (await state())["notes"]; await spin(); await asyncio.sleep(3.2); b = await state(); ok(b["notes"] > n1 and (await info())["track"] is None, f"lost: the buzzer plays {b['tune']}")
async def film(S, cmd, op, until, info, H):      # a video for a win and for a loss
        for n in ("Win clip", "Lose clip", "Phonk night drive with a really long name"):
            async with H.post(f"http://127.0.0.1:{PORT}/show/{n}", data=show(1)) as q: ok(q.status == 200, f"video for {n}: {q.status} {(await q.text())[:80]}")
        r = await op("jackpot_song", song="Bella Ciao", video=True); ok(not r["ok"], "a song without a video is refused: " + str(r.get("data"))); await op("audio_set", params={"loop": True}); await asyncio.sleep(4)
        jk = lambda: S["cfg"].get("jackpot") or {}; await rail(4); await tab(2); say("noface")
        got = []
        for _ in range(4):                                                             # left from Tetris: the three videos, then the last song
            j0 = dict(jk()); await tap(68, 157); await until(lambda: jk() != j0, 5); got.append((jk().get("song"), jk().get("song_video"))); await asyncio.sleep(.4)
        ok({x for x, v in got[:3] if v} == {"Win clip", "Lose clip", "Phonk night drive with a really long name"} and got[3] == ("Ya Lili", False), f"arrow on the screen: first the videos, then the songs {got}")
        await tap(296, 157); ok(await until(lambda: (jk()["song"], jk()["song_video"]) == got[2], 5), "and back to a video"); r = await op("jackpot_song", song="Win clip", video=True); r = await op("jackpot_song", which="lose", song="Lose clip", video=True); ok(r["ok"], "page: win and lose video"); await asyncio.sleep(1); await shot("films", "Arcade > Jackpot: a video for win and one for lose"); await asyncio.sleep(9)
        async def seen(k, v, sec=8):
            t = time.time()
            while time.time() - t < sec:
                if bool((await state())[k]) == v: return round(time.time() - t, 1)
                await asyncio.sleep(.06)
            return 0
        both = lambda st: st["face"] and st["film"]
        say("arm 1"); await cmd("SLOT 100 1 55"); await tab(0); await tap(130, 219); await asyncio.sleep(3.3); await shot("film_reels", "Won: first the reels"); t = await seen("face", True); st = await state(); I = await info(); ok(t and both(st) and I["track"] == "Win clip", f"won: the video is on the screen {st} {I['track']}")
        await asyncio.sleep(.9); st = await state(); ok(both(st) and st["party"], "also while the robot dances"); await shot("film_win", "... then the win video"); t = await seen("face", False, 9); await asyncio.sleep(.3); st = await state(); I = await info(); ok(t and not st["film"] and I["track"] is None, f"the video is over (also with Loop on): the reels are back {st}"); await shot("film_after", "After the video: the lever"); say("arm 0")
        await op("audio_set", params={"loop": False}); await cmd("PARTY OFF"); await cmd("SLOT 0 1 55"); await asyncio.sleep(.4); n0 = (await state())["notes"]; await tap(130, 219); t = await seen("face", True, 9); st = await state(); I = await info(); ok(t and both(st) and I["track"] == "Lose clip", "lost: the lose video"); await asyncio.sleep(1); await shot("film_lose", "The lose video")
        await tap(160, 120, 60, .5); st = await state(); I = await info(); ok(not st["face"] and I["track"] is None, "one tap: video and sound stop, the lever is there"); await asyncio.sleep(1); st = await state(); ok(not st["face"] and st["notes"] == n0, f"and it stays there, the buzzer quiet {n0} {st}")
        await rail(5); r = await op("jackpot_lose"); ok(r["ok"] and await seen("face", True, 4), "lost on the page: the video comes"); ok(both(await state()), "it is the video"); ok(await seen("face", False, 9), "over: the page that was there")
        await op("audio_play", kind="file", key="Bella Ciao"); await asyncio.sleep(1); await op("jackpot_lose"); await asyncio.sleep(2); ok((await info())["track"] == "Bella Ciao" and not (await state())["face"], "his own music goes on, no video"); await op("audio_stop"); await asyncio.sleep(1)
        await op("jackpot_song", song="Win clip"); await asyncio.sleep(1); await rail(4); await tab(2); await shot("film_song", "Only the song of that video"); say("face"); await cmd("JACKPOT 0 55"); await asyncio.sleep(2.5); st = await state(); I = await info(); ok(I["track"] == "Win clip" and st["face"] and not st["film"], f"only the song: the face, not the video {st}"); await cmd("PARTY OFF"); await op("audio_stop"); say("noface"); [await tap(100, 100, 60, .12) for _ in range(3)]; await asyncio.sleep(1)
        await op("jackpot_song", song="Win clip", video=True); await asyncio.sleep(1); await op("t_dead", on=1); await cmd("JACKPOT 0 55"); await asyncio.sleep(4); st = await state(); ok(st["tune"] == "Tetris", f"the Pi doesn't start it: Tetris {st}"); await op("t_dead", on=0); await cmd("PARTY OFF"); await asyncio.sleep(.5)
        await op("t_slow", on=1); await tab(0); await cmd("SLOT 100 0 55"); await asyncio.sleep(.3); await tap(130, 219); ok(await seen("tune", True, 9), "the Pi is slow: Tetris begins"); t = await seen("film", True, 6); await asyncio.sleep(.5); st = await state(); ok(t and both(st) and st["tune"] == "", f"then the video comes after all and the buzzer stops {st}"); await shot("film_late", "The video came late"); await op("t_slow", on=0); await op("audio_stop"); await cmd("PARTY OFF"); await asyncio.sleep(1.5); [await tap(100, 100, 60, .12) for _ in range(3)]; await asyncio.sleep(.5)
        await H.post(f"http://127.0.0.1:{PORT}/show/Win clip/delete", data="{}"); await asyncio.sleep(4); await cmd("JACKPOT 0 55"); await asyncio.sleep(1.5); st = await state(); ok((await info())["track"] == "Win clip" and not st["film"], "the video is deleted: its song plays"); await cmd("PARTY OFF"); await op("audio_stop")
async def shows_(S, cmd, op, until, info, H):
        await rail(4); await tab(1); await asyncio.sleep(.5); await shot("party_none", "Arcade > Party, no show yet")
        for n, v in (("Industry Baby", 0), ("Bella Ciao", 1)):
            async with H.post(f"http://127.0.0.1:{PORT}/show/{n}", data=show(v)) as q: ok(q.status == 200, f"show for {n}: {q.status} {(await q.text())[:80]}")
        await asyncio.sleep(4); await shot("party", "Arcade > Party: the video shows"); await asyncio.sleep(12)
        await tap(120, 32 + 28 + 12); await asyncio.sleep(1); I = await info(); ok(I["track"] == "Bella Ciao", "tap on the first line (it has the video): " + str(I["track"])); await asyncio.sleep(4); st = await state(); ok(st["face"], "the show is on the whole screen"); await shot("show", "the video show on the screen")
        for _ in range(3): await tap(100, 100, 60, .12)
        await asyncio.sleep(.8); await shot("party_on", "Arcade > Party while a show plays"); await tap(120, 72); await asyncio.sleep(1); ok((await info())["track"] is None, "tapped again: stopped")
async def cal(S, cmd, op, until, info):
        await op("line_set", params={"pitch_deg": 55}); await cmd("SERVO 3 120"); await op("sim_reset", scenario="f_cross_R"); await op("t_pose", x=0, y=100); await rail(3); await asyncio.sleep(3); await shot("cal", "Calibrate: map")
        async def do(i, sec=14):
            y = 50 + 34 * i if i < 5 else 220; t0 = json.dumps(S["cfg"].get("calib")); await tap(200 if i < 5 else 224, y); await asyncio.sleep(.6); await tap(200 if i < 5 else 224, y); return await until(lambda: json.dumps(S["cfg"].get("calib")) != t0, sec)
        ok(S.get("see") and S["see"]["line"], "the Pi looks at the line: " + str(S.get("see"))); b0 = S["cfg"]["line"]["black_ratio"], S["cfg"]["line"]["black_max_v"]
        ok(await do(0), "Black: saved " + str((S["cfg"].get("calib") or {}).get("black"))); await asyncio.sleep(1.3); await shot("cal_black", "Calibrate: black measured")
        await tap(304, 50); await asyncio.sleep(1); ok((S["cfg"]["line"]["black_ratio"], S["cfg"]["line"]["black_max_v"]) == b0 and S["cfg"]["calib"]["black"].get("undone"), "Undo: old values"); await shot("cal_undo", "Calibrate: undone"); await tap(304, 50); await asyncio.sleep(1); ok(not S["cfg"]["calib"]["black"].get("undone"), "Redo")
        ok(await do(1), "Green: saved"); await asyncio.sleep(1); await shot("cal_green", "Calibrate: green"); ok(not await do(2, 5), "Red: not here"); await shot("cal_red", "Calibrate: no red strip here")
        await op("line_set", params={"black_max_v": 140}); await tap(268, 220); ok(await until(lambda: S["cfg"]["line"]["cal_straight"] is False, 4), "Refuse bent lines: off"); await asyncio.sleep(2.2); await shot("cal_hand", "Calibrate: black changed by hand on the page, bent lines allowed")
        await op("sim_reset", scenario="f_zigzag"); await op("t_pose", x=0, y=700); await asyncio.sleep(1); await do(4); await asyncio.sleep(1.5); await shot("cal_cam_warn", "Calibrate: camera on a bent line"); await tap(100, 100); await asyncio.sleep(1.5); await shot("cal_cam", "Calibrate: camera picture")
        ok(await do(5), "Only tilt and height: saved"); await asyncio.sleep(1); await shot("cal_tilt", "Calibrate: only tilt and height"); await rail(0); await asyncio.sleep(4)
        n = S["n"]; ok(S.get("see") is None, "page left: the Pi stops looking at the line")
try: asyncio.run(main())
finally:
    srv.terminate(); srv.wait(); ui.terminate()
t = (OUT / "srv.log").read_text(errors="replace"); ok("Traceback" not in t and "WARNING screen" not in t, "no errors in the server's log"); print("SOMETHING FAILED" if fails else "ALL OK")
json.dump(shots, open(OUT / "shots.json", "w"))
