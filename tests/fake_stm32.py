# Fake STM32 on a pty: answers commands, asks for the camera preview, rebuilds the JPEGs.
import os, pty, sys, time, json, base64, io, threading, subprocess, re
from PIL import Image
master, slave = pty.openpty()
import tty; tty.setraw(slave)
name = os.ttyname(slave)
print("pty", name, flush=True)
srv = subprocess.Popen(["/tmp/piv/bin/python", "server.py", "--port", name, "--fake-camera", "--http", "8093",
                        "--config", "/tmp/cfg_test.json"], cwd="/path/to/repo/pi", stdout=open("/tmp/srv_test.log", "w"), stderr=subprocess.STDOUT)
buf = b""; frames = {}; got = []; vis = []; cmds = 0; t0 = time.time(); last_evt = 0
os.set_blocking(master, False)
def send(s): os.write(master, (s + "\n").encode())
while time.time() - t0 < 12:
    if time.time() - last_evt > 1.0 and time.time() - t0 > 3:
        last_evt = time.time(); send('EVT {"ui":"cam","on":1}')
    try:
        data = os.read(master, 65536)
    except BlockingIOError:
        time.sleep(0.005); continue
    buf += data
    while b"\n" in buf:
        line, buf = buf.split(b"\n", 1)
        t = line.decode(errors="replace")
        if t.startswith("IMG "):
            fid, idx, n, total, b64 = t[4:].split(" ", 4)
            fr = frames.setdefault(fid, [None] * int(n)); fr[int(idx)] = base64.b64decode(b64)
            if all(p is not None for p in fr):
                jpg = b"".join(fr)
                if len(jpg) == int(total):
                    im = Image.open(io.BytesIO(jpg)); got.append((im.size, len(jpg))); im.save("/tmp/preview_last.jpg")
                del frames[fid]
        elif t.startswith("VIS "):
            vis.append(t)
        elif t.startswith("@"):
            cmds += 1
            m = re.match(r"@(\d+) ([^*]*)", t)
            seq, cmd = m.group(1), m.group(2)
            if cmd.startswith("TELEM"):
                send(f"OK @{seq}")
            elif cmd.startswith("INFO"):
                send(f'OK @{seq} {{"fw":"x"}}')
            else:
                send(f"OK @{seq}")
srv.terminate()
print("commands answered:", cmds)
print("preview frames:", len(got), got[:3])
print("VIS lines:", len(vis), vis[:2])
