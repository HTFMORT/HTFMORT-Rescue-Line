import os, pty, tty, subprocess, time, glob
from playwright.sync_api import sync_playwright
m, s = pty.openpty(); tty.setraw(s); S = "/tmp/spk/st/"
env = {**os.environ, "PATH": "/tmp/spk/bin:" + os.environ["PATH"]}
srv = subprocess.Popen(["/tmp/piv/bin/python", "server.py", "--port", os.ttyname(s), "--fake-camera", "--http", "8097", "--config", "/tmp/spk/cfg.json"], cwd="/path/to/repo/pi", env=env, stdout=open("/tmp/spk/srv.log", "w"), stderr=subprocess.STDOUT)
try:
    time.sleep(5)
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"]); err = []
        for name, w, h in (("phone", 390, 844), ("laptop", 1366, 768)):
            open(S + "busy", "w").close()
            g = b.new_page(viewport={"width": w, "height": h}); g.on("pageerror", lambda e: err.append(str(e))); g.goto("http://127.0.0.1:8097/#music"); g.wait_for_timeout(2500)
            g.evaluate("openTab('music')"); g.wait_for_timeout(700)
            T = lambda: g.evaluate("[spState.textContent, spWhy.hidden ? '-' : spWhy.textContent]")
            print(name, "start:          ", T()); g.click("#spTest"); g.wait_for_timeout(1200); print(name, "busy, trying:   ", T()); g.wait_for_timeout(8000); print(name, "gave up:        ", T())
            g.locator("#spState").scroll_into_view_if_needed(); g.wait_for_timeout(300); g.screenshot(path=f"/tmp/spk/{name}_busy.png")
            os.unlink(S + "busy"); g.wait_for_timeout(5600); print(name, "found by itself:", T()); g.click("#spTest"); g.wait_for_timeout(2600); print(name, "test tone played:", T(), [round(os.path.getsize(f) / 176400, 1) for f in sorted(glob.glob(S + "out_*.raw"))[-1:]], "s"); g.screenshot(path=f"/tmp/spk/{name}_ok.png"); g.wait_for_timeout(2500); g.close()
        print("page errors:", err or "none"); b.close()
finally:
    srv.terminate(); time.sleep(1.5); srv.poll() is None and srv.kill()
