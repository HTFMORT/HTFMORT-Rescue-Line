"""Starts the robot's web server with a simulated robot and checks that it is alive.

    python tests/smoke_test.py

Needs: aiohttp, pyserial, numpy, opencv-python-headless. No robot, no camera, no browser.
"""
import asyncio
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

import aiohttp

ROOT = pathlib.Path(__file__).resolve().parent.parent
PORT = 8099
PAGES = ["/", "/guide", "/game/app.js", "/game/game.css", "/game/robot.bin", "/config.json"]


async def check(tmp):
    base = f"http://127.0.0.1:{PORT}"
    async with aiohttp.ClientSession() as http:
        for _ in range(120):                       # wait until the server answers
            try:
                async with http.get(base + "/") as r:
                    if r.status == 200:
                        break
            except aiohttp.ClientError:
                pass
            await asyncio.sleep(0.5)
        else:
            raise SystemExit("the server did not start")
        for page in PAGES:
            async with http.get(base + page) as r:
                body = await r.read()
                assert r.status == 200 and body, f"{page}: {r.status}"
                print(f"ok   {page:<18} {len(body):>9} bytes")
        async with http.ws_connect(base + "/ws") as ws:
            kinds = set()
            end = asyncio.get_running_loop().time() + 20
            while "tel" not in kinds and asyncio.get_running_loop().time() < end:
                msg = await ws.receive(timeout=20)
                if msg.type == aiohttp.WSMsgType.TEXT:
                    kinds.add(json.loads(msg.data).get("type"))
            assert "tel" in kinds, f"no telemetry, only {kinds}"
            print("ok   telemetry of the simulated STM32")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        pi = pathlib.Path(tmp) / "pi"              # a copy: the server writes its settings and logs next to itself
        shutil.copytree(ROOT / "pi", pi)
        shutil.copy(pi / "config.example.json", pi / "config.json")
        with open(pathlib.Path(tmp) / "server.log", "w+", encoding="utf-8") as log:
            srv = subprocess.Popen([sys.executable, "server.py", "--sim", "--http", str(PORT)], cwd=pi, stdout=log, stderr=log)
            try:
                asyncio.run(check(tmp))
                assert srv.poll() is None, "the server stopped"
            except BaseException:
                log.seek(0)
                print(log.read()[-4000:])
                raise
            finally:
                srv.terminate()
                srv.wait(10)
    print("all good")


if __name__ == "__main__":
    main()
