#!/usr/bin/env python3
"""
HTFMORT hardware test panel - runs on the Raspberry Pi 5.

It talks to the STM32 over the UART (shield J8 <-> Pi pins 8/10) and serves a
web page you open from your phone or laptop on the same Wi-Fi:

    ~/htf-venv/bin/python server.py           # real robot + OAK-D Lite
    ~/htf-venv/bin/python server.py --sim     # no robot: fake STM32 + simulated camera world
    python3 server.py --no-camera             # old way, without the camera
    then open  http://<pi-ip>:8080

Install once on the Pi:  bash install_camera.sh   (see README)
"""
import argparse
import asyncio
import base64
import collections
import copy
import json
import logging
import math
import os
import pathlib
import shutil
import queue
import random
import re
import threading
import time
import unicodedata
import zlib

from aiohttp import WSMsgType, web

import audio
import collect
import dance
import line
import record

HERE = pathlib.Path(__file__).resolve().parent
log = logging.getLogger("panel")

# Commands that take longer on the STM32 than a normal one
SLOW = {"SCAN": 3.0, "IMUZERO": 3.0, "HELP": 1.0}


def _wrap(a):
    return (a + 180.0) % 360.0 - 180.0


def checksum(text: str) -> str:
    x = 0
    for b in text.encode():
        x ^= b
    return f"{x:02X}"


# --------------------------------------------------------------------------
#  Real STM32 over the serial port
# --------------------------------------------------------------------------

async def _cmd(*args, timeout=3.0):
    """Output of a command, or "" if it is missing / fails."""
    if not shutil.which(args[0]):
        return ""
    try:
        p = await asyncio.create_subprocess_exec(*args, stdout=asyncio.subprocess.PIPE,
                                                 stderr=asyncio.subprocess.DEVNULL)
        out, _ = await asyncio.wait_for(p.communicate(), timeout)
        return out.decode(errors="replace")
    except Exception:
        try:
            p.kill()
        except Exception:
            pass
        return ""


async def net_addresses():
    """[(kind, ip, name)]: kind wifi (joined a WiFi) / ap (the robot's own WiFi HTFMORT) / eth (cable);
    name = the WiFi's name (spaces -> _) or -. The robot's own WiFi first, then WiFi, then cable."""
    found = []
    for ln in (await _cmd("ip", "-4", "-o", "addr", "show")).splitlines():
        f = ln.split()
        if len(f) < 4 or f[2] != "inet":
            continue
        dev, ip = f[1], f[3].split("/")[0]
        if dev == "lo" or ip.startswith("127.") or dev.startswith(("docker", "veth", "br-", "virbr")):
            continue
        found.append((dev, ip))
    conns = {}
    for ln in (await _cmd("nmcli", "-t", "-f", "DEVICE,CONNECTION", "device")).splitlines():
        dev, _, con = ln.partition(":")
        if dev and con and con != "--":
            conns[dev] = con.replace("\\:", ":")
    out = []
    for dev, ip in found:
        if dev.startswith(("wlan", "wl")):
            con = conns.get(dev, "")
            ssid = ""
            if con:
                ssid = (await _cmd("nmcli", "-t", "-g", "802-11-wireless.ssid", "connection", "show", con)).strip()
                mode = (await _cmd("nmcli", "-t", "-g", "802-11-wireless.mode", "connection", "show", con)).strip()
            else:
                mode = ""
            kind = "ap" if mode == "ap" or con == "htfmort-ap" else "wifi"
            name = ssid or con or "-"
        else:
            kind, name = "eth", "-"
        name = "".join(ch if 33 <= ord(ch) < 127 else "_" for ch in name)[:32] or "-"
        out.append((kind, ip, name))
    order = {"ap": 0, "wifi": 1, "eth": 2}
    out.sort(key=lambda a: order.get(a[0], 3))
    return out


def _read(path):
    try:
        return pathlib.Path(path).read_text().strip()
    except OSError:
        return ""


class PiStats:
    """The Raspberry Pi's own numbers, read from the system files (no extra packages)."""

    def __init__(self):
        self.prev = {}
        self.fan = next(iter(pathlib.Path("/sys/class/hwmon").glob("hwmon*/fan1_input")), None)

    def _cpu(self):
        """% busy since the last call: total and per core."""
        out = {}
        for ln in _read("/proc/stat").splitlines():
            f = ln.split()
            if not f or not f[0].startswith("cpu"):
                break
            v = [int(x) for x in f[1:9]]
            idle, tot = v[3] + v[4], sum(v)
            i0, t0 = self.prev.get(f[0], (idle, tot))
            self.prev[f[0]] = (idle, tot)
            out[f[0]] = round(100 * (1 - (idle - i0) / (tot - t0))) if tot > t0 else 0
        return out.pop("cpu", None), [out[k] for k in sorted(out, key=lambda k: int(k[3:]))]

    def read(self):
        cpu, cores = self._cpu()
        mem = {}
        for ln in _read("/proc/meminfo").splitlines()[:5]:
            k, _, v = ln.partition(":")
            mem[k] = int(v.split()[0]) // 1024
        t = _read("/sys/class/thermal/thermal_zone0/temp")
        f = _read("/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq")
        up = _read("/proc/uptime").split()
        fan = _read(self.fan) if self.fan else ""
        du = shutil.disk_usage(HERE)
        return {"cpu": cpu, "cores": cores, "temp": round(int(t) / 1000, 1) if t.lstrip("-").isdigit() else None,
                "mhz": int(f) // 1000 if f.isdigit() else None, "fan": int(fan) if fan.isdigit() else None,
                "mem": mem.get("MemTotal", 0) - mem.get("MemAvailable", 0), "mem_tot": mem.get("MemTotal", 0),
                "disk_free": round(du.free / 1e9, 1), "disk_tot": round(du.total / 1e9, 1),
                "up": int(float(up[0])) if up else None}


def _jsonable(o):
    """json.dumps default: numpy numbers/arrays and anything else as plain values."""
    if hasattr(o, "tolist"):
        return o.tolist()
    if hasattr(o, "item"):
        return o.item()
    return str(o)

NO_CACHE = {"Cache-Control": "no-cache, must-revalidate"}   # pages: always ask the Pi for the current one

class SerialLink:
    def __init__(self, port, baud, on_push):
        import serial  # python3-serial

        self.ser = serial.Serial(port, baud, timeout=0.05)
        self.on_push = on_push
        self.loop = asyncio.get_running_loop()
        self.pending = {}
        self.seq = 0
        self.lock = asyncio.Lock()
        self.stats = {"tx": 0, "rx": 0, "timeouts": 0, "errors": 0}
        # one thread writes everything, so a long camera-preview line never mixes with a command.
        # Commands go first; preview parts (small, ~1.2 kB) fill the gaps.
        self.wq = queue.Queue()
        self.parts = collections.deque()
        self.fired = collections.deque()
        self.frame_id = 0
        threading.Thread(target=self._reader, daemon=True).start()
        threading.Thread(target=self._writer, daemon=True).start()

    def _writer(self):
        while True:
            try:
                data = self.wq.get(timeout=0.003 if self.parts else 0.2)
            except queue.Empty:
                try:
                    if self.parts and self.ser.out_waiting > 400:
                        continue                  # the port still has something: a command must never wait behind pictures
                except Exception:
                    pass
                try:
                    data = self.parts.popleft()
                except IndexError:
                    continue
            try:
                self.ser.write(data)
            except Exception as e:
                log.error("serial write failed: %s", e)
                time.sleep(0.5)

    def send_line(self, text):
        """A line with no reply expected (VIS ...)."""
        self.wq.put((text + "\n").encode())

    def send_later(self, text):
        """A line that can wait: pictures of the song show. Commands go first; video that is too old is dropped."""
        kind = text[:3].encode()
        old = [p for p in list(self.parts) if p.startswith(kind)] if kind in (b"FI ", b"FJ ") else []
        if len(old) > (6 if kind == b"FI " else 12):
            no = old[0].split(b" ", 2)[1]
            for p in old:                         # the oldest picture, all of it
                try:
                    if p.split(b" ", 2)[1] == no:
                        self.parts.remove(p)
                except ValueError:                # just sent
                    pass
        self.parts.append((text + "\n").encode())

    def drop_later(self):
        """A run starts: nothing of the show may still go out."""
        self.parts.clear()

    def send_preview(self, jpg, chunk=900):
        """Camera preview for the robot's screen, in parts: IMG <frame> <part> <parts> <bytes> <base64>."""
        self.frame_id = (self.frame_id + 1) % 1000
        pieces = [jpg[i:i + chunk] for i in range(0, len(jpg), chunk)]
        lines = [f"IMG {self.frame_id} {i} {len(pieces)} {len(jpg)} {base64.b64encode(p).decode()}\n".encode()
                 for i, p in enumerate(pieces)]
        self.parts.clear()                        # an older frame still waiting is dropped
        self.parts.extend(lines)

    def _reader(self):
        buf = b""
        while True:
            try:
                data = self.ser.read(512)
            except Exception as e:  # unplugged, etc.
                log.error("serial read failed: %s", e)
                time.sleep(1)
                continue
            if not data:
                continue
            buf += data
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                text = line.decode(errors="replace").strip()
                if text:
                    self.loop.call_soon_threadsafe(self._handle, text)
            if len(buf) > 4096:
                buf = b""

    def _handle(self, text):
        self.stats["rx"] += 1
        if text.startswith("OK") or text.startswith("ERR"):
            parts = text.split(" ", 2)
            ok = parts[0] == "OK"
            if len(parts) > 1 and parts[1].startswith("@"):
                fut = self.pending.pop(parts[1][1:], None)
                if fut and not fut.done():
                    fut.set_result((ok, parts[2] if len(parts) > 2 else ""))
                return
            if not ok:
                self.stats["errors"] += 1
            self.on_push({"type": "log", "text": text})
        elif text.startswith("TEL "):
            try:
                self.on_push({"type": "tel", "data": json.loads(text[4:])})
            except ValueError:
                self.stats["errors"] += 1
        elif text.startswith("EVT "):
            try:
                self.on_push({"type": "evt", "data": json.loads(text[4:])})
            except ValueError:
                pass
        else:
            self.on_push({"type": "log", "text": text})

    def _write(self, cmd):
        self.seq = (self.seq + 1) % 100000
        seq = str(self.seq)
        body = f"@{seq} {cmd}"
        fut = self.loop.create_future()
        self.pending[seq] = fut
        self.wq.put(f"{body}*{checksum(body)}\n".encode())
        self.stats["tx"] += 1
        return seq, fut

    def fire(self, cmd):
        """A command nobody waits for: the dance sends the next one a moment later anyway."""
        self.fired.append(self._write(cmd)[0])
        while len(self.fired) > 40:
            self.pending.pop(self.fired.popleft(), None)

    async def request(self, cmd, retries=2):
        timeout = SLOW.get(cmd.split(" ")[0].upper(), 0.2)
        async with self.lock:
            for _ in range(retries + 1):
                seq, fut = self._write(cmd)
                try:
                    return await asyncio.wait_for(fut, timeout)
                except asyncio.TimeoutError:
                    self.pending.pop(seq, None)
                    self.stats["timeouts"] += 1
            return None, "TIMEOUT"

    async def estop(self, seconds=3.0):
        """STOP: at once, past the queue of commands, and again every 50 ms until the STM32 says OK.
        (Sent only once it can get lost: that happened while the LED strip moved, see notes/hwtest-firmware.md.)"""
        t0, sent = time.monotonic(), {}
        try:
            while time.monotonic() - t0 < seconds:
                seq, fut = self._write("ESTOP")
                sent[seq] = fut
                done, _ = await asyncio.wait(sent.values(), timeout=0.05, return_when=asyncio.FIRST_COMPLETED)
                if any(f.result()[0] for f in done):
                    return True, ""
                for s in [s for s, f in sent.items() if f in done]:      # an answer, but not OK
                    del sent[s]
                if done:
                    await asyncio.sleep(0.02)
            log.error("STOP: the STM32 did not answer for %.0f s", seconds)
            return False, "NO_ANSWER"
        finally:
            for s in sent:
                self.pending.pop(s, None)


# --------------------------------------------------------------------------
#  Fake STM32, so the page can be tried without the robot (--sim)
# --------------------------------------------------------------------------
def screen_text(s, n):
    """Letters the robot's screen has (its fonts know ASCII only): "Café" -> "Cafe"."""
    s = str(s).replace("\u00b0", " deg").replace("\u00d7", "x")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return " ".join("".join(c if c.isprintable() else " " for c in s).split())[:n].strip()


# positions the touch screen, the party and the face need, in the order of poses.h
SCREEN_POSES = (("shoulder_carry", "shoulder"), ("shoulder_pick", "shoulder"), ("claw_open", "claw_l"), ("claw_closed", "claw_l"),
                ("claw_open", "claw_r"), ("claw_closed", "claw_r"), ("cam_line", "cam_tilt"))
SCREEN_CAL = ("black", "green", "red", "silver", "camera", "tilt")      # in the order of the Calibrate page in ui.cpp
CAL_WORD = {"black_ratio": "below x floor", "black_max_v": "max", "green_h": "hue", "green_s": "saturation", "green_v": "brightness",
            "red_h": "hue", "red_s": "saturation", "red_v": "brightness", "silver_s": "saturation", "silver_hi": "below x floor",
            "pitch_deg": "tilt", "roll_deg": "roll", "yaw_deg": "turn", "cam_x_mm": "side", "cam_h_mm": "height"}


def poses_hash(v):
    """The same number as Poses::hash() in the firmware."""
    h = 7
    for x in v:
        h = (h * 31 + x + 2) % 30000
    return h + 1


def cal_text(what, d):
    """What a calibration found, in the words of the page's Calibrate tab (app.js, CAL_TEXT) but shorter, and the values used now."""
    say = {"black": lambda: f"{d['found_pct']} % of the line counts as black, {d['floor_pct']} % of the floor.",
           "green": lambda: f"{d['squares']} square{'s' if d['squares'] > 1 else ''}, {d['found_pct']} % of the green passes, {d['false']} false spot{'' if d['false'] == 1 else 's'}.",
           "red": lambda: f"Strip {d['strip'][0]} x {d['strip'][1]} mm, {d['found_pct']} % of it passes.",
           "silver": lambda: f"Strip {d['deep_mm']} mm deep" + (", it shines." if d.get("shines") else "."),
           "camera": lambda: f"The line measures {d['line_w_mm']} mm (tape: 20 to 24).",
           "tilt": lambda: "Measured from the floor."}
    warn = " ".join(w[:1].upper() + w[1:] + ("" if w.endswith("?") else ".") for w in d.get("warn") or [])
    now = cal_values(d)
    text = " ".join(x for x in (warn, say[what](), now) if x)
    return text if len(text) <= 225 else warn or text


def cal_values(d):
    v = [f"{n} {' to '.join(map(str, d[k])) if isinstance(d[k], list) else d[k]}" for k, n in CAL_WORD.items() if k in d]
    return "Now: " + ", ".join(v) + "." if v else ""


class SimLink:
    def __init__(self, on_push):
        self.on_push = on_push
        self.stats = {"tx": 0, "rx": 0, "timeouts": 0, "errors": 0}
        self.relays = [0, 0]
        self.out = [0.0] * 4
        self.tgt = [0.0] * 4
        self.last_cmd = [0.0] * 4
        self.enc = [0.0] * 4
        self.sv = [-1] * 16
        self.ch = [1, 7, 4, 3, 1]      # like servomap.cpp: channels of SERVO_IDS, 1 = start values, 2 = saved
        self.led = {"m": "off", "n": 60, "b": 80, "c": "ff5000"}
        self.sled_manual = {}
        self.yaw = 0.0
        self.tel_ms = 0
        self.t0 = time.time()
        self.dip = [0, 1, 0, 0]
        self.amps = None               # SIMAMPS: servo current in mA, None = the usual few
        self.g = {"st": 0, "lim": 2500, "sh": [0, 180, 0], "top": 0, "pk": 0, "tr": None, "ts": []}     # like guard.cpp
        self.g_all, self.g_new, self.g_t = collections.deque(maxlen=20), [], 0.0
        self.sl = [[0, 180, 0] for _ in range(4)]      # min, max, set of SERVO_IDS; the shoulder's is also g["sh"]
        self.m = {"st": 0, "lim": 0, "top": 0, "pk": 0, "tr": None}      # current limit of the motors, 0 = off
        self.m_all, self.m_amps, self.m_t = collections.deque(maxlen=20), None, 0.0     # SIMMOT: motor current in mA, None = the usual
        self.world = None              # camera.SimWorld, when the simulated camera runs: real heading
        self.sent = collections.deque(maxlen=400)      # lines without a reply (VIS, FC, FX ...), for tests
        self.fx = (0.0, 0, "35e0d0")   # until when, look, colour of the face
        self.gaze = (0.0, 0.0)
        self.song = {}                 # FM FK FV lines: the song the face dances to
        self.songs = ({}, -1)          # MU E lines: number of the list -> titles
        self.po = [-1] * len(SCREEN_POSES)      # like poses.cpp: positions of the page, -1 = start value
        self.sk = [100, 2, 55]         # slot machine: win chance, 360s, spin power
        self.touch = 300               # lowest pressure of a touch
        self.win_song = False          # MU J line: a song of the Pi is the music of the jackpot
        self.act = (0.0, [], [])       # "FA bench": start, [ms, fc, gy] and [ms, event], recorded with the firmware's own face (SIM_ACTS = a json file)
        self.acts = json.loads(pathlib.Path(os.environ["SIM_ACTS"]).read_text()) if os.environ.get("SIM_ACTS") else {}
        self.turn = None
        asyncio.get_running_loop().create_task(self._run())

    def imu_yaw(self):
        if self.world is not None:
            return _wrap(-math.degrees(self.world.yaw))     # + = turned right, like the robot's IMU
        return self.yaw

    def _turn_step(self, now, dt):
        """Same idea as the firmware's TURN (turn.cpp), simplified."""
        tr = self.turn
        y = self.imu_yaw()
        d = _wrap(y - tr["last"])
        tr["last"] = y
        tr["got"] += d
        if dt > 0:
            tr["rate"] = 0.6 * tr["rate"] + 0.4 * d * tr["dir"] / dt
        rem = (tr["want"] - tr["got"]) * tr["dir"]
        if now - tr["t0"] > 1.5 + abs(tr["want"]) * 0.03:
            self._turn_end("timeout")
            return
        if tr["phase"] == "run":
            if rem <= max(0.5, tr["rate"] * 0.1):
                tr["phase"], tr["t"] = "settle", now
                self.tgt[0] = self.tgt[1] = 0
                return
            p = tr["min"] + (tr["max"] - tr["min"]) * min(1.0, rem / 45)
            self.tgt[0], self.tgt[1] = tr["dir"] * p, -tr["dir"] * p
            self.last_cmd[0] = self.last_cmd[1] = now
            return
        self.tgt[0] = self.tgt[1] = 0
        if now - tr["t"] < 0.3:
            return
        err = tr["want"] - tr["got"]
        if abs(err) > 4 and tr["fixes"] < 3:
            tr["fixes"] += 1
            tr["dir"] = 1 if err > 0 else -1
            tr["max"] = max(tr["min"], tr["max"] / 2)
            tr["phase"], tr["rate"] = "run", 0.0
            return
        self._turn_end("done")

    def _turn_end(self, how):
        tr = self.turn
        self.turn = None
        self.tgt[0] = self.tgt[1] = 0
        self.on_push({"type": "evt", "data": {"turn": how, "want": round(tr["want"]), "got": round(tr["got"]),
                                              "ys": 1, "ms": int((time.time() - tr["t0"]) * 1000)}})

    async def _run(self):
        last = time.time()
        last_tel = 0.0
        while True:
            await asyncio.sleep(0.02)
            now = time.time()
            dt = now - last
            last = now
            armed = self.relays[0]
            if self.turn:
                if armed:
                    self._turn_step(now, dt)
                else:
                    self._turn_end("fail")
            for i in range(4):
                if now - self.last_cmd[i] > 0.4:
                    self.tgt[i] = 0
                t = self.tgt[i] if armed else 0
                step = 400 * dt
                d = t - self.out[i]
                self.out[i] = t if abs(d) <= step else self.out[i] + math.copysign(step, d)
                self.enc[i] += self.out[i] * dt * 30
            self._guard(now)
            self.yaw += (self.out[0] - self.out[1]) * dt * 0.9
            self.yaw = (self.yaw + 180) % 360 - 180
            if self.tel_ms and (now - last_tel) * 1000 >= self.tel_ms:
                last_tel = now
                self.on_push({"type": "tel", "data": self._tel()})

    def _srv_ma(self):
        return 0 if not self.relays[1] else self.amps if self.amps is not None else 40 + 90 * sum(1 for s in self.sv if s >= 0)

    def _mot_ma(self):
        return 0 if not self.relays[0] else self.m_amps if self.m_amps is not None else int(sum(abs(x) for x in self.out) * 12 + random.randint(0, 25))

    def _mguard(self, ma):
        """Current limit of the motors, the same rule: only the motor relay goes off, ARM switches it on again."""
        m = self.m
        if not self.relays[0]:
            self.m_all.clear()
            return
        if m["st"]:
            m["st"] = 0
        self.m_all.append(ma)
        held = sorted(self.m_all)[2] if len(self.m_all) == 20 else 0
        m["top"], m["pk"] = max(m["top"], held), max(m["pk"], ma)
        if m["lim"] and held > m["lim"]:
            m["st"], m["tr"], self.relays[0], self.tgt, self.turn = 1, (held, m["lim"], time.time()), 0, [0.0] * 4, None
            self.on_push({"type": "evt", "data": {"err": f"motor power cut: {held / 1000:.2f} A for 1 s, limit {m['lim'] / 1000:.2f} A", "mguard": 1}})

    def _mguard_tel(self):
        m = self.m
        d = {"st": m["st"], "bl": 0, "lim": m["lim"], "held": sorted(self.m_all)[2] if len(self.m_all) == 20 else 0, "top": m["top"], "pk": m["pk"]}
        return {**d, "tr": [*m["tr"][:2], int(time.time() - m["tr"][2])]} if m["st"] else d

    def _guard(self, now):
        """Servo protection, the same rule as guard.cpp: 18 of the 20 readings of the last second above the limit."""
        g = self.g
        if now - self.m_t >= .05:
            self.m_t = now
            self._mguard(self._mot_ma())
        if not self.relays[1]:
            self.g_all.clear()
            g["was"] = 0
            return
        if not g.get("was"):
            g["was"], g["st"] = 1, 0
        if now - self.g_t < .05:
            return
        self.g_t, ma = now, self._srv_ma()
        self.g_all.append(ma)
        self.g_new.append(ma)
        held = sorted(self.g_all)[2] if len(self.g_all) == 20 else 0
        if g["st"]:
            if g["st"] == 1 and held > 500:
                g["st"], g["tr"], self.relays[1] = 2, (held, 500, now), 0
                self._guard_say("servo power cut, relaxing did not help")
            return
        g["top"], g["pk"] = max(g["top"], held), max(g["pk"], ma)
        if held > g["lim"]:
            g["st"], g["tr"], g["ts"] = 1, (held, g["lim"], now), [[i, a] for i, a in enumerate(self.sv) if a >= 0]
            self.sv = [-1] * 16
            self.g_all.clear()
            self._guard_say("servos relaxed")

    def _guard_say(self, what):
        a, b, _ = self.g["tr"]
        self.on_push({"type": "evt", "data": {"err": f"{what}: {a / 1000:.2f} A for 1 s, limit {b / 1000:.2f} A", "guard": self.g["st"]}})

    def _guard_tel(self):
        g, new = self.g, self.g_new[-8:]
        self.g_new = []
        d = {"st": g["st"], "bl": 0, "lim": g["lim"], "held": sorted(self.g_all)[2] if len(self.g_all) == 20 else 0, "top": g["top"], "pk": g["pk"], "sh": g["sh"], "mem": 1, "ma": new}
        return {**d, "tr": [*g["tr"][:2], int(time.time() - g["tr"][2])], "ts": g["ts"]} if g["st"] else d

    def _shake(self):
        """Tilt jitter (0.1 deg units): the tracks shake the robot while it moves, not when it stands."""
        w = self.world
        if w is None or len(w.history) < 2:
            return 8
        (t1, x1, y1, a1), (t2, x2, y2, a2) = w.history[-2], w.history[-1]
        v = math.hypot(x2 - x1, y2 - y1) / max(1e-3, t2 - t1) + abs(a2 - a1) / max(1e-3, t2 - t1) * 0.1
        return 1 + int(min(12, v * 120))

    def _tel(self):
        ms = int((time.time() - self.t0) * 1000)
        led_ma = 0 if self.led["m"] == "off" else int(self.led["n"] * 25 * self.led["b"] / 255 * 0.6)
        return {
            "ms": ms, "vb": 12180 - ms // 2000 % 50, "src": "buck", "rl": self.relays,
            "mot": {"ok": 1, "mv": 12150 if self.relays[0] else 0, "ma": self._mot_ma()},
            "srv": {"ok": 1, "mv": 6010 if self.relays[1] else 0,
                    "ma": self._srv_ma()},
            "yb": 1 if self.relays[0] else 0,
            "out": [round(x) for x in self.out], "enc": [int(e) for e in self.enc],
            "imu": {"ok": 1, "yaw": int(self.imu_yaw() * 10), "pit": random.randint(-self._shake(), self._shake()),
                    "rol": random.randint(-self._shake(), self._shake()), "gz": int((self.out[0] - self.out[1]) * 9)},
            "pca": 1, "sv": self.sv, "sc": list(self.ch), "sg": self._guard_tel(), "sl": self.sl, "mg": self._mguard_tel(),
            "led": {**self.led, "ma": min(led_ma, 2500), **self._song_led()},
            "sled": 1 | 2 | sum(1 << i for i, v in self.sled_manual.items() if v),
            "dip": list(self.dip), "btn": 0, "err": {"i2c1": 0, "i2c2": 0, "fix1": 0, "fix2": 0, "crc": 0, "bad": 0}, "pi": 1,
            "scr": 10, "mr": self.songs[1], "po": poses_hash(self.po), "sk": list(self.sk), **self._dance(), "pty": 0, "fc": self._face(), "gy": self._act()[2], "tc": 380 + int(40 * math.sin(ms / 60000)) + random.randint(-3, 3),
        }

    async def request(self, cmd, retries=2):
        await asyncio.sleep(0.003)
        self.stats["tx"] += 1
        self.stats["rx"] += 1
        t = cmd.split()
        c = t[0].upper()
        a = [x for x in t[1:]]
        now = time.time()
        try:
            if c == "PING":
                return True, "PONG"
            if c == "INFO":
                return True, json.dumps({"fw": "SIMULATOR", "ver": "0.1.0", "pca": 1, "ina": [1, 1],
                                         "imu": 1, "yb": 1, "strip": [1, 417, 833, 1250], "leds": self.led["n"], "servos": 16,
                                         "ch": {"left": 1, "right": 2, "piston": 4}})
            if c == "TELEM":
                self.tel_ms = int(a[0])
                return True, ""
            if c == "STATUS":
                self.on_push({"type": "tel", "data": self._tel()})
                return True, ""
            if c == "ARM":
                self.relays = [int(a[0]), int(a[0])]
                return True, ""
            if c == "RELAY":
                self.relays[int(a[0]) - 1] = int(a[1])
                return True, ""
            if c == "TURN":
                if not self.relays[0]:
                    return False, "NOT_ARMED"
                want = float(a[0])
                self.turn = {"want": want, "got": 0.0, "dir": 1 if want >= 0 else -1, "last": self.imu_yaw(),
                             "max": float(a[1]) if len(a) > 1 else 60.0, "min": float(a[2]) if len(a) > 2 else 30.0,
                             "phase": "run", "rate": 0.0, "fixes": 0, "t0": now, "t": now}
                return True, "TURNING"
            if c == "SIMDIP":                    # simulator only: flip a DIP switch
                i, v = int(a[0]) - 1, int(a[1])
                if self.dip[i] != v:
                    self.dip[i] = v
                    self.on_push({"type": "evt", "data": {"dip": i + 1, "v": v}})
                return True, ""
            if c == "SIMPOSE" and self.world:        # simulator only: robot at x y (mm), turned left by degrees
                with self.world.lock:
                    self.world.x, self.world.y, self.world.yaw = int(a[0]) / 1000, int(a[1]) / 1000, math.radians(int(a[2]))
                return True, ""
            if c in ("STOP", "ESTOP") or (c == "DRIVE" and self.turn) or (c == "ARM" and a and a[0] == "0"):
                if self.turn:
                    self.turn = None
                    self.on_push({"type": "evt", "data": {"turn": "cancel"}})
            if c in ("STOP", "ESTOP"):
                self.tgt = [0.0] * 4
                self.out = [0.0] * 4
                if c == "ESTOP":
                    self.relays = [0, 0]
                    self.on_push({"type": "evt", "data": {"estop": 1}})
                return True, ""
            if c == "DRIVE":
                self.tgt[0], self.tgt[1] = float(a[0]), float(a[1])
                self.last_cmd[0] = self.last_cmd[1] = now
                return True, ""
            if c == "PISTON":
                self.tgt[3] = float(a[0])
                self.last_cmd[3] = now
                return True, ""
            if c == "MOTOR":
                i = int(a[0]) - 1
                self.tgt[i] = float(a[1])
                self.last_cmd[i] = now
                return True, ""
            if c == "SERVO":
                if self.g["st"]:
                    return False, "RELAXED_BY_THE_PROTECTION"
                ch, deg = int(a[0]), int(float(a[1]))
                lo, hi, _ = self.sl[self.ch.index(ch, 0, 4)] if ch in self.ch[:4] else (0, 180, 0)
                self.sv[ch] = max(lo, min(hi, deg))
                return True, ""
            if c == "SIMAMPS":                   # simulator only: servo current in mA, -1 = normal again
                self.amps = int(a[0]) if int(a[0]) >= 0 else None
                return True, ""
            if c == "SIMMOT":                    # simulator only: the same for the motors
                self.m_amps = int(a[0]) if int(a[0]) >= 0 else None
                return True, ""
            if c == "GUARD":
                w = a[0].upper() if a else ""
                if w == "RESET":
                    self.g["st"] = 0
                    self.g_all.clear()
                elif w == "ZERO":
                    self.g["top"] = self.g["pk"] = 0
                elif w == "LIMIT" and 500 <= int(a[1]) <= 10000:
                    self.g["lim"] = int(a[1])
                elif w == "MZERO":
                    self.m["top"] = self.m["pk"] = 0
                    return True, ""
                elif w == "MOTOR" and (int(a[1]) == 0 or 1000 <= int(a[1]) <= 15000):
                    self.m["lim"] = int(a[1])
                    return True, ""
                elif w:
                    return False, "GUARD LIMIT 500..10000 | MOTOR 0 or 1000..15000 | RESET | ZERO | MZERO"
                return True, json.dumps({k: self.g[k] for k in ("st", "lim", "top", "pk", "sh")})
            if c == "SVLIM":
                i = int(a[0])
                if not 0 <= i <= 3:
                    return False, "SVLIM <0-3> <min> <max> (0..180, at least 5 apart) | CLEAR"
                if len(a) > 1 and a[1].upper() == "CLEAR":
                    self.sl[i] = [0, 180, 0]
                elif len(a) > 1:
                    lo, hi = int(a[1]), int(a[2])
                    if lo < 0 or hi > 180 or hi - lo < 5:
                        return False, "SVLIM <0-3> <min> <max> (0..180, at least 5 apart) | CLEAR"
                    self.sl[i] = [lo, hi, 1]
                self.g["sh"] = self.sl[0]
                return True, "%d %d%s" % (*self.sl[i][:2], "" if self.sl[i][2] else " not measured")
            if c == "SHLIM":
                if a and a[0].upper() == "CLEAR":
                    self.g["sh"] = self.sl[0] = [0, 180, 0]
                elif a:
                    lo, hi = int(a[0]), int(a[1])
                    if lo < 0 or hi > 180 or hi - lo < 5:
                        return False, "SHLIM <min> <max> (0..180, at least 5 apart) | CLEAR"
                    self.g["sh"] = self.sl[0] = [lo, hi, 1]
                return True, "%d %d%s" % (*self.g["sh"][:2], "" if self.g["sh"][2] else " not measured")
            if c == "POSES":
                if a:
                    v = [int(x) for x in a]
                    if len(v) != len(self.po) or min(v) < -1 or max(v) > 180:
                        return False, "POSES <arm up> <arm down> <claw L open> <closed> <claw R open> <closed> <camera on the line> (0..180, -1 = not saved)"
                    self.po = v
                return True, " ".join("%d" % x if x >= 0 else "?" for x in self.po)
            if c == "SLOT":
                if a:
                    self.sk = [max(0, min(100, int(a[0]))), max(0, min(5, int(a[1]))), max(30, min(90, int(a[2])))]
                return True, "%d %d %d" % tuple(self.sk)
            if c == "TOUCHMIN":
                if a and not 100 <= int(a[0]) <= 2000:
                    return False, "TOUCHMIN 100..2000"
                self.touch = int(a[0]) if a else self.touch
                return True, str(self.touch)
            if c == "SIMEVT":                    # simulator only: something is tapped on the touch screen
                self.on_push({"type": "evt", "data": json.loads(cmd.split(None, 1)[1])})
                return True, ""
            if c == "SVCH":
                if a:
                    n = [int(x) for x in a]
                    if len(n) != 4 or len(set(n)) != 4 or min(n) < 0 or max(n) > 15:
                        return False, "SVCH <shoulder> <claw L> <claw R> <camera> (0..15)"
                    if self.relays[1]:
                        return False, "SERVO_POWER_IS_ON"
                    self.ch, self.sv, self.g["ts"] = n + [2], [-1] * 16, []
                return True, "%d %d %d %d %s" % (*self.ch[:4], ("not known (EEPROM)", "start values", "saved")[self.ch[4]])
            if c == "RELAX":
                if a[0].upper() == "ALL":
                    self.sv = [-1] * 16
                else:
                    self.sv[int(a[0])] = -1
                return True, ""
            if c == "LED":
                self.led["c"] = "%02x%02x%02x" % (int(a[0]), int(a[1]), int(a[2]))
                if self.led["m"] == "off":
                    self.led["m"] = "solid"
                return True, ""
            if c == "LEDMODE":
                self.led["m"] = a[0].lower()
                return True, ""
            if c == "LEDBRI":
                self.led["b"] = int(a[0])
                return True, ""
            if c == "LEDN":
                self.led["n"] = int(a[0])
                return True, ""
            if c == "SLED":
                if a[1].upper() == "A":
                    self.sled_manual.pop(int(a[0]), None)
                else:
                    self.sled_manual[int(a[0])] = int(a[1])
                return True, ""
            if c == "BEEP":
                return True, ""
            if c == "SONG":
                return True, "-1 auto" if not a or a[0].upper() == "AUTO" else f"{a[0]} song"
            if c == "PARTY":
                return True, ""
            if c == "JACKPOT":
                if self.win_song:
                    self.on_push({"type": "evt", "data": {"ui": "win"}})
                return True, ("SPINNING" if self.relays[0] else "LIGHTS_ONLY_NOT_ARMED")
            if c == "IMUZERO":
                await asyncio.sleep(1.0)
                self.yaw = 0
                return True, ""
            if c == "SCAN":
                await asyncio.sleep(0.2)
                i2c2 = "0x26" if self.relays[0] else "no_motor_power"
                return True, f"I2C1:0x40,0x41,0x44,0x50,0x6A,0x70 I2C2:{i2c2}"
            if c == "HELP":
                return True, ""
        except (IndexError, ValueError):
            pass
        return False, "UNKNOWN_OR_BAD_ARGS"

    async def estop(self, seconds=3.0):
        return await self.request("ESTOP")

    def _act(self):
        """The little show that is on: [ms, fc, gy] of this moment."""
        t0, rec, evt = self.act
        ms = (time.time() - t0) * 1000
        while evt and evt[0][0] <= ms:
            self.on_push({"type": "evt", "data": evt.pop(0)[1]})
        return next((r for r in reversed(rec) if r[0] <= ms), [0, None, [0]]) if rec and ms < rec[-1][0] + 100 else [0, None, [0]]

    def _dance(self):
        """Like Face::danceState() in the firmware: dance, beat, beats a minute, energy, seed."""
        s = self.song
        if not s or time.time() - s["t"] > 1.2 or any(self.out):
            return {}
        return {"dn": [s["dance"], round(((s["no"] - max(0.0, s["at"] - time.time()) * s["bpm"] / 60) % 4096) * 1000), s["bpm"], s["energy"], s["seed"]]}

    def _song_led(self):
        return {"mus": self.song["c"][0], "ma": 600} if self._dance() and self.song["leds"] else {}

    def _face(self):
        """Like Face::state() in the firmware: look, pupils, mouth, sunglasses, colour."""
        now = time.time()
        if self._act()[1]:
            return self._act()[1]
        if self._dance():
            s = self.song
            return [1, [1, 7, 17, 3, 0, 5, 17, 1, 1, 2][s["dance"] % 10], 0, 0, round(4 + 34 * s.get("lv", 0)), int(s["dance"] == 2), s["c"][s["no"] // 16 % 2]]
        until, look, rgb = self.fx if now < self.fx[0] else (0, 0 if int(now / 9) % 3 else 25, "35e0d0")
        x, y = self.gaze if self.gaze != (0.0, 0.0) else (0.6 * math.sin(now * 0.7), 0.25 * math.sin(now * 1.1))
        return [1, look, round(x * 100), round(y * 100), round(abs(14 * math.sin(now * 9))) if until else 0, 0, rgb]

    def fire(self, cmd):
        asyncio.ensure_future(self.request(cmd))

    def send_later(self, text):
        self.sent.append((time.time(), text))

    def drop_later(self):
        pass

    def send_line(self, text):
        self.sent.append((time.time(), text))
        w = text.split()
        try:
            if w[0] == "FX" and not any(self.out):
                import audio as au
                rgb = {"love": "ff7ab8", "angry": "ff4a5e", "green": "4cff5c", "sad": "4f8dff", "down": "6f9dff", "scared": "a987ff", "stars": "ffc83a", "money": "ffc83a", "sleepy": "a987ff"}.get(w[1], "35e0d0")
                self.fx = (time.time() + int(w[2]) / 1000, list(au.MOODS).index(w[1]), w[4][1:] if len(w) > 4 and w[4][0] == "#" else rgb)
            elif w[0] == "FA" and w[1] in self.acts:
                a = self.acts[w[1]]
                self.act = (time.time(), a["rec"], [list(e) for e in a["evt"]])
            elif w[0] == "FM":
                self.song = {} if w[1] == "-1" else {"no": 0, "at": 0.0, **self.song, "t": time.time(), "dance": int(w[1]), "c": [w[2], w[3]], "bpm": int(w[4]), "energy": int(w[5]),
                                                     "leds": w[6] in "12", "seed": int(w[7])}
            elif w[0] == "FK" and self.song:
                self.song.update(no=int(w[1]), at=time.time() + int(w[2]) / 1000)
            elif w[0] == "FV" and self.song:
                self.song["lv"] = sum(int(c, 16) for c in w[1]) / 120
            elif w[0] == "MU" and w[1] == "E":
                L = self.songs[0] if self.songs[0].get("rev") == w[2] else {"rev": w[2]}
                L[int(w[4])] = " ".join(w[6:])
                self.songs = (L, int(w[2]) if len(L) == int(w[3]) + 1 else -1)
            elif w[0] == "MU" and w[1] == "J":
                self.win_song = int(w[2]) != 0
            elif w[0] == "FG":
                self.gaze = (0.0, 0.0) if w[1] == "-1" else (int(w[1]) / 50 - 1, int(w[2]) / 50 - 1)
        except (IndexError, ValueError):
            pass

    def send_preview(self, jpg):
        self.stats["tx"] += 1


# --------------------------------------------------------------------------
#  Config
# --------------------------------------------------------------------------
CAMERA_DEFAULTS = {"enabled": True, "width": 640, "height": 480, "fps": 20, "stream_fps": 12, "jpeg_quality": 70,
                   "screen_w": 192, "screen_h": 144, "screen_fps": 4, "screen_quality": 50}
POSE_DEFAULTS = {
    "shoulder_pick": {"servos": {"shoulder": 90}, "taught": False},
    "shoulder_carry": {"servos": {"shoulder": 90}, "taught": False},
    "claw_open": {"servos": {"claw_l": 90, "claw_r": 90}, "taught": False},
    "claw_closed": {"servos": {"claw_l": 90, "claw_r": 90}, "taught": False},
    "cam_collect": {"servos": {"cam_tilt": 90}, "taught": False},
    "cam_line": {"servos": {"cam_tilt": 90}, "taught": False},
    # where the arm and claws stay while following the line (out of the camera's view, off the floor)
    "arm_line": {"servos": {"shoulder": 90, "claw_l": 90, "claw_r": 90}, "taught": False},
}


SERVO_IDS = ("shoulder", "claw_l", "claw_r", "cam_tilt")      # in the order of the firmware (servomap.h)


def vision_defaults():
    try:
        import vision
        return dict(vision.DEFAULTS)
    except Exception:
        return {}


def load_config(path):
    cfg = json.loads(path.read_text())
    cfg.setdefault("camera", {})
    for k, v in CAMERA_DEFAULTS.items():
        cfg["camera"].setdefault(k, v)
    cfg.setdefault("vision", {})
    for k, v in vision_defaults().items():
        cfg["vision"].setdefault(k, v)
    cfg.setdefault("poses", {})
    for k, v in POSE_DEFAULTS.items():
        cfg["poses"].setdefault(k, copy.deepcopy(v))
    cfg.setdefault("line", {})
    for k, v in line.DEFAULTS.items():
        cfg["line"].setdefault(k, copy.deepcopy(v))
    cfg.setdefault("collect", {})
    for k, v in collect.DEFAULTS.items():
        cfg["collect"].setdefault(k, copy.deepcopy(v))
    # below 30 % (= 58 % real with TRACK_MIN 40) the tracks hardly turn on carpet; an older
    # version saved 10 % as the lowest turn power
    if cfg["collect"].get("pulse_pct_min", 30) < 30:
        cfg["collect"]["pulse_pct_min"] = 30
    # servo ids (older config.json files have none)
    for sv in cfg.get("servos", []):
        if "id" not in sv:
            n = sv.get("name", "").lower()
            sv["id"] = ("shoulder" if "shoulder" in n else "cam_tilt" if "tilt" in n else
                        n.replace(" ", "_") or f"ch{sv['ch']}")
    return cfg


# --------------------------------------------------------------------------
#  Web server
# --------------------------------------------------------------------------
class Panel:
    def __init__(self, args):
        self.args = args
        self.cfg_path = pathlib.Path(args.config).resolve()
        self.cfg = load_config(self.cfg_path)
        if not (args.sim or args.fake_camera):
            self._migrate_real_robot()
        self.clients = set()
        self.link = None
        self.last_tel = None
        self.last_tel_time = 0.0
        self.sv_last = {}                 # channel -> last angle seen while the servo was on (sliders start there)
        self.info = None
        self.cam = None
        self.vision = None
        self.world = None
        self.cam_error = None
        self.collector = collect.Collector(self)
        self.liner = line.LineRunner(self)
        self.dance = dance.Dance(self)   # tracks and arm on the beat of the song
        for o in (self.liner, self.collector):
            o.start = self.dance.before(o.start)      # never both
        self.collector.grab_only = self.dance.before(self.collector.grab_only)
        self.face = {"side": 1}         # small memory of face_word()
        self.dip1 = None                 # DIP switch 1 (start/stop of the competition run)
        self.dip1_tel = None
        self.snap_dir = HERE / "snapshots"
        self.rec_task = None             # Record button: frames for improving the detector
        self.rec = None
        self.pi = None                   # last PiStats reading (for the page)
        self.addrs = []                  # the Pi's addresses: [(kind, ip, name)]
        self.screen_view = "overlay"     # "line" while the screen shows its Line page (floor map)
        self.screen_until = 0.0          # the robot's screen shows the camera page until then
        self.screen_msg = ("", 0.0)      # short message for the robot's screen
        self.screen_list = False         # True = the screen needs the list of songs again
        self.screen_shows = False        # True = tell it the shows and the music of the jackpot now
        self.screen_pic = 0              # Calibrate page of the screen: 0 = map, 1 = camera
        self.green_busy = False          # a colour is being calibrated
        self.audio = None                # speaker (I2S amplifier on the Pi), started with the server
        self.shows = None                # song shows for the touch screen (shows.py)
        self.servo_log = record.ServoLog(HERE / "logs")      # current of the servos while they have power
        self.eyes = None                 # what the face on the screen notices through the camera (see.py)

    # ---- helpers
    def servo_ch(self, sid):
        for s in self.cfg.get("servos", []):
            if s.get("id") == sid:
                return int(s["ch"])
        return None

    def _move_channels(self, want):
        """want = {id: channel}. The last angle of a servo goes with it: its slider must not start where another servo was."""
        moved = [(s, int(s["ch"]), int(want[s["id"]])) for s in self.cfg.get("servos", []) if s.get("id") in want and int(s["ch"]) != int(want[s["id"]])]
        if not moved:
            return ""
        last = dict(self.sv_last)
        for _, old, new in moved:
            self.sv_last.pop(old, None)
            self.sv_last.pop(new, None)
        for s, old, new in moved:
            s["ch"] = new
            if old in last:
                self.sv_last[new] = last[old]
        self.save_config()
        text = ", ".join(f"{s.get('name', s['id'])} CH{old} -> CH{new}" for s, old, new in moved)
        log.info("servo channels: %s", text)
        return text

    def follow_channels(self, sc):
        """The STM32 keeps the channels, because its touch screen and the limits of the shoulder need them without the Pi:
        what it says counts. sc = one channel for each of SERVO_IDS, then 0 = it can't read them, 1 = start values, 2 = saved."""
        if isinstance(sc, list) and len(sc) == 5 and sc[4]:
            text = self._move_channels(dict(zip(SERVO_IDS, sc)))
            if text:
                self.push({"type": "log", "text": "Servo channels taken from the robot: " + text})

    async def set_channels(self, req):
        """Servos > Channels > Save. Nothing moves: the STM32 only takes them while the servos have no power."""
        tel, sv = self.last_tel or {}, self.cfg.get("servos", [])
        if time.time() - self.last_tel_time > 2:
            return False, "the STM32 does not answer"
        sc = tel.get("sc")
        if not sc:
            return False, "upload the new firmware to the STM32 first"
        want = {**dict(zip(SERVO_IDS, sc)), **{s["id"]: int(s["ch"]) for s in sv}}
        names = {s["id"]: s.get("name", s["id"]) for s in sv}
        for k, v in req.items():
            if k not in want or isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 15:
                return False, f"bad channel for {k}: 0 to 15"
            want[k] = v
        used = {}
        for k, v in want.items():
            if v in used:
                return False, f"{names.get(used[v], used[v])} and {names.get(k, k)} are both on CH{v}"
            used[v] = k
        if self.liner.active() or self.collector.active() or self.dance.on():
            return False, "stop the robot first"
        if (tel.get("rl") or [0, 0])[1]:
            return False, "the servos have power: switch ARM off first"
        ok, data = await self.link.request("SVCH " + " ".join(str(want[i]) for i in SERVO_IDS))
        if not ok:
            return False, "not saved: " + str(data or "no answer")
        self._move_channels(want)
        return True, ", ".join(f"{names[s['id']]} CH{s['ch']}" for s in sv)

    def _servo_names(self):
        return [(str(s.get("id") or f"ch{s['ch']}").replace(",", " "), int(s["ch"])) for s in self.cfg.get("servos", [])]

    def _migrate_real_robot(self):
        """One-off fixes of older config.json files on the real robot (not in the simulator,
        whose camera sits where the old defaults say)."""
        mig = self.cfg.setdefault("migrations", [])
        if "cam_y_v14" not in mig:
            # Calibrate can't measure how far ahead of the turning centre the camera is. The v14
            # CAD: the OAK-D lens is 136 mm ahead of the middle of the tracks' contact with the
            # floor, 150 mm to the front edge. The old 30 mm (the simulator's) made everything
            # look ~10 cm nearer than it is: green turns, the goal stop and obstacles came early.
            L = self.cfg["line"]
            if float(L.get("cam_y_mm", 30.0)) == 30.0:
                d = 136.0 - 30.0
                L["cam_y_mm"] = 136.0
                for k, old in (("map_y0_mm", 40.0), ("map_y1_mm", 380.0)):
                    if float(L.get(k, old)) == old:
                        L[k] = old + d                    # the map moves with the view
                if float(L.get("front_mm", 120.0)) == 120.0:
                    L["front_mm"] = 150.0
                log.info("config: camera 136 mm ahead of the turning centre (was 30), map %s..%s mm, front %s mm",
                         L["map_y0_mm"], L["map_y1_mm"], L["front_mm"])
            mig.append("cam_y_v14")
            self.cfg_path.with_suffix(".json.tmp").write_text(json.dumps(self.cfg, indent=2))
            os.replace(self.cfg_path.with_suffix(".json.tmp"), self.cfg_path)

    def save_config(self):
        tmp = self.cfg_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.cfg, indent=2))
        os.replace(tmp, self.cfg_path)
        self.push({"type": "config", "config": self.cfg})

    def push(self, msg):
        if msg["type"] == "evt" and isinstance(msg.get("data"), dict):
            self.on_robot_event(msg["data"])
        if msg["type"] == "tel":
            self.last_tel = msg["data"]
            self.last_tel_time = time.time()
            self.follow_channels(msg["data"].get("sc"))
            self.servo_log.feed(msg["data"], self._servo_names(), "line" if self.liner.active() else "collect" if self.collector.active() else "dance" if self.dance.on() else "")
            for ch, a in enumerate(msg["data"].get("sv") or []):
                if isinstance(a, (int, float)) and a >= 0:
                    self.sv_last[ch] = a
            dip = msg["data"].get("dip")
            if isinstance(dip, list) and dip:
                v = bool(dip[0])
                if v == self.dip1_tel:            # same in two telemetry lines in a row (no bounce)
                    self.on_dip1(v)
                self.dip1_tel = v
        if not self.clients:
            return
        data = json.dumps(msg)
        for ws in list(self.clients):
            if not ws.closed:
                asyncio.ensure_future(self._send(ws, data))

    @staticmethod
    async def _send(ws, data):
        try:
            await ws.send_str(data)
        except (ConnectionError, RuntimeError):        # the page was closed at this moment
            pass

    # ---- startup
    async def start_link(self, app):
        if self.args.sim:
            self.link = SimLink(self.push)
            self.link.ch = [self.servo_ch(i) if self.servo_ch(i) is not None else d for i, d in zip(SERVO_IDS, self.link.ch)] + [2]
            log.info("SIMULATOR mode (no robot)")
        else:
            self.link = SerialLink(self.args.port, self.args.baud, self.push)
            log.info("serial %s @ %d", self.args.port, self.args.baud)
        app["watchdog"] = asyncio.ensure_future(self.watchdog())
        loop = asyncio.get_running_loop()
        self.audio = audio.Player(self.cfg.setdefault("audio", {}), sim=self.args.sim,
                                  changed=lambda: loop.call_soon_threadsafe(self.audio_push),
                                  free=lambda: not self.liner.active())
        try:
            import shows
            self.shows = shows.Shows(self.audio) if self.audio.beats else None
        except Exception as e:                 # the songs play and the face dances without it
            log.warning("song show: %s", e)
        app["audio_events"] = asyncio.ensure_future(self.audio_events())
        if self.cfg["camera"]["enabled"] and not self.args.no_camera:
            self.start_camera()
        try:
            import see
            self.eyes = see.Watcher(self).start()
        except Exception as e:                 # everything else works without it, the face is only less curious
            log.warning("the face can't use the camera: %s", e)
        app["vision_push"] = asyncio.ensure_future(self.vision_push())
        app["screen_preview"] = asyncio.ensure_future(self.screen_preview())
        app["screen_status"] = asyncio.ensure_future(self.screen_status())
        app["face"] = asyncio.ensure_future(self.face_lines())
        app["screen_music"] = asyncio.ensure_future(self.screen_music())
        app["screen_poses"] = asyncio.ensure_future(self.screen_poses())
        app["screen_calib"] = asyncio.ensure_future(self.screen_calib())
        app["face_push"] = asyncio.ensure_future(self.face_push())
        app["net_status"] = asyncio.ensure_future(self.net_status())
        app["pi_status"] = asyncio.ensure_future(self.pi_status())

    # ---- speaker
    def audio_push(self):
        if self.audio:
            self.push(self.audio.info())

    async def audio_events(self):
        """Sounds of a line run on the speaker; the position of the song once a second for the page."""
        was, n, loop = False, 0, asyncio.get_running_loop()
        for _ in range(12):                               # right after the Pi starts the sound card can be a little late
            if await loop.run_in_executor(None, self.audio.ready):
                break
            await asyncio.sleep(5.0)
        self.audio_push()
        if self.audio.cfg["hello"] and self.audio.dev:
            self.audio.sound("Hello")
        while True:
            await asyncio.sleep(0.25)
            try:
                on = self.liner.active()
                if on != was:
                    was = on
                    self.audio.run_event("start" if on else "done" if self.liner.info().get("state") == "finished" else "stop")
                n += 1
                if n % 4 == 0 and self.clients and self.audio.track and not self.audio.paused:
                    self.audio_push()
            except Exception as e:
                log.warning("speaker events: %s", e)

    async def music_put(self, request):
        """A song from the page: already a WAV (mono, 16 bit, 44.1 kHz), made by the browser."""
        name = audio.clean_name(request.match_info["name"])
        if not name:
            raise web.HTTPBadRequest(text="the file name is empty")
        d = self.audio.dir
        d.mkdir(exist_ok=True)
        if self.liner.active():
            raise web.HTTPConflict(text="not during a run")
        size = request.content_length or 0
        if size > audio.MAX_FILE:
            raise web.HTTPRequestEntityTooLarge(max_size=audio.MAX_FILE, actual_size=size, text="longer than 17 minutes")
        if shutil.disk_usage(d).free < size + 500 * 1024 * 1024:
            raise web.HTTPInsufficientStorage(text="the Pi's card is almost full")
        tmp = d / f".upload_{int(time.time() * 1000)}.part"
        got = 0
        try:
            with open(tmp, "wb") as f:
                async for block in request.content.iter_chunked(1 << 16):
                    got += len(block)
                    if self.liner.active():
                        raise web.HTTPConflict(text="a run has started: send it again afterwards")
                    if got > audio.MAX_FILE:
                        raise web.HTTPRequestEntityTooLarge(max_size=audio.MAX_FILE, actual_size=got, text="longer than 17 minutes")
                    f.write(block)
            ok, text = self.audio.add_file(tmp, name, request.query.get("bpm", 0), request.query.get("off", 0))
        finally:
            tmp.unlink(missing_ok=True)
        if not ok:
            raise web.HTTPBadRequest(text=text)
        return web.json_response({"ok": True, "name": text})

    async def show_http(self, request):
        """The song show of a song (shows.py)."""
        import shows
        return await shows.http(request, self.shows, lambda: self.liner.active() or self.collector.active())

    async def music_get(self, request):
        name = audio.clean_name(request.match_info["name"])
        if name not in self.audio.meta:
            raise web.HTTPNotFound()
        return web.FileResponse(self.audio.dir / f"{name}.wav")

    async def audio_op(self, op, req):
        a = self.audio
        loop = asyncio.get_running_loop()
        if op == "audio_play":
            if self.liner.active() and a.cfg["quiet_run"]:
                return False, "quiet during a run"
            return await loop.run_in_executor(None, a.play, req.get("kind", "song"), req.get("key", 0), req.get("slot"))
        if op == "audio_sound":
            return await loop.run_in_executor(None, a.sound, str(req.get("name", "Test")))
        if op == "audio_test":                            # the sync test: tock, tick and flash together
            if req.get("on", True) and (self.liner.active() or self.collector.active()):
                return False, "not during a run"
            return await loop.run_in_executor(None, a.test, bool(req.get("on", True)))
        if op == "audio_next":
            return await loop.run_in_executor(None, a.next, -1 if req.get("back") else 1)
        if op == "audio_stop":
            return a.stop()
        if op == "audio_here":
            return a.here_is(req)
        if op == "audio_pause":
            return a.pause(req.get("on", True))
        if op == "audio_seek":
            return a.seek(req.get("s", 0))
        if op == "audio_delete":
            ok = a.delete(str(req.get("name", "")))
            if ok[0] and self.shows:
                self.shows.delete(str(req.get("name", "")))
            return ok
        if op == "audio_edit":
            return a.edit(str(req.get("name", "")), req.get("title"), req.get("group"))
        if op == "audio_info":
            a.ready()
            self.audio_push()
            return a.info()["ok"], a.why() if not a.info()["ok"] else a.card
        if op == "audio_set":
            for k, v in (req.get("params") or {}).items():
                if k == "volume":
                    a.cfg[k] = max(0, min(100, int(v)))
                elif k == "sync":
                    a.cfg[k] = max(-audio.SYNC, min(audio.SYNC, int(v)))
                elif k in audio.DEFAULTS:
                    a.cfg[k] = bool(v)
            if not req.get("live"):                       # while the slider moves: not on the card yet
                self.save_config()
            self.audio_push()
            return True, ""
        return False, f"unknown op {op}"

    def start_camera(self):
        cc = self.cfg["camera"]
        try:
            import camera
            import vision
        except ImportError as e:      # numpy / OpenCV missing
            self.cam_error = f"camera off: {e} (run install_camera.sh and start with ~/htf-venv/bin/python)"
            log.error(self.cam_error)
            return
        if self.args.sim or self.args.fake_camera:
            link = self.link if self.args.sim else type("L", (), {"out": [0] * 4, "sv": [-1] * 16})()
            self.world = camera.SimWorld(link, lambda: self.cfg, spin_min=self.args.sim_spin_min)
            if self.args.sim:
                self.link.world = self.world
            self.cam = camera.SimCamera(cc["width"], cc["height"], min(cc["fps"], 15), self.world).start()
        else:
            self.cam = camera.OakCamera(cc["width"], cc["height"], cc["fps"]).start()
        self.vision = vision.VisionRunner(self.cam, self.cfg["vision"], self.overlay_info).start()
        self.vision.line.set_cfg(self.cfg["line"])

    def overlay_info(self):
        d = self.collector.info()
        d["line_draw"] = {"hud": self.liner.hud() if self.liner.active() else "line view (not running)",
                          "target": self.liner.target if self.liner.active() else None,
                          "stem": self.liner.active() and self.liner.stem_on}
        return d

    async def stop_camera(self, app):
        if self.audio:
            self.audio.close()
        self.servo_log.close()
        if self.eyes:
            self.eyes.running = False
        if self.cam:
            self.cam.stop()
        if self.vision:
            self.vision.running = False

    async def watchdog(self):
        """Keep telemetry running (also after an STM32 reset) and report link state."""
        while True:
            if time.time() - self.last_tel_time > 2.0:
                ms = int(self.cfg["line"]["telem_ms"]) if self.liner.active() else 200
                ok, data = await self.link.request(f"TELEM {ms}", retries=0)
                if ok:                                    # it has just started: maybe with a new firmware
                    ok2, info = await self.link.request("INFO", retries=1)
                    if ok2:
                        try:
                            self.info = json.loads(info)
                        except ValueError:
                            pass
            # keep-alive: lights LED_PI on the shield and measures the round trip
            t0 = time.time()
            ok, _ = await self.link.request("PING", retries=0)
            rtt = round((time.time() - t0) * 1000, 1) if ok else None
            self.push({"type": "link", "stm32": time.time() - self.last_tel_time < 1.5,
                       "rtt": rtt, "stats": self.link.stats, "info": self.info,
                       "clients": len(self.clients)})
            await asyncio.sleep(0.5)

    def cam_state(self):
        if self.cam is None:
            return {"ok": False, "status": self.cam_error or "camera disabled"}
        return {"ok": self.cam.ok, "status": self.cam.status, "fps": round(self.cam.fps_meas, 1),
                "proc_ms": round(self.vision.proc_ms, 1) if self.vision else None,
                **(self.vision.finder_info() if self.vision else {}),
                "size": [self.cam.w, self.cam.h], "info": self.cam.info}

    # ---- the robot's own touch screen
    def on_dip1(self, on):
        """DIP switch 1 = the rules' start/stop switch: OFF->ON starts a run, ON->OFF stops it."""
        prev, self.dip1 = self.dip1, on
        if prev is None or prev == on or not self.cfg["line"].get("dip_start", True):
            return
        if on:
            asyncio.ensure_future(self._dip_start())
        else:
            asyncio.ensure_future(self.liner.stop("switch 1 off"))

    async def _dip_start(self):
        ok, why = await self.liner.start("switch 1")
        self.screen_msg = ("RUN started" if ok else why, time.time())
        if not ok:
            self.liner.state, self.liner.msg = "stopped", why
            await self.link.request("BEEP 400 400", retries=0)

    def on_robot_event(self, d):
        ui = d.get("ui")
        if self.eyes and ("say" in d or "snd" in d):
            self.eyes.heard(d)
        if d.get("estop") or d.get("v") and d.get("btn") or d.get("err"):
            self.dance.off("servos relaxed by the protection" if d.get("guard") else "stopped on the robot", quiet=bool(d.get("estop") or d.get("guard")))
        if d.get("guard"):                       # servo protection: without the arm no ball can be collected
            log.warning("servo protection: %s", d.get("err"))
            if self.collector.active():
                asyncio.ensure_future(self.collector.abort("the servo protection has relaxed the servos"))
        if d.get("mguard"):                      # current limit of the motors: nothing can drive on until he presses ARM
            log.warning("motor protection: %s", d.get("err"))
            asyncio.ensure_future(self.liner.stop("the current limit has switched the motors off"))
            if self.collector.active():
                asyncio.ensure_future(self.collector.abort("the current limit has switched the motors off"))
        if "turn" in d:
            self.liner.on_event(d)
        if d.get("dip") == 1:
            self.on_dip1(bool(d.get("v")))
        if ui == "run":
            asyncio.ensure_future(self.screen_run())
        if ui == "cam":
            self.screen_until = time.time() + 3.0 if d.get("on") else 0.0
            self.screen_view = d["view"] if d.get("view") in ("line", "cal") else "overlay"
            self.screen_pic = d.get("pic", 0)
        elif ui == "collect":
            asyncio.ensure_future(self.screen_collect())
        elif ui == "abort":
            asyncio.ensure_future(self.collector.abort("stopped from the robot screen"))
        elif ui == "mus":
            asyncio.ensure_future(self.screen_song(d))
        elif ui == "cal":
            asyncio.ensure_future(self.screen_cal_tap(d))
        elif ui in ("win", "lose"):
            asyncio.ensure_future(self.jackpot_play(ui))
        if d.get("estop"):
            asyncio.ensure_future(self.collector.abort("STOP on the robot"))
            asyncio.ensure_future(self.liner.stop("STOP on the robot"))

    # ---- Arcade > Music on the robot's screen: the list of songs, what plays, and what is tapped there
    def screen_songs(self):
        """[(own, kind, id, title)] in the order of the page, and a number that changes with the list."""
        a = self.audio
        L = [(1, "file", k, a.title(k)) for k in a.names()] + [(0, "song", i, s[0]) for i, s in enumerate(a.songs)]
        L = [(o, k, i, screen_text(t, 40) or f"Song {n + 1}") for n, (o, k, i, t) in enumerate(L[:96])]
        return L, zlib.crc32(repr(L).encode()) % 30000 + 1

    async def screen_music(self):
        """MU S = what the speaker plays (every second and when it changes), MU E = the list, when the screen has another one ("mr"),
        MU V = the songs with a show (Arcade > Party there), MU J and MU L = the win song and the lose song of the slot machine,
        MU X = are they chosen with their video, and which of these videos plays now (1 = win, 2 = lose)."""
        films, x_last = set(), ""
        last, t_last, t_list, t_show, loop = None, 0.0, 0.0, 0.0, asyncio.get_running_loop()
        while True:
            await asyncio.sleep(0.15)
            tel = self.last_tel or {}
            if self.link is None or self.audio is None or tel.get("scr", 0) < 6:
                continue
            try:
                a, now = self.audio, time.monotonic()
                L, rev = self.screen_songs()
                if tel.get("mr") != rev and now - t_list > 2.5 or self.screen_list:
                    t_list, self.screen_list = now, False
                    for i, (own, _, _, t) in enumerate(L):
                        self.link.send_line(f"MU E {rev} {len(L)} {i} {own} {t}")
                        if i % 8 == 7:
                            await asyncio.sleep(0.02)
                tr, h = a.track, a.heard()
                idx = next((i for i, s in enumerate(L) if tr and (s[1], s[2]) == (tr["kind"], tr["id"])), -1)
                state = (2 if a.paused else 1) if tr else 0
                flags = (1 if a.cfg["leds"] else 0) | (2 if a.dev and not a.err else 0)
                pos = max(0, a.pos / audio.RATE - (0 if a.sim else audio.DELAY)) if tr else 0
                name = screen_text(tr["name"] if tr else h[0] if h else "", 46)
                key = (state, a.cfg["volume"], flags, idx, name)
                if key != last or now - t_last > 1.0:
                    last, t_last = key, now
                    self.link.send_line(f"MU S {state} {int(pos)} {round(tr['len']) if tr else 0} {a.cfg['volume']} {flags} {idx} {name}".rstrip())
                slot = tr.get("slot") if tr and not a.paused else None
                x = f"MU X {int(self.slot_film('win', films))} {int(self.slot_film('lose', films))} {(1 if slot[0] == 'win' else 2) if slot and slot[1] else 0}"
                if tel.get("scr", 0) >= 10 and x != x_last:
                    x_last = x
                    self.link.send_line(x)
                if tel.get("scr", 0) >= 9 and (now - t_show > 3.0 or self.screen_shows) and not self.liner.active():
                    t_show, self.screen_shows = now, False
                    at = {i: n for n, (_, k, i, _) in enumerate(L) if k == "file"}
                    S = await loop.run_in_executor(None, self.shows.list) if self.shows else []
                    v = [at[x["name"]] * 2 + bool(x["video"]) for x in sorted(S, key=lambda x: not x["video"]) if x["name"] in at][:32]
                    self.link.send_line(" ".join(map(str, ["MU V", rev, len(v), *v])))
                    films, x_last = {x["name"] for x in S if x["video"]}, ""       # MU X once more, with the next round
                    for c, w in (("J", "win"), ("L", "lose")):
                        k = self.jackpot_song(w)
                        self.link.send_line(f"MU {c} {at.get(k, -2) + 1 if k else 0} {screen_text(a.title(k), 40) if k else ''}".rstrip())
            except Exception as e:
                log.warning("screen music: %s", e)
                await asyncio.sleep(1)

    async def screen_song(self, d):
        a, do = self.audio, d.get("do")
        if a is None:
            return
        try:
            if do == "leds":
                await self.audio_op("audio_set", {"params": {"leds": bool(d.get("v"))}})
            elif do == "vol":
                await self.audio_op("audio_set", {"params": {"volume": int(d.get("v", 40))}})
            elif do == "stop":
                a.stop()
            elif do in ("win", "lose"):                           # Arcade > Jackpot: 0 = Tetris / funeral march, else one of his own songs
                L, rev = self.screen_songs()
                i = int(d.get("v", 0)) - 1
                if i >= 0 and (d.get("r") != rev or i >= len(L) or L[i][1] != "file"):
                    self.screen_list = self.screen_shows = True
                else:
                    self.set_jackpot(L[i][2] if i >= 0 else "", do, bool(d.get("f")))
            elif self.liner.active() and a.cfg["quiet_run"]:
                self.screen_msg = ("quiet during a run", time.time())
            elif do == "song":
                L, rev = self.screen_songs()
                i = int(d.get("v", -1))
                if d.get("r") != rev or not 0 <= i < len(L):
                    self.screen_list = True                       # the list is new: send it, don't play the wrong song
                else:
                    await self.audio_op("audio_play", {"kind": L[i][1], "key": L[i][2]})
            elif do == "play" and a.track:
                a.pause(not a.paused)
            elif do in ("play", "next", "prev"):
                await self.audio_op("audio_next", {"back": do == "prev"})
        except Exception as e:
            log.warning("music on the screen: %s", e)

    # ---- music of the slot machine: "" = Tetris (win) and the funeral march (lose) on the buzzer, else one of his own songs on the speaker,
    #      or the video of that song's show: on the robot's screen, with its sound
    SLOT_SONG = {"win": ("song", "Tetris"), "lose": ("lose", "Funeral march")}

    def jackpot_song(self, which="win"):
        k = (self.cfg.get("jackpot") or {}).get(self.SLOT_SONG[which][0]) or ""
        return k if self.audio and k in self.audio.meta else ""       # deleted: the buzzer's tune

    def slot_film(self, which, films):
        """Is it the video that he wants? films: the songs that have one (without it the song plays alone)."""
        return bool((self.cfg.get("jackpot") or {}).get(self.SLOT_SONG[which][0] + "_video")) and self.jackpot_song(which) in films

    async def films(self):
        """The songs whose show has a video."""
        S = await asyncio.get_running_loop().run_in_executor(None, self.shows.list) if self.shows else []
        return {x["name"] for x in S if x["video"]}

    def song_show(self, h):
        """The show of the song that is heard now (shows.py). The slot machine's music: only the video, or the song without it, as he has chosen."""
        if not (h and h[2] and h[5] and self.shows and self.last_tel["scr"] >= 7):
            return None
        show, tr = self.shows.get(h[5]), self.audio.track
        slot = tr.get("slot") if tr and tr["id"] == h[5] and not self.audio.paused else None
        if slot and show and show.video:
            return show.film() if slot[1] else None
        return show

    def set_jackpot(self, key, which="win", video=False):
        if key and not (self.audio and key in self.audio.meta):
            return False, "no such song"
        k = self.SLOT_SONG[which][0]
        self.cfg.setdefault("jackpot", {}).update({k: str(key or ""), k + "_video": bool(key and video)})
        self.save_config()
        self.screen_shows = True
        return True, self.audio.title(key) if key else self.SLOT_SONG[which][1]

    async def jackpot_play(self, which="win"):
        """The slot machine has won or lost and leaves the music to the Pi. (Without the song the robot plays its own tune after 2.5 s.)"""
        k = self.jackpot_song(which)
        if not k or self.liner.active():
            return False, "no song"
        tr = self.audio.track
        if which == "lose" and tr and not tr.get("slot"):
            return True, "your music goes on"                         # he listens to something: losing doesn't stop it
        ok, why = await self.audio_op("audio_play", {"kind": "file", "key": k, "slot": (which, self.slot_film(which, await self.films()))})
        if not ok:
            log.warning("%s song of the slot machine: %s", which, why)
        return ok, why

    # ---- positions saved on the page: the touch screen, the party and the face use them too, also without the Pi
    def pose_values(self):
        v = []
        for name, sid in SCREEN_POSES:
            p = self.cfg["poses"].get(name) or {}
            d = (p.get("servos") or {}).get(sid) if p.get("taught") else None
            v.append(max(0, min(180, int(d))) if isinstance(d, (int, float)) else -1)
        return v

    async def screen_poses(self):
        """The robot tells a number made from the positions it has ("po"). Another number than ours: send them again. Nothing moves."""
        while True:
            await asyncio.sleep(0.3)
            po = (self.last_tel or {}).get("po")
            if self.link is None or po is None or time.time() - self.last_tel_time > 1.5 or self.liner.active() or self.collector.active():
                continue
            v = self.pose_values()
            if po == poses_hash(v):
                continue
            try:
                ok, data = await self.link.request("POSES " + " ".join(map(str, v)), retries=1)
                if ok:
                    self.push({"type": "log", "text": "The touch screen has the saved positions now"})
                else:
                    log.warning("positions for the touch screen: %s", data)
            except Exception as e:
                log.warning("positions for the touch screen: %s", e)
            await asyncio.sleep(2.0)                              # the next telemetry line has the new number

    # ---- Calibrate on the robot's screen: the same as the page's Calibrate tab
    def screen_cal_open(self):
        return self.screen_view == "cal" and time.time() <= self.screen_until

    async def screen_calib(self):
        """CL S = what is seen right now, CL K = when each thing was calibrated. Only while the screen shows that page."""
        sent, t_sent, loop = None, 0.0, asyncio.get_running_loop()
        while True:
            await asyncio.sleep(0.4)
            if self.link is None or not self.screen_cal_open():
                sent = None
                continue
            try:
                c, see = self.cfg["line"], self.liner.info()["see"] or {}
                n = await loop.run_in_executor(None, self.vision.line_length) if see.get("line") and hasattr(self.vision, "line_length") else None      # {"mm", "to"} or None
                self.link.send_line("CL S %d %s" % (bool(c.get("cal_straight", True)), " ".join(str(int(bool(see.get(k)))) for k in ("line", "green", "red", "silver"))) +
                                    " %d %d" % ((round(n["mm"]), {"crossing": 1, "end": 2, "view": 3}.get(n.get("to"), 0)) if n else (-1, 0)))
                K = []
                for i, w in enumerate(SCREEN_CAL[:5]):
                    k = self.cfg.get("calib", {}).get(w)
                    if not k:
                        K.append(f"CL K {i} 0 0 not yet")
                        continue
                    t = time.localtime(k["t"])
                    st, text = (3, "old values") if k.get("undone") else (2, "by hand") if any(c.get(q) != v for q, v in k["now"].items()) else \
                        (1, f"{t.tm_mday} {time.strftime('%b %H:%M', t)}")
                    K.append(f"CL K {i} {st} {int(bool(k.get('old')))} {text}")
                if K != sent or time.time() - t_sent > 2:
                    sent, t_sent = K, time.time()
                    for x in K:
                        self.link.send_line(x)
            except Exception as e:
                log.warning("calibration on the screen: %s", e)

    async def screen_cal_tap(self, d):
        if "bent" in d:
            await self.op({"op": "line_set", "params": {"cal_straight": bool(d["bent"])}})
            return
        what = d.get("do") or d.get("undo")
        if what not in SCREEN_CAL:
            return
        try:
            if d.get("do"):
                ok, data = await self.calibrate({"what": what})
                r = json.loads(data) if ok else {}
                kind, text = (2 if r.get("warn") else 1, cal_text(what, r)) if ok else (0, data)
            else:
                ok, data = self.cal_undo(what)
                kind, text = (3, cal_values(json.loads(data))) if ok else (0, data)
        except Exception as e:
            log.exception("calibration from the screen")
            kind, text = 0, str(e)
        text = str(text)
        line = f"CL R {SCREEN_CAL.index(what)} {kind} {screen_text(text[:1].upper() + text[1:], 225)}"
        self.link.send_line(line)
        await asyncio.sleep(0.6)
        self.link.send_line(line)                                 # twice: a lost line would look like no answer (the screen shows it once)

    async def screen_run(self):
        if self.liner.active():
            await self.liner.stop("RUN button on the robot screen")
            self.screen_msg = ("run stopped", time.time())
            return
        ok, why = await self.liner.start("screen")
        self.screen_msg = ("RUN started" if ok else why, time.time())
        if not ok:
            self.liner.state, self.liner.msg = "stopped", why

    async def screen_collect(self):
        if not self.vision:
            self.screen_msg = ("no camera", time.time())
            return
        targets, _ = self.vision.targets()
        if not targets:
            self.screen_msg = ("no ball in view", time.time())
            return
        ok, why = await self.collector.start(targets[0]["id"], "collect")
        self.screen_msg = ("collecting #%d" % targets[0]["id"] if ok else why, time.time())

    def screen_map(self, cal=False):
        """Floor map for the screen's Line page: 0.35 px per mm, 140 px = 400 mm wide, the bottom row is the
        robot's front edge (150 mm ahead of the turning centre), where the screen draws the robot to scale.
        cal: for its Calibrate page, with everything that counts as green or red."""
        import cv2
        import numpy as np
        v, L, k = self.vision, self.cfg["line"], 0.35
        draw = dict((v.overlay_info() or {}).get("line_draw") or {}, colours=cal)
        if cal and hasattr(v.line, "ruler"):                  # how long the line in view is
            p = v.snapshot() or {}
            draw["ruler"] = v.line.ruler(p.get("bgr"), p.get("K"), p.get("seq"))
        img = v.line.render(draw, scale=2)
        img[:18] = (16, 9, 24)                                # its text strip: unreadable at this size
        y0 = L["map_y0_mm"] + 136 - L.get("cam_y_mm", 136)
        w, h = round(2 * L.get("map_x_mm", 200) * k), round((L["map_y1_mm"] - L["map_y0_mm"]) * k)
        img = cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA)
        cut = round((150 - y0) * k)
        out = np.full((max(16, min(150, h - cut)), 140, 3), (16, 9, 24), np.uint8)
        img = img[:h - cut] if cut > 0 else img
        n, m = min(out.shape[0], img.shape[0]), min(140, w)
        img = img[:n, (w - m) // 2:(w - m) // 2 + m]
        out[:n, (140 - m) // 2:(140 - m) // 2 + m] = img
        return cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 60])[1].tobytes()

    async def screen_preview(self):
        """While the robot's screen shows the camera or the Line page: small JPEG frames."""
        loop = asyncio.get_running_loop()
        mine = False                                          # line preview switched on for the screen
        while True:
            cc = self.cfg["camera"]
            await asyncio.sleep(1.0 / max(1, cc.get("screen_fps", 4)))
            want = self.screen_view in ("line", "cal") and time.time() <= self.screen_until and not self.collector.active()
            if want and not self.liner.preview and self.vision:
                self.liner.set_preview(True)
                mine = True
            elif not want and mine:
                self.liner.set_preview(False)
                mine = False
            if time.time() > self.screen_until or not self.vision or not hasattr(self.link, "send_preview"):
                continue
            size = (int(cc.get("screen_w", 192)), int(cc.get("screen_h", 144)))
            try:
                if self.screen_view == "line" or self.screen_view == "cal" and not self.screen_pic:
                    if (self.vision.snapshot() or {}).get("line") is None:
                        continue
                    jpg = await loop.run_in_executor(None, self.screen_map, self.screen_view == "cal")
                else:
                    if self.screen_view == "cal":             # small beside the buttons
                        size = (140, 105)
                    jpg = await loop.run_in_executor(None, self.vision.render, "overlay", False,
                                                     int(cc.get("screen_quality", 50)), size)
                self.link.send_preview(jpg)
            except Exception as e:
                log.warning("screen preview: %s", e)

    def screen_v2(self):
        """The firmware on the robot has the new screen (it understands the PI and LN lines)."""
        return self.link is not None and (self.last_tel or {}).get("scr", 0) >= 2

    async def screen_status(self):
        """VIS line for the robot's screen every 0.5 s: balls, state, message.
        During a line run the state is RUN-<state> (the screen's RUN button shows it)."""
        while True:
            await asyncio.sleep(0.5)
            if self.link is None:
                continue
            try:
                lr = self.liner
                msg, t = self.screen_msg
                if lr.active():
                    st, m = "RUN-" + lr.state.replace(" ", "_"), lr.msg
                    targets = []
                else:
                    targets = self.vision.targets()[0] if self.vision else []
                    info = self.collector.info()
                    st, m = info.get("state") or "idle", info.get("msg") or ""
                    if lr.state in ("finished", "lost", "stopped", "error") and time.time() - lr.t0 < 600:
                        m = m or f"run: {lr.state} {lr.msg}"
                if time.time() - t <= 4:
                    m = msg
                m = "".join(ch if 32 <= ord(ch) < 127 else "?" for ch in m)[:60]
                near = targets[0] if targets else None
                self.link.send_line("VIS %d %s %d %s %d %s" % (
                    len(targets), st, round(near["dist"] / 10) if near and near["dist"] is not None else -1,
                    near["color"] if near else "-", round(self.cam.fps_meas) if self.cam else 0, m))
                if self.screen_v2():
                    i = lr.info()
                    c = i["counts"] or {}
                    self.link.send_line("LN %d %d %d %d %s" % (
                        i["on"], round(i["t"] * 10), i["travel"], round((i["tilt"] or 0) * 10),
                        " ".join(str(int(c.get(k) or 0)) for k in
                                 ("markers", "corners", "turns", "gaps", "lost", "obstacles"))))
            except Exception as e:
                log.warning("screen status: %s", e)

    # ---- the face on the robot's screen
    def face_word(self, now):
        """What the robot is doing now, in one word + a number, for the face (firmware face.cpp, table WORD)."""
        lr, co, f = self.liner, self.collector, self.face
        co_on = co.active()
        if lr.active():
            st, m = lr.state, lr.msg or ""
            left = "left" in m
            f["end"] = None
            f["ran"] = True
            if st == "starting":
                return "start"
            if st == "intersection":
                return "green -1" if left else "green 1" if "right" in m else "green 2"
            if st == "corner":
                deg = re.search(r"(left|right) (\d+)", m)
                return f"corner {(-1 if deg[1] == 'left' else 1) * int(deg[2])}" if deg else "corner 90"
            if st == "search":
                return "back" if "backing" in m else "search"
            if st == "obstacle":
                if "going round" in m:
                    f["side"] = -1 if "on the left" in m else 1
                return f"{'around' if 'back to' in m else 'obstacle'} {f['side']}"
            if st in ("gap", "goal"):
                return st
            if st == "evac":
                if co_on:
                    f["co"] = True
                    return self._pick_word(co.state)
                if f.pop("co", False):
                    f["got"] = (now + 1.6, "got" if co.state == "done" else "missed")
                if f.get("got") and now < f["got"][0]:
                    return f["got"][1]
                if "releasing" in m:
                    return "drop"
                if "corner" in m:
                    return "carry"
                if "exit" in m:
                    return "exit"
                return ("victim 1" if "black" in m else "victim 0") if "victim" in m else "evac"
            if m.startswith("stuck"):
                return "stuck"
            tilt, lim = lr._tilt() or 0, float(self.cfg["line"].get("ramp_deg", 9))
            if abs(tilt) > (lim * 0.6 if f.get("hill") else lim):
                f["hill"] = True
                return "up" if tilt > 0 else "down"
            f["hill"] = False
            if getattr(lr, "mk", None):                 # a green square is in view, not decided yet
                f["near"] = (now + 0.5, -1 if lr.mk[-1]["side"] == "L" else 1)
            if f.get("near") and now < f["near"][0]:
                return f"near {f['near'][1]}"
            return "follow"
        if f.pop("ran", False):                         # the run just ended
            t = round(lr.info()["t"])
            gave_up = lr.state == "stopped" and (lr.msg or "").startswith(("line lost", "stuck"))
            f["end"] = (now + 9, "lost" if gave_up else {"finished": f"finish {t}", "lost": "lost", "error": "error"}.get(lr.state, "stop"))
        if f.get("end"):
            if now < f["end"][0]:
                return f["end"][1]
            f["end"] = None
        if co_on:
            f["co"] = True
            return self._pick_word(co.state)
        if f.pop("co", False):
            f["got"] = (now + 5, "got" if co.state == "done" else "missed" if co.state == "failed" else "idle")
        if f.get("got") and now < f["got"][0]:
            return f["got"][1]
        return "idle"

    @staticmethod
    def _pick_word(state):
        return {"aim": "aim", "approach": "approach", "grab": "grab"}.get(state, "aim")

    async def face_lines(self):
        """FC lines: every decision of the robot, within 1/20 s, so the face on the screen reacts at once.
        FB = the ball the camera sees (the eyes follow it), FM FK FV = the song that is heard and its beats (beats.py),
        FS = only its speed: older firmware, or a song that is not examined yet. FP FY FZ FI = its show (shows.py)."""
        dancer = audio.beats.Dancer() if audio.beats else None
        runner = None
        sent = t_sent = t_ball = t_song = 0
        ball = song = None
        pages = 0
        while True:
            await asyncio.sleep(0.05)
            if self.link is None or (self.last_tel or {}).get("scr", 0) < 3:
                continue
            try:
                now = time.time()
                w = self.face_word(now)
                if w != sent or now - t_sent > 1.0:     # again every second: a lost line doesn't matter
                    sent, t_sent = w, now
                    self.link.send_line("FC " + w)
                if now - t_ball > 0.12:
                    t_ball = now
                    b = None
                    if self.vision and (not self.liner.active() or self.collector.active()):
                        targets = self.vision.targets()[0]
                        near = next((t for t in targets if t["id"] == self.collector.locked), targets[0] if targets else None)
                        if near:
                            b = (round(near["x"] * 100), -1 if near["dist"] is None else round(near["dist"] / 10))
                    if b or b != ball:
                        self.link.send_line("FB %d %d" % b if b else "FB -1")
                    ball = b
                if len(self.clients) > pages:
                    self.link.send_line("FH")
                pages = len(self.clients)
                # ---- the song: not in a run, while a ball is picked up or while a colour is measured under the LED light
                if dancer and self.audio:
                    busy = self.liner.active() or self.collector.active() or self.green_busy
                    h = self.audio.heard() if not busy and self.last_tel.get("scr", 0) >= 6 else None
                    show = self.song_show(h)
                    if show and runner is None:
                        import shows
                        runner = shows.Runner()
                    if runner:
                        runner.sharp = self.last_tel["scr"] >= 8
                    if runner and (show or runner.on):      # a song with its own show: scenes, lyrics, video
                        ls, later = runner.lines(time.monotonic(), h[1], h[2], h[3], self.audio.cfg["leds"], h[4], show) if show else (runner.stop(), [])
                        for l in later:
                            self.link.send_later(l)
                        dancer.on = runner.on
                        if busy:
                            self.link.drop_later()
                    else:
                        ls = dancer.lines(time.monotonic(), h[1], h[2], h[3], self.audio.cfg["leds"], h[4]) if h and h[2] else dancer.stop()
                    for l in ls:
                        (self.link.send_later if l.startswith("FZ ") else self.link.send_line)(l)
                    if dancer.on:
                        continue
                if self.audio and now - t_song > 1.0:
                    t_song = now
                    n = self.audio.info()["now"]
                    n = n if n and not n["paused"] else None
                    if n:
                        bpm = n["bpm"] or 116
                        beat = 60 / bpm
                        self.link.send_line("FS %d %d" % (round(bpm), round((beat - (n["pos"] - n["off"]) % beat) * 1000)))
                    elif song:
                        self.link.send_line("FS 0")
                    song = n
            except Exception as e:
                log.warning("face: %s", e)

    async def face_push(self):
        """What the face sees and says, for the page (Workshop -> The robot's face)."""
        while True:
            await asyncio.sleep(0.5)
            if self.clients and self.eyes:
                self.push(self.eyes.info())

    def face_op(self, op, req):
        e = self.eyes
        if e is None:
            return False, "see.py or OpenCV is missing on the Pi"
        if op == "face":                                  # a win or a loss in the casino on the page
            return e.play(str(req.get("k", "")))
        if op == "face_say":
            return e.say(str(req.get("text", ""))[:300], req.get("look"))
        if op == "face_mood":
            return e.mood(str(req.get("look", "")))
        if op == "face_act":                              # bench press, ping pong ...
            return e.act(str(req.get("act", "")))
        if op == "face_set":
            e.set(req.get("params") or {})
            self.save_config()
            self.push(e.info())
            return True, ""
        return False, f"unknown op {op}"

    async def net_status(self):
        """NET line for the robot's screen every 5 s: the Pi's addresses, so the page can be found
        (dashboard + System page). "NET wifi 192.168.1.50 MyWiFi eth 192.168.137.50 -"."""
        while True:
            try:
                if self.link is not None:
                    addrs = self.addrs = await net_addresses()
                    line = " ".join(f"{k} {ip} {name}" for k, ip, name in addrs[:3])
                    self.link.send_line("NET " + (line or "none"))
            except Exception as e:
                log.warning("net status: %s", e)
            await asyncio.sleep(5)

    async def pi_status(self):
        """CPU, temperature, memory... of the Raspberry Pi for the page, once a second."""
        st, volt, n = PiStats(), None, 0
        st.read()
        while True:
            await asyncio.sleep(1.0)
            try:
                if n % 5 == 0:                       # 0x1 = 5 V too low right now, 0x4 = slowed down
                    v = (await _cmd("vcgencmd", "get_throttled")).strip().partition("=")[2]
                    volt = int(v, 16) if v.startswith("0x") else None
                n += 1
                self.pi = {**st.read(), "throttled": volt, "net": self.addrs}
                self.push({"type": "pi", "data": self.pi})
                if self.screen_v2():
                    p = self.pi
                    self.link.send_line("PI %d %d %d %d %d %d" % (
                        -1 if p["cpu"] is None else p["cpu"], round((p["temp"] or 0) * 10), p["mem"], p["mem_tot"],
                        -1 if p["fan"] is None else p["fan"], -1 if volt is None else volt & 1))
            except Exception as e:
                log.warning("pi status: %s", e)

    async def vision_push(self):
        while True:
            await asyncio.sleep(0.12)
            if not self.clients:
                continue
            targets = self.vision.targets()[0] if self.vision else []
            msg = {"type": "vision", "cam": self.cam_state(), "targets": targets,
                   "collect": self.collector.info(), "line": self.liner.info()}
            if self.world:
                msg["sim"] = {"carried": self.world.carried, "balls": len(self.world.balls)}
            self.push(msg)

    # ---- http
    async def index(self, request):
        """The page (never cached: after update_pi a normal reload shows the new one)."""
        return web.FileResponse(HERE / "static" / "index.html", headers=NO_CACHE)

    async def logs(self, request):
        """Run logs: /logs = list, /logs/line_<date>.csv = a run's trace, /logs/line_<date>/<pic>.jpg,
        /logs/line_<date>/play = watch the recording (rec.mjpg, see record.py)."""
        import html as _h
        import re as _re
        d = HERE / "logs"
        name = request.match_info.get("name", "")
        pic = request.match_info.get("pic", "")
        if name and not pic and _re.fullmatch(r"line_\d{8}_\d{6}\.csv", name) and (d / name).is_file():
            return web.FileResponse(d / name, headers={"Content-Type": "text/csv; charset=utf-8"})
        if name and not pic and _re.fullmatch(r"servo_(runs|\d{8}_\d{6})\.csv", name) and (d / name).is_file():
            return web.FileResponse(d / name, headers={"Content-Type": "text/csv; charset=utf-8", **NO_CACHE})
        if name and pic and _re.fullmatch(r"line_\d{8}_\d{6}", name) and _re.fullmatch(r"[\w.-]+\.jpg", pic) \
                and (d / name / pic).is_file():
            return web.FileResponse(d / name / pic)
        if name and _re.fullmatch(r"line_\d{8}_\d{6}", name):
            if pic in ("rec.mjpg", "settings.json") and (d / name / pic).is_file():
                return web.FileResponse(d / name / pic, headers={
                    "Content-Type": "application/json" if pic.endswith("json") else "application/octet-stream"})
            if pic == "play":
                import record
                return web.Response(text=record.PLAYER, content_type="text/html", headers=NO_CACHE)
        if name:
            raise web.HTTPNotFound()
        amp = lambda x: f"{int(x) / 1000:.2f} A" if x.isdigit() else "--"
        runs = sorted(d.glob("line_*.csv"), reverse=True)[:100] if d.is_dir() else []
        rows = []
        for f in runs:
            stem = f.stem
            pics = sorted((d / stem).glob("*.jpg")) if (d / stem).is_dir() else []
            links = " ".join(f'<a href="/logs/{stem}/{_h.escape(p.name)}">{_h.escape(p.stem)}</a>' for p in pics)
            rec = d / stem / "rec.mjpg"
            if rec.is_file():
                links = f'<a href="/logs/{stem}/play"><b>watch the run</b> ({rec.stat().st_size / 1e6:.0f} MB)</a> ' + links
            rows.append(f'<tr><td><a href="/logs/{f.name}">{f.name}</a></td><td>{f.stat().st_size // 1024} KB</td>'
                        f'<td>{links}</td></tr>')
        page = ("<!DOCTYPE html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
                "<title>HTFMORT run logs</title><style>@font-face{font-family:CP;font-weight:600;src:url(/game/chakra-petch-latin-600-normal.woff2)}"
                "body{font:600 15px CP,system-ui;margin:16px;background:#12060a;color:#f3e9e2}"
                "a{color:#3fe6d4}td{padding:6px 10px;border-bottom:1px solid #4a1a24;vertical-align:top}</style>"
                "<h2>Run logs (newest first)</h2><table>" + "".join(rows) + "</table>"
                "<h2 id=servo>Servo current (one log from ARM to disarm)</h2><table>"
                "<tr><td>log</td><td>length</td><td>highest for 1 s</td><td>highest peak</td><td>limit</td><td>protection</td></tr>"
                + "".join(f'<tr><td><a href="/logs/{_h.escape(f)}">{_h.escape(f)}</a></td><td>{_h.escape(s)} s</td><td>{amp(a)}</td><td>{amp(b)}</td>'
                          f'<td>{amp(c)}</td><td>{_h.escape({"no": "did not fire"}.get(e, e))}</td></tr>' for f, s, a, b, c, e in self.servo_log.runs())
                + "</table>")
        return web.Response(text=page, content_type="text/html")

    async def game_file(self, request):
        """Style, script, fonts, 3D robot of the page (checked for a newer version at every load)."""
        name = pathlib.Path(request.match_info["name"]).name
        f = HERE / "static" / "game" / name
        if not f.is_file():
            raise web.HTTPNotFound()
        return web.FileResponse(f, headers={"Cache-Control": "no-cache"})

    async def guide(self, request):
        """The interactive settings guide; opened from here it can send settings to the robot."""
        return web.FileResponse(HERE / "static" / "guide.html", headers=NO_CACHE)

    async def config(self, request):
        return web.json_response(self.cfg)

    async def mjpeg(self, request):
        if not self.vision:
            raise web.HTTPServiceUnavailable(text=self.cam_state()["status"])
        view = request.query.get("view", "overlay")
        show_all = request.query.get("all", "0") == "1"
        q = int(self.cfg["camera"]["jpeg_quality"])
        period = 1.0 / max(1, self.cfg["camera"]["stream_fps"])
        resp = web.StreamResponse(headers={"Content-Type": "multipart/x-mixed-replace; boundary=frame",
                                           "Cache-Control": "no-cache, private", "Pragma": "no-cache"})
        await resp.prepare(request)
        loop = asyncio.get_running_loop()
        last_seq, last_t = -1, 0.0
        try:
            while True:
                s = self.vision.snapshot()
                seq = s["seq"] if s else 0
                if (seq == last_seq and s is not None) or time.time() - last_t < period:
                    await asyncio.sleep(0.015)
                    continue
                last_seq, last_t = seq, time.time()
                jpg = await loop.run_in_executor(None, self.vision.render, view, show_all, q)
                await resp.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                 + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n")
                if s is None:
                    await asyncio.sleep(0.5)
        except (ConnectionResetError, asyncio.CancelledError, RuntimeError):
            pass
        return resp

    async def snapshot(self):
        import cv2
        s = self.vision.snapshot() if self.vision else None
        if s is None:
            return False, "no camera frame"
        self.snap_dir.mkdir(exist_ok=True)
        stem = time.strftime("%Y%m%d_%H%M%S")
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, cv2.imwrite, str(self.snap_dir / f"{stem}_raw.jpg"), s["bgr"])
        await loop.run_in_executor(None, cv2.imwrite, str(self.snap_dir / f"{stem}_depth.png"), s["depth"])
        jpg = await loop.run_in_executor(None, self.vision.render, "overlay", True, 90)
        (self.snap_dir / f"{stem}_overlay.jpg").write_bytes(jpg)
        return True, f"/snapshots/{stem}_overlay.jpg"

    # ---- Record: raw + depth frames and what the detector made of them, to improve it offline
    REC_FPS = 4
    REC_MAX_S = 60

    async def record(self, on):
        if not on:
            if self.rec_task and not self.rec_task.done():
                self.rec_task.cancel()
                try:
                    await self.rec_task
                except asyncio.CancelledError:
                    pass
            r = self.rec or {}
            return True, f"{r.get('n', 0)} frames in snapshots/{r.get('dir', '?')}"
        if self.rec_task and not self.rec_task.done():
            return False, "already recording"
        if self.vision is None or self.vision.snapshot() is None:
            return False, "no camera frame"
        free = shutil.disk_usage(str(HERE)).free
        if free < 1_000_000_000:
            return False, f"only {free // 1_000_000} MB free on the Pi"
        stem = time.strftime("rec_%Y%m%d_%H%M%S")
        d = self.snap_dir / stem
        d.mkdir(parents=True, exist_ok=True)
        s = self.vision.snapshot()
        meta = {"K": [float(x) for x in s["K"]] if s.get("K") is not None else None,
                "size": list(s["bgr"].shape[1::-1]), "camera": self.cfg.get("camera"),
                "detector": getattr(self.vision.det, "p", None),
                "pickup": self.cfg.get("collect", {}).get("pickup"), "fps": self.REC_FPS}
        (d / "meta.json").write_text(json.dumps(meta, indent=1, default=_jsonable))
        self.rec = {"dir": stem, "n": 0, "t0": time.time()}
        self.rec_task = asyncio.ensure_future(self._rec_loop(d))
        return True, f"recording to snapshots/{stem} (max {self.REC_MAX_S} s)"

    async def _rec_loop(self, d):
        import cv2
        loop = asyncio.get_running_loop()
        last = None
        log_f = open(d / "frames.jsonl", "a")
        try:
            while time.time() - self.rec["t0"] < self.REC_MAX_S:
                s = self.vision.snapshot()
                if s is not None and s["seq"] != last:
                    last = s["seq"]
                    i = self.rec["n"]
                    await loop.run_in_executor(None, cv2.imwrite, str(d / f"{i:04d}_raw.jpg"), s["bgr"],
                                               [cv2.IMWRITE_JPEG_QUALITY, 92])
                    if s.get("depth") is not None:
                        await loop.run_in_executor(None, cv2.imwrite, str(d / f"{i:04d}_depth.png"), s["depth"])
                    co = self.collector
                    row = {"i": i, "t": round(s["t"], 3), "seq": s["seq"],
                           "cands": s.get("cands"), "tracks": list((s.get("tracks") or {}).values()),
                           "floor": getattr(self.vision.det, "floor_info", None),
                           "collect": {"state": co.state, "msg": co.msg, "locked": co.locked, "err": co.err},
                           "drive": (self.last_tel or {}).get("out")}
                    log_f.write(json.dumps(row, default=_jsonable) + "\n")
                    self.rec["n"] = i + 1
                await asyncio.sleep(1 / self.REC_FPS)
        finally:
            log_f.close()
            log.info("record: %d frames in %s", self.rec["n"], d)

    # ---- Calibration page. Every calibration keeps the values it replaced (config "calib"), for Undo.
    CAL_KEYS = {"camera": ("pitch_deg", "roll_deg", "yaw_deg", "cam_x_mm", "cam_h_mm"),
                "black": ("black_ratio", "black_max_v"), "green": ("green_h", "green_s", "green_v"),
                "red": ("red_h", "red_s", "red_v"), "silver": ("silver_s", "silver_hi"), "way": ("enc_mm",)}

    def _cal_save(self, what, res, how=""):
        """Take the measured values over, remember when, how and what was there before."""
        c = self.cfg["line"]
        keys = self.CAL_KEYS[what]
        old = {k: copy.deepcopy(c[k]) for k in keys if k in c}
        c.update({k: copy.deepcopy(res[k]) for k in keys if k in res})
        self.cfg.setdefault("calib", {})[what] = {"t": round(time.time()), "how": how, "old": old,
                                                  "now": {k: copy.deepcopy(c[k]) for k in keys if k in c}}
        if self.vision:
            self.vision.line.set_cfg(c)
        self.save_config()
        log.info("calibrated %s %s: %s -> %s", what, how, old, self.cfg["calib"][what]["now"])
        return True, json.dumps({**res, "old": old})

    def cal_undo(self, what):
        """Back to the values from before the last calibration. Pressed again: forward again."""
        k = self.cfg.get("calib", {}).get(what)
        if self.liner.active():
            return False, "stop the run first"
        if not k or not k.get("old"):
            return False, "nothing to undo"
        c = self.cfg["line"]
        now = {q: copy.deepcopy(c[q]) for q in k["old"] if q in c}
        c.update(copy.deepcopy(k["old"]))
        k.update(old=now, now=copy.deepcopy(k["old"]), undone=not k.get("undone"))
        if self.vision:
            self.vision.line.set_cfg(c)
        self.save_config()
        return True, json.dumps(k["now"])

    async def calibrate(self, req):
        """{"what": camera | tilt | black | green | red | silver}, or {"what": "way", "counts": n, "mm": mm}."""
        what = req.get("what")
        if self.liner.active():
            return False, "stop the run first"
        if what == "way":
            try:
                n, mm = abs(int(req.get("counts"))), float(req.get("mm"))
            except (TypeError, ValueError):
                return False, "type how many mm it drove"
            if not 200 <= mm <= 5000:
                return False, "drive between 200 and 5000 mm (1000 is good)"
            k = mm / n if n else 0
            if not 0.04 <= k <= 0.18:
                return False, f"{n} counts for {mm:.0f} mm can't be right (about {mm / 0.0859:.0f} expected): press Start here, drive, then save"
            return self._cal_save("way", {"enc_mm": round(k, 5), "counts": n, "mm": mm, "warn": []})
        if what == "camera":
            return await self.line_calibrate(req.get("line_w_mm"))
        if what not in ("tilt", "black", "green", "red", "silver"):
            return False, f"unknown calibration {what}"
        if not self.vision:
            return False, "no camera"
        if self.green_busy:
            return False, "a calibration is still running"
        if what == "tilt":
            return await self._cal_shot("camera", "calibrate_floor", "tilt", depth=True)
        return await self._cal_colour(what)

    async def _cal_shot(self, what, fn, how="", depth=False):
        s = self.vision.snapshot()
        if s is None or s.get("K") is None:
            return False, "no camera frame"
        lv = self.vision.line
        lv.set_cfg(self.cfg["line"])
        ok, why, res = await asyncio.get_running_loop().run_in_executor(None, getattr(lv, fn), s["depth" if depth else "bgr"], s["K"])
        return self._cal_save(what, res, how) if ok else (False, why)

    async def line_calibrate(self, line_w_mm=None):
        """Robot centred on a straight line, pointing along it: measure the camera angles."""
        if not self.vision:
            return False, "no camera"
        if self.liner.active():
            return False, "stop the run first"
        pose = self.cfg["poses"].get("cam_line")
        if pose and pose.get("taught"):
            try:
                await self.collector.pose("cam_line", wait=True)
            except collect.Failed as e:
                return False, str(e)
            await asyncio.sleep(0.5)
        s = self.vision.snapshot()
        if s is None or s.get("K") is None:
            return False, "no camera frame"
        loop = asyncio.get_running_loop()
        lv = self.vision.line
        lv.set_cfg(self.cfg["line"])
        ok, why, res = await loop.run_in_executor(None, lv.calibrate_straight, s["bgr"], s["K"],
                                                  float(line_w_mm) if line_w_mm else None, s.get("depth"),
                                                  bool(self.cfg["line"].get("cal_straight", True)))
        return self._cal_save("camera", res, "line") if ok else (False, why)

    async def _cal_colour(self, what):
        """A colour in view (black, green, red, silver): set its limits from its own colour and the floor's.
        With Lights on, the LED strip is switched to the run light while measuring."""
        c = self.cfg["line"]
        saved = None
        self.green_busy = True                              # the LEDs don't dance now
        try:
            if c.get("lights") and self.link:
                saved = dict((self.last_tel or {}).get("led") or {})
                r, g, b = (int(x) for x in c.get("light_rgb", [255, 255, 255]))
                for cmd in (f"LED {r} {g} {b}", "LEDMODE solid", f"LEDBRI {int(c.get('light_bri', 160))}"):
                    await self.link.request(cmd, retries=0)
                await asyncio.sleep(0.8)                    # the camera's exposure settles
            return await self._cal_shot(what, "calibrate_" + what)
        finally:
            self.green_busy = False
            if saved is not None:
                col = str(saved.get("c", "ffffff"))
                try:
                    await self.link.request(f"LED {int(col[0:2], 16)} {int(col[2:4], 16)} {int(col[4:6], 16)}", retries=0)
                except ValueError:
                    pass
                await self.link.request(f"LEDMODE {saved.get('m', 'off')}", retries=0)
                if "b" in saved:
                    await self.link.request(f"LEDBRI {int(saved['b'])}", retries=0)

    async def snap_file(self, request):
        name = pathlib.Path(request.match_info["name"]).name
        f = self.snap_dir / name
        if not f.is_file():
            raise web.HTTPNotFound()
        return web.FileResponse(f)

    # ---- page operations (everything that is not an STM32 command)
    async def op(self, req):
        op = req.get("op")
        c = self.cfg
        if op == "dance":
            return await self.dance.set(req.get("tracks"), req.get("arm"))
        if op == "jackpot_song":                          # "" = Tetris, or the funeral march for "which": "lose"
            if req.get("video") and str(req.get("song")) not in await self.films():
                return False, "that song has no video"
            return self.set_jackpot(str(req.get("song") or ""), "lose" if req.get("which") == "lose" else "win", bool(req.get("video")))
        if op == "jackpot_lose":                          # lost on the page's slot machine
            return await self.jackpot_play("lose")
        if op == "dance_alive":
            self.dance.alive = time.monotonic()
            return True, ""
        if op == "dance_set":
            ok = self.dance.tune(req.get("params") or {})
            if ok[0] and not req.get("live"):
                self.save_config()
            return ok
        if str(op).startswith("audio_"):
            return await self.audio_op(op, req)
        if op == "face" or str(op).startswith("face_"):
            return self.face_op(op, req)
        if op == "lock":
            if not self.vision:
                return False, "no camera"
            if self.liner.active():
                return False, "a line run is going: stop it first"
            tid = req.get("target")
            if tid is None and req.get("at"):
                ax, ay = req["at"]
                targets, _ = self.vision.targets()
                best = min(targets, key=lambda t: (t["x"] - ax) ** 2 + (t["y"] - ay) ** 2, default=None)
                if best is None or ((best["x"] - ax) ** 2 + (best["y"] - ay) ** 2) ** 0.5 > 0.12:
                    return False, "no ball there"
                tid = best["id"]
            return await self.collector.start(int(tid), req.get("mode", "collect"))
        if op in ("abort", "unlock"):
            await self.collector.abort("stopped from the page")
            return True, ""
        if op == "grab_test":
            return await self.collector.grab_only()
        if op == "vision_set":
            for k, v in (req.get("params") or {}).items():
                if k in c["vision"]:
                    c["vision"][k] = v
            if self.vision:
                self.vision.set_params(c["vision"])
                c["vision"] = dict(self.vision.det.p)
            return True, ""
        if op == "ignore_add":
            if not self.vision:
                return False, "no camera"
            t = next((x for x in self.vision.targets()[0] if x["id"] == req.get("target")), None)
            if t is None:
                return False, "target not visible"
            w, h = self.cam.w, self.cam.h
            rx, ry = 1.5 * t["r"] / w, 1.5 * t["r"] / h
            zone = [round(max(0, t["x"] - rx), 3), round(max(0, t["y"] - ry), 3),
                    round(min(1, t["x"] + rx), 3), round(min(1, t["y"] + ry), 3)]
            c["vision"].setdefault("ignore", []).append(zone)
            self.vision.set_params(c["vision"])
            self.save_config()
            return True, f"ignoring {zone}"
        if op == "ignore_clear":
            c["vision"]["ignore"] = []
            if self.vision:
                self.vision.set_params(c["vision"])
            self.save_config()
            return True, ""
        if op == "vision_reset":
            keep = c["vision"].get("ignore", [])
            c["vision"] = vision_defaults()
            c["vision"]["ignore"] = keep
            if self.vision:
                self.vision.set_params(c["vision"])
            self.save_config()
            return True, ""
        if op == "save":
            self.save_config()
            return True, ""
        if op == "ui_set":
            # page sliders that should start from their last value next time (saved when released)
            allowed = {("drive", "max_pct"): (10, 100), ("drive", "turn_pct"): (30, 100), ("piston", "pct"): (20, 100)}
            for (sec, key), (lo, hi) in allowed.items():
                v = (req.get(sec) or {}).get(key)
                if isinstance(v, (int, float)):
                    c.setdefault(sec, {})[key] = max(lo, min(hi, int(v)))
            self.save_config()
            return True, ""
        if op == "servo_ch":
            return await self.set_channels(req.get("ch") or {})
        if op == "pose_go":
            if self.collector.active():
                return False, "busy"
            try:
                await self.collector.pose(req["name"], wait=False)
            except collect.Failed as e:
                return False, str(e)
            return True, ""
        if op == "pose_save":
            name = req["name"]
            pose = c["poses"].get(name)
            if pose is None:
                return False, "unknown pose"
            sv = (self.last_tel or {}).get("sv")
            if not sv:
                return False, "no telemetry from the STM32"
            vals = {}
            for sid in pose["servos"]:
                ch = self.servo_ch(sid)
                if ch is None:
                    return False, f"no servo '{sid}'"
                if sv[ch] < 0:
                    return False, f"{sid} (CH{ch}) is relaxed: move it with its slider first"
                vals[sid] = sv[ch]
            pose["servos"] = vals
            pose["taught"] = True
            self.save_config()
            return True, json.dumps(vals)
        if op == "teach_pickup":
            if not self.vision:
                return False, "no camera"
            targets, _ = self.vision.targets()
            if self.collector.locked is not None:
                targets = [t for t in targets if t["id"] == self.collector.locked] or targets
            if not targets:
                return False, "no ball detected"
            if len(targets) > 1:
                return False, f"{len(targets)} balls visible: leave only the one at the claw"
            t = targets[0]
            c["collect"]["pickup"] = {"u": t["x"], "v": t["y"], "dist_mm": t["dist"] if t["depth"] else None,
                                      "diam_mm": t["diam"]}
            self.save_config()
            return True, json.dumps(c["collect"]["pickup"])
        if op == "clear_pickup":
            c["collect"]["pickup"] = None
            self.save_config()
            return True, ""
        if op == "collect_set":
            for k, v in (req.get("params") or {}).items():
                if k in collect.DEFAULTS and k not in ("pickup", "sequence"):
                    c["collect"][k] = type(collect.DEFAULTS[k])(v)
            self.save_config()
            return True, ""
        if op == "seq_save":
            seq = req.get("sequence")
            ok_keys = {"pose", "piston", "ms", "drive", "wait"}
            if not isinstance(seq, list) or not all(isinstance(x, dict) and x and set(x) <= ok_keys for x in seq):
                return False, "sequence must be a list of steps: pose / piston+ms / drive+ms / wait"
            for x in seq:
                if "pose" in x and x["pose"] not in c["poses"]:
                    return False, f"unknown pose '{x['pose']}'"
            c["collect"]["sequence"] = seq
            self.save_config()
            return True, ""
        if op == "snapshot":
            return await self.snapshot()
        if op == "record":
            return await self.record(bool(req.get("on")))
        if op == "run_start":
            return await self.liner.start("page", req.get("mode", "line"))
        if op == "run_stop":
            await self.liner.stop("STOP on the page")
            return True, ""
        if op == "line_set":
            for k, v in (req.get("params") or {}).items():
                if k not in line.DEFAULTS:
                    continue
                ref = line.DEFAULTS[k]
                try:
                    if isinstance(ref, bool):
                        v = bool(v)
                    elif isinstance(ref, (int, float)):
                        v = type(ref)(float(v))
                    elif isinstance(ref, str):
                        v = str(v)
                    else:
                        continue                  # lists: only from config.json
                except (TypeError, ValueError):
                    return False, f"bad value for {k}"
                c["line"][k] = v
            if self.vision:
                self.vision.line.set_cfg(c["line"])
            self.save_config()
            return True, ""
        if op == "line_defaults":
            keep = {k: c["line"][k] for k in ("cam_x_mm", "cam_y_mm", "cam_h_mm", "pitch_deg", "roll_deg",
                                              "yaw_deg", "map_y0_mm", "map_y1_mm", "mask_y_mm", "front_mm",
                                              "enc_mm", "cal_straight")
                    if k in c["line"]}
            c["line"] = copy.deepcopy(line.DEFAULTS)
            c["line"].update(keep)
            if self.vision:
                self.vision.line.set_cfg(c["line"])
            self.save_config()
            return True, "driving / colour settings back to default (camera position kept)"
        if op == "line_preview":
            self.liner.set_preview(bool(req.get("on")))
            return True, ""
        if op == "line_calibrate":
            return await self.line_calibrate(req.get("line_w_mm"))
        if op == "green_calibrate":
            return await self.calibrate({"what": "green"})
        if op == "calibrate":
            return await self.calibrate(req)
        if op == "cal_undo":
            return self.cal_undo(req.get("what"))
        if op == "sim_reset" and self.world:
            await self.liner.stop("world reset")
            await self.collector.abort("world reset")
            self.world.reset(req.get("scenario", "spread"))
            return True, ""
        return False, f"unknown op {op}"

    # ---- SHUTDOWN typed in the page's console: switches the Raspberry Pi off (the STM32 never gets this word)
    async def shutdown(self):
        """Everything that moves stops first. The servos keep their power: nobody may be holding the arm."""
        log.info("SHUTDOWN from the page")

        async def quiet():
            self.dance.off("the Raspberry Pi switches off", quiet=True)
            await self.liner.stop("the Raspberry Pi switches off")
            await self.collector.abort("the Raspberry Pi switches off")
            if self.rec_task and not self.rec_task.done():
                await self.record(False)
            await self.link.request("STOP")
        try:
            await asyncio.wait_for(quiet(), 3.5)          # whatever hangs: the Pi goes off anyway
        except Exception as e:
            log.warning("SHUTDOWN: stopping first did not work: %r", e)
        if self.args.sim:
            return True, "simulator: nothing is switched off"
        asyncio.ensure_future(self._power_off())
        armed = any((self.last_tel or {}).get("rl") or []) and time.time() - self.last_tel_time < 2
        return True, ("The Raspberry Pi switches off. Cut the battery when its light is steady red."
                      + (" Still armed: hold the arm then, it goes loose." if armed else ""))

    async def _power_off(self):
        await asyncio.sleep(0.5)                          # the page gets its answer first
        why = ""
        try:
            p = await asyncio.create_subprocess_exec("sudo", "-n", "/usr/bin/systemctl", "poweroff",
                                                     stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
            _, err = await p.communicate()
            if p.returncode:
                why = err.decode(errors="replace").strip() or f"code {p.returncode}"
        except OSError as e:
            why = str(e)
        if why:
            log.error("SHUTDOWN failed: %s", why)
            self.push({"type": "log", "text": f"ERR SHUTDOWN: the Raspberry Pi is still ON, don't cut the battery ({why})"})

    async def ws(self, request):
        ws = web.WebSocketResponse(heartbeat=5)
        await ws.prepare(request)
        self.clients.add(ws)
        await ws.send_str(json.dumps({"type": "hello", "config": self.cfg, "sim": self.args.sim,
                                      "tel": self.last_tel, "info": self.info, "cam": self.cam_state(),
                                      "sv_last": self.sv_last, "pi": self.pi, "dance": self.dance.info(),
                                      "audio": self.audio.info() if self.audio else None}))
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                try:
                    req = json.loads(msg.data)
                except ValueError:
                    continue
                if req.get("op"):
                    try:
                        ok, data = await self.op(req)
                    except Exception as e:
                        log.exception("op %s failed", req.get("op"))
                        ok, data = False, f"error: {e}"
                    await ws.send_str(json.dumps({"type": "reply", "id": req.get("id"), "op": req["op"],
                                                  "ok": bool(ok), "data": data}))
                    continue
                cmd = str(req.get("cmd", "")).replace("\n", " ").replace("\r", " ").strip()[:120]
                if not cmd:
                    continue
                word = cmd.split(" ")[0].upper()
                if cmd.upper() == "SHUTDOWN":                            # the Pi itself, not the STM32
                    ok, data = await self.shutdown()
                    await ws.send_str(json.dumps({"type": "reply", "id": req.get("id"), "cmd": cmd,
                                                  "ok": bool(ok), "data": data}))
                    continue
                if word == "ESTOP":
                    stop = asyncio.ensure_future(self.link.estop())      # first, then the rest
                    self.dance.off("STOP", quiet=True)
                    await asyncio.sleep(0)
                    await self.liner.stop("STOP pressed")
                    await self.collector.abort("STOP pressed")
                    ok, data = await stop
                    await ws.send_str(json.dumps({"type": "reply", "id": req.get("id"), "ok": bool(ok), "data": data}))
                    continue
                if word in ("DRIVE", "PISTON", "MOTOR", "STOP", "ARM", "RELAY", "TURN", "JACKPOT", "PARTY", "SERVO", "SERVOUS", "RELAX", "IMUZERO"):
                    self.dance.off("moved by hand", quiet=True)
                if word in ("DRIVE", "PISTON", "MOTOR", "STOP", "ARM") and self.collector.active():
                    await self.collector.abort("manual control took over")
                if word in ("DRIVE", "STOP", "ARM", "TURN", "JACKPOT") and self.liner.active():
                    await self.liner.stop("manual control from the page took over")
                ok, data = await self.link.request(cmd)
                await ws.send_str(json.dumps({"type": "reply", "id": req.get("id"), "cmd": cmd,
                                              "ok": bool(ok), "data": data}))
        except ConnectionError:                                 # closed while an answer was on its way
            pass
        finally:
            self.clients.discard(ws)
            if not self.clients and not self.liner.active():   # last page closed: stop moving
                self.dance.off("the page is gone")
                await self.collector.abort("page closed")       # (a competition run goes on)
                await self.link.request("STOP")
        return ws


def main():
    ap = argparse.ArgumentParser(description="HTFMORT hardware test panel")
    ap.add_argument("--port", default="/dev/ttyAMA0", help="serial port to the STM32")
    ap.add_argument("--baud", type=int, default=921600)
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--http", type=int, default=8080, help="web page port")
    ap.add_argument("--sim", action="store_true", help="fake STM32 + simulated camera (no hardware)")
    ap.add_argument("--no-camera", action="store_true", help="don't start the OAK-D Lite")
    ap.add_argument("--sim-spin-min", type=float, default=0.0, help=argparse.SUPPRESS)
    ap.add_argument("--fake-camera", action="store_true", help="simulated camera with the real STM32 (testing)")
    ap.add_argument("--config", default=str(HERE / "config.json"))
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

    panel = Panel(args)
    app = web.Application()
    app.router.add_get("/", panel.index)
    app.router.add_get("/guide", panel.guide)
    app.router.add_get("/game/{name}", panel.game_file)
    app.router.add_get("/logs", panel.logs)
    app.router.add_get("/logs/{name}", panel.logs)
    app.router.add_get("/logs/{name}/{pic}", panel.logs)
    app.router.add_get("/config.json", panel.config)
    app.router.add_get("/ws", panel.ws)
    app.router.add_get("/cam.mjpg", panel.mjpeg)
    app.router.add_get("/snapshots/{name}", panel.snap_file)
    app.router.add_get("/music/{name}", panel.music_get)
    app.router.add_post("/music/{name}", panel.music_put)
    app.router.add_get("/shows", panel.show_http)
    for path in ("/show/{name}", "/show/{name}/{what}"):
        app.router.add_get(path, panel.show_http)
        app.router.add_post(path, panel.show_http)
    app.on_startup.append(panel.start_link)
    app.on_cleanup.append(panel.stop_camera)
    print(f"Open http://<this-pi-ip>:{args.http}   (Ctrl+C to quit)")
    web.run_app(app, host=args.host, port=args.http, print=None)


if __name__ == "__main__":
    main()
