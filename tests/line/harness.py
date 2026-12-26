"""Run one competition course in the simulator, headless: python3 harness.py <course> [pitch] [cfg_pitch]"""
import asyncio
import json
import math
import shutil
import sys
import time
import types

sys.path.insert(0, "/path/to/repo/pi")
import cv2
import numpy as np

import server
import simfield


def seg_dist(p, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L))
    return math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)


def route_dist(p, route):
    return min(seg_dist(p, a, b) for poly in route for a, b in zip(poly[:-1], poly[1:]))


async def main(name, pitch, cfg_pitch, timeout, over):
    shutil.copy("/path/to/repo/pi/config.json", "/tmp/lt/config.json")
    args = types.SimpleNamespace(sim=True, no_camera=False, fake_camera=False, sim_spin_min=0.0,
                                 config="/tmp/lt/config.json", port=None, baud=0)
    p = server.Panel(args)
    await p.start_link({})
    for _ in range(50):
        if p.vision and p.vision.snapshot():
            break
        await asyncio.sleep(0.1)
    p.world.reset(name)
    servo = 90 + (pitch - 25)
    await p.link.request(f"SERVO 3 {servo}")
    p.cfg["poses"]["cam_line"] = {"servos": {"cam_tilt": servo}, "taught": True}
    p.cfg["line"]["pitch_deg"] = cfg_pitch
    p.cfg["line"].update(over)
    p.vision.line.set_cfg(p.cfg["line"])
    await asyncio.sleep(0.5)
    ok, why = await p.liner.start("test")
    print("start", ok, why)
    t0 = time.time()
    path = []
    last_state = None
    while time.time() - t0 < timeout:
        await asyncio.sleep(0.05)
        path.append((p.world.x * 1000, p.world.y * 1000, p.world.yaw))
        st = (p.liner.state, p.liner.msg)
        if st != last_state:
            print(f"{time.time() - t0:6.1f}s  {st[0]:12s} {st[1]}  pos=({path[-1][0]:.0f},{path[-1][1]:.0f})")
            last_state = st
        if not p.liner.active():
            break
    if p.liner.active():
        await p.liner.stop("timeout")
    f = p.world.field
    c = f.c
    d = [route_dist(q[:2], c.route) for q in path] if c.route else [0]
    end = path[-1]
    goal_d = math.hypot(end[0] - c.goal[0], end[1] - c.goal[1]) if c.goal else None
    res = {"course": name, "state": p.liner.state, "msg": p.liner.msg, "t": round(time.time() - t0, 1),
           "max_off": round(max(d)), "p95_off": round(float(np.percentile(d, 95))), "goal_d": goal_d and round(goal_d),
           "hits": f.hits, "counts": p.liner.counts, "speed_mm_s": p.liner.info()["speed_mm_s"]}
    print("RESULT", json.dumps(res))
    # top-down picture
    img = c.tex.copy()
    for a, b in zip(path[:-1], path[1:]):
        cv2.line(img, c.p(a[0], a[1]), c.p(b[0], b[1]), (255, 0, 255), 2)
    for bx, by, bw, bd, bh in c.boxes:
        cv2.rectangle(img, c.p(bx - bw / 2, by - bd / 2), c.p(bx + bw / 2, by + bd / 2), (0, 120, 200), 2)
    cv2.imwrite(f"/tmp/lt/run_{name}.jpg", cv2.resize(img, (img.shape[1] // 2, img.shape[0] // 2)))
    p.cam.stop()
    p.vision.running = False


if __name__ == "__main__":
    name = sys.argv[1]
    pitch = float(sys.argv[2]) if len(sys.argv) > 2 else 55
    cfgp = float(sys.argv[3]) if len(sys.argv) > 3 else pitch
    timeout = float(sys.argv[4]) if len(sys.argv) > 4 else 60
    over = json.loads(sys.argv[5]) if len(sys.argv) > 5 else {}
    import logging
    logging.basicConfig(level=logging.WARNING)
    asyncio.run(main(name, pitch, cfgp, timeout, over))
