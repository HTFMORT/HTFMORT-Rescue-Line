"""
Camera sources for the HTFMORT panel.

OakCamera  - the real OAK-D Lite: colour frames + stereo depth aligned to the
             colour camera (millimetres, 0 = unknown). Works with DepthAI v3
             (what install_camera.sh installs) and with DepthAI v2.
SimCamera  - a tiny 3D world for --sim: floor, a black line, balls and a flat
             printed disc, seen from a camera on the robot. The robot moves with
             the simulated tracks, so lock / approach / grab can be tried
             without hardware.

Both run in their own thread and keep only the newest frame.
"""
import logging
import math
import random
import threading
import time
from datetime import timedelta

import numpy as np

log = logging.getLogger("camera")


class CameraBase:
    def __init__(self, width, height, fps):
        self.w, self.h, self.fps = width, height, fps
        self.cond = threading.Condition()
        self.frame = None          # (bgr, depth_mm, t_host, seq)
        self.seq = 0
        self.status = "starting"
        self.ok = False
        self.info = {}              # api, version, fx, fy, cx, cy, ...
        self.K = None               # (fx, fy, cx, cy) for the frame size
        self.running = True
        self.fps_meas = 0.0
        self._fps_t = time.time()
        self._fps_n = 0

    def publish(self, bgr, depth):
        now = time.time()
        self._fps_n += 1
        if now - self._fps_t >= 1.0:
            self.fps_meas = self._fps_n / (now - self._fps_t)
            self._fps_t, self._fps_n = now, 0
        with self.cond:
            self.seq += 1
            self.frame = (bgr, depth, now, self.seq)
            self.cond.notify_all()

    def wait_frame(self, last_seq, timeout=1.0):
        with self.cond:
            self.cond.wait_for(lambda: self.frame is not None and self.frame[3] != last_seq, timeout)
            return self.frame

    def stop(self):
        self.running = False

    def start(self):
        threading.Thread(target=self._run, daemon=True, name=type(self).__name__).start()
        return self


# --------------------------------------------------------------------------
#  Real OAK-D Lite
# --------------------------------------------------------------------------
class OakCamera(CameraBase):
    def _run(self):
        try:
            import depthai as dai  # noqa: F401
        except ImportError:
            self.status = "depthai not installed (run install_camera.sh)"
            log.error(self.status)
            return
        while self.running:
            try:
                import depthai as dai
                major = int(dai.__version__.split(".")[0])
                self.info["api"] = f"DepthAI {dai.__version__}"
                if major >= 3:
                    self._run_v3(dai)
                else:
                    self._run_v2(dai)
            except Exception as e:  # no device, unplugged, X_LINK error ...
                self.ok = False
                msg = str(e).splitlines()[0][:160] if str(e) else type(e).__name__
                self.status = "camera error: " + msg
                log.error("camera: %s", msg)
            if self.running:
                time.sleep(3.0)          # then try again

    def _set_K(self, calib, socket, w, h):
        try:
            k = calib.getCameraIntrinsics(socket, w, h)
            self.K = (k[0][0], k[1][1], k[0][2], k[1][2])
        except Exception as e:
            log.warning("no intrinsics (%s), using 69 deg HFOV", e)
            fx = (w / 2) / math.tan(math.radians(69 / 2))
            self.K = (fx, fx, w / 2, h / 2)
        self.info.update(fx=round(self.K[0], 1), fy=round(self.K[1], 1),
                         cx=round(self.K[2], 1), cy=round(self.K[3], 1))

    # ---- DepthAI 3.x (same structure as Luxonis' ImageAlign/depth_align.py for RVC2)
    def _run_v3(self, dai):
        self.status = "connecting to OAK..."
        w, h, fps = self.w, self.h, float(self.fps)
        with dai.Pipeline() as pipeline:
            dev = pipeline.getDefaultDevice()
            cam = pipeline.create(dai.node.Camera).build(dai.CameraBoardSocket.CAM_A)
            left = pipeline.create(dai.node.Camera).build(dai.CameraBoardSocket.CAM_B)
            right = pipeline.create(dai.node.Camera).build(dai.CameraBoardSocket.CAM_C)
            stereo = pipeline.create(dai.node.StereoDepth)
            sync = pipeline.create(dai.node.Sync)

            stereo.setExtendedDisparity(True)     # sees closer (about 10-15 cm instead of 20+)
            stereo.setLeftRightCheck(True)        # removes wrong depth at object edges
            sync.setSyncThreshold(timedelta(seconds=1 / (2 * fps)))

            rgb_out = cam.requestOutput(size=(w, h), fps=fps)
            left_out = left.requestOutput(size=(640, 400), fps=fps)
            right_out = right.requestOutput(size=(640, 400), fps=fps)
            rgb_out.link(sync.inputs["rgb"])
            left_out.link(stereo.left)
            right_out.link(stereo.right)
            stereo.depth.link(sync.inputs["depth"])
            rgb_out.link(stereo.inputAlignTo)      # depth comes out aligned to the colour image
            queue = sync.out.createOutputQueue(maxSize=2, blocking=False)

            self._set_K(dev.readCalibration(), dai.CameraBoardSocket.CAM_A, w, h)
            try:
                self.info["device"] = dev.getDeviceName()
            except Exception:
                pass
            pipeline.start()
            self.status = "running"
            self.ok = True
            log.info("OAK running (v3) %dx%d @ %.0f fps", w, h, fps)
            while self.running and pipeline.isRunning():
                group = queue.get(timedelta(seconds=2))
                if group is None:
                    self.status = "no frames for 2 s"
                    continue
                rgb, depth = group["rgb"], group["depth"]
                if rgb is None or depth is None:
                    continue
                self.status = "running"
                self.publish(rgb.getCvFrame(), self._fit_depth(depth.getFrame(), w, h))
            self.ok = False

    # ---- DepthAI 2.x
    def _run_v2(self, dai):
        self.status = "connecting to OAK..."
        w, h = 640, 360                            # 1080p ISP / 3
        p = dai.Pipeline()
        cam = p.create(dai.node.ColorCamera)
        cam.setBoardSocket(dai.CameraBoardSocket.CAM_A)
        cam.setResolution(dai.ColorCameraProperties.SensorResolution.THE_1080_P)
        cam.setIspScale(1, 3)
        cam.setInterleaved(False)
        cam.setFps(self.fps)
        monos = []
        for sock in (dai.CameraBoardSocket.CAM_B, dai.CameraBoardSocket.CAM_C):
            m = p.create(dai.node.MonoCamera)
            m.setBoardSocket(sock)
            m.setResolution(dai.MonoCameraProperties.SensorResolution.THE_400_P)
            m.setFps(self.fps)
            monos.append(m)
        stereo = p.create(dai.node.StereoDepth)
        stereo.setDefaultProfilePreset(dai.node.StereoDepth.PresetMode.HIGH_DENSITY)
        stereo.setDepthAlign(dai.CameraBoardSocket.CAM_A)
        stereo.setLeftRightCheck(True)
        stereo.setExtendedDisparity(True)
        monos[0].out.link(stereo.left)
        monos[1].out.link(stereo.right)
        xr = p.create(dai.node.XLinkOut)
        xr.setStreamName("rgb")
        cam.isp.link(xr.input)
        xd = p.create(dai.node.XLinkOut)
        xd.setStreamName("depth")
        stereo.depth.link(xd.input)
        with dai.Device(p) as dev:
            self._set_K(dev.readCalibration(), dai.CameraBoardSocket.CAM_A, w, h)
            qr = dev.getOutputQueue("rgb", 2, False)
            qd = dev.getOutputQueue("depth", 2, False)
            self.status = "running"
            self.ok = True
            log.info("OAK running (v2) %dx%d", w, h)
            last_depth = None
            while self.running and not dev.isClosed():
                rgb = qr.get()
                d = qd.tryGet()
                if d is not None:
                    last_depth = self._fit_depth(d.getFrame(), w, h)
                if last_depth is None:
                    continue
                self.publish(rgb.getCvFrame(), last_depth)
            self.ok = False

    @staticmethod
    def _fit_depth(d, w, h):
        if d.shape[1] != w or d.shape[0] != h:
            import cv2
            d = cv2.resize(d, (w, h), interpolation=cv2.INTER_NEAREST)
        return d


# --------------------------------------------------------------------------
#  Simulated world for --sim
# --------------------------------------------------------------------------
class SimWorld:
    """Robot on a floor with balls. Units: metres, radians.
    World: robot starts at (0,0) facing +Y. Robot frame: X right, Y forward, Z up."""
    BALL_R = 0.025
    CAM_POS = (0.07, 0.03, 0.22)      # camera on a side gantry: right of centre, a bit forward, 22 cm high
    PICK_POINT = (0.0, 0.20)          # where the claw closes, in robot frame
    HFOV = 69.0

    def __init__(self, link, cfg_get, spin_min=0.0):
        self.spin_min = spin_min      # real % below which a spin turn stalls (try 68 for a thick carpet)
        # real % below which a one-track turn (other track stopped) stalls; for tests (env SIM_PIVOT_MIN)
        self.pivot_min = float(__import__("os").environ.get("SIM_PIVOT_MIN", 0))
        # mm ahead of the middle of the tracks that the robot really turns about (front-heavy); for tests
        self.pivot_fwd = float(__import__("os").environ.get("SIM_PIVOT_FWD", 0))
        # real % below which the robot doesn't move at all (heavy robot, low battery); for tests
        self.move_min = float(__import__("os").environ.get("SIM_MOVE_MIN", 0))
        self.link = link              # SimLink: track outputs, servo angles
        self.cfg_get = cfg_get
        self.lock = threading.Lock()
        self.reset("spread")

    def reset(self, scenario="spread"):
        with self.lock:
            self.x = self.y = self.yaw = 0.0
            self.piston_mm = 0.0
            self.carried = 0
            self.field = None
            if scenario.startswith("f_"):          # competition field (simfield.py), for line following
                import simfield
                self.field = simfield.Field(scenario)
                self.x, self.y, self.yaw = self.field.start
                self.balls, self.discs, self.history = [], [], []
                return
            if scenario == "pickup":      # one ball exactly at the pickup point (to teach it)
                self.balls = [[self.PICK_POINT[0], self.PICK_POINT[1], "silver"]]
            else:
                self.balls = [[0.35, 0.85, "silver"], [-0.30, 0.65, "black"], [0.05, 1.40, "silver"]]
            self.discs = [[-0.05, 0.45, (60, 170, 60)]]   # flat printed green dot: must NOT be detected
            self.history = []

    # ---- physics (called from the camera thread)
    def step(self, dt):
        out = self.link.out
        def real(c):                   # firmware TRACK_MIN_PCT = 40 shaping
            return 0.0 if abs(c) < 0.5 else math.copysign(40 + abs(c) * 0.6, c)
        l, r = real(out[0]), real(out[1])
        v = (l + r) / 2 / 100 * 0.30          # m/s at 100 %
        w = (l - r) / 100 * 2.2               # rad/s, + = turning right
        if l * r < 0 and min(abs(l), abs(r)) < self.spin_min:
            v = w = 0.0                       # carpet: a weak spin turn just stalls
        if max(abs(l), abs(r)) < self.move_min:
            v = w = 0.0                       # too little power to move this robot
        if (l == 0) != (r == 0) and max(abs(l), abs(r)) < self.pivot_min:
            v = w = 0.0                       # one track stopped, the other too weak to drag it
        with self.lock:
            px, py = self.x, self.y
            self.yaw -= w * dt
            lat = -w * self.pivot_fwd / 1000          # turning about a point ahead swings the middle sideways
            self.x += (-math.sin(self.yaw) * v + math.cos(self.yaw) * lat) * dt
            self.y += (math.cos(self.yaw) * v + math.sin(self.yaw) * lat) * dt
            if self.field is not None and self.field.blocked(self.x, self.y):
                self.x, self.y = px, py            # ran into an obstacle
                self.field.hits += 1
            self.piston_mm = min(50.0, max(0.0, self.piston_mm + out[3] / 100 * 15 * dt))
            if self.piston_mm > 20:
                for b in list(self.balls):
                    bx, by = self._to_robot(b[0], b[1])
                    if math.hypot(bx - self.PICK_POINT[0], by - self.PICK_POINT[1]) < 0.045:
                        self.balls.remove(b)
                        self.carried += 1
                        log.info("SIM: ball picked up (%d carried)", self.carried)
            self.history.append((time.time(), self.x, self.y, self.yaw))
            self.history = self.history[-100:]

    def _to_robot(self, wx, wy, pose=None):
        x, y, yaw = pose or (self.x, self.y, self.yaw)
        dx, dy = wx - x, wy - y
        return dx * math.cos(yaw) + dy * math.sin(yaw), -dx * math.sin(yaw) + dy * math.cos(yaw)

    def _pose_at(self, t):
        with self.lock:
            for ht, x, y, yaw in reversed(self.history):
                if ht <= t:
                    return x, y, yaw
            return self.x, self.y, self.yaw

    def pitch(self):
        ch = 3
        for s in self.cfg_get().get("servos", []):
            if s.get("id") == "cam_tilt":
                ch = s["ch"]
        a = self.link.sv[ch]
        a = 90 if a < 0 else a
        return math.radians(25 + (a - 90))     # 90 deg on the servo = 25 deg down

    # ---- rendering
    def render(self, w, h, K, latency=0.08):
        import cv2
        with np.errstate(all="ignore"):
            return self._render(w, h, K, latency, cv2)

    def _render(self, w, h, K, latency, cv2):
        fx, fy, cx, cy = K
        pose = self._pose_at(time.time() - latency)
        if self.field is not None:
            return self.field.render(pose, w, h, K, self.pitch(), self.CAM_POS)
        th = self.pitch()
        cs, sn = math.cos(th), math.sin(th)
        camx, camy, camz = self.CAM_POS
        # pixel rays (camera frame) -> floor depth
        us = (np.arange(w, dtype=np.float32) - cx) / fx
        vs = (np.arange(h, dtype=np.float32) - cy) / fy
        dx, dy = np.meshgrid(us, vs)
        down = dy * cs + sn                       # -(ray z component in robot frame)
        with np.errstate(divide="ignore", invalid="ignore"):
            t = np.where(down > 1e-3, camz / down, np.inf)
        depth = np.where(np.isfinite(t) & (t < 6), t * 1000, 0).astype(np.float32)
        # floor colour: light tiles, darker far away, a black line
        fwd = t * (cs - dy * sn)                  # robot-frame Y of the floor point (camera relative)
        side = t * dx                             # robot-frame X (camera relative)
        img = np.zeros((h, w, 3), np.float32)
        shade = np.clip(1.0 - np.nan_to_num(t, posinf=6) / 8, 0.35, 1.0)
        img[:] = (205, 210, 214)
        img *= shade[..., None]
        img[~np.isfinite(t)] = (70, 60, 55)       # wall / far background
        # black line at world x = 0.15 (1.9 cm wide) running along Y
        x, y, yaw = pose
        wx = x + (side + camx) * math.cos(yaw) - (fwd + camy) * math.sin(yaw)
        on_line = np.isfinite(t) & (np.abs(wx - 0.15) < 0.0095)
        img[on_line] = (25, 25, 25)
        # flat printed discs on the floor
        wy = y + (side + camx) * math.sin(yaw) + (fwd + camy) * math.cos(yaw)
        with self.lock:
            discs = [d[:] for d in self.discs]
            balls = [b[:] for b in self.balls]
        for ddx, ddy, col in discs:
            img[np.isfinite(t) & ((wx - ddx) ** 2 + (wy - ddy) ** 2 < 0.028 ** 2)] = col
        # balls (painter's order: far first)
        items = []
        for bx, by, kind in balls:
            rx, ry = self._to_robot(bx, by, pose)
            px, py, pz = rx - camx, ry - camy, self.BALL_R - camz
            Xc = px
            Yc = -py * sn - pz * cs
            Zc = py * cs - pz * sn
            if Zc > 0.03:
                items.append((Zc, Xc, Yc, kind))
        items.sort(reverse=True)
        R = self.BALL_R
        for Zc, Xc, Yc, kind in items:
            u, v = cx + fx * Xc / Zc, cy + fy * Yc / Zc
            rp = fx * R / Zc
            if rp < 1.5:
                continue
            x0, x1 = int(max(0, u - rp - 1)), int(min(w, u + rp + 2))
            y0, y1 = int(max(0, v - rp - 1)), int(min(h, v + rp + 2))
            if x0 >= x1 or y0 >= y1:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1) - u, np.arange(y0, y1) - v)
            rr = (gx ** 2 + gy ** 2) / (rp * rp)
            m = rr < 1.0
            nz = np.sqrt(np.clip(1 - rr, 0, 1))
            lam = np.clip(-0.45 * gx / rp - 0.55 * gy / rp + 0.7 * nz, 0, 1)
            spec = np.clip(1 - ((gx / rp + 0.35) ** 2 + (gy / rp + 0.4) ** 2) / 0.04, 0, 1)
            if kind == "black":
                col = 22 + 40 * lam + 200 * spec
                patch = np.stack([col, col, col], -1)
            else:
                col = 90 + 130 * lam + 120 * spec
                patch = np.stack([col * 0.98, col, col * 1.02], -1)
            sub = img[y0:y1, x0:x1]
            sub[m] = patch[m]
            dsub = depth[y0:y1, x0:x1]
            zz = (Zc - R * nz) * 1000
            dsub[m] = zz[m]
        # stereo look: noise, holes, nothing closer than 12 cm
        img += np.random.normal(0, 3.0, img.shape).astype(np.float32)
        bgr = np.clip(img, 0, 255).astype(np.uint8)
        bgr = cv2.GaussianBlur(bgr, (3, 3), 0)
        depth *= (1 + np.random.normal(0, 0.006, depth.shape)).astype(np.float32)
        depth[depth < 120] = 0
        holes = np.random.random(depth.shape) < 0.03
        depth[holes] = 0
        return bgr, depth.astype(np.uint16)


class SimCamera(CameraBase):
    def __init__(self, width, height, fps, world):
        super().__init__(width, height, fps)
        self.world = world
        fx = (width / 2) / math.tan(math.radians(world.HFOV / 2))
        self.K = (fx, fx, width / 2, height / 2)
        self.info = {"api": "simulator", "fx": round(fx, 1), "fy": round(fx, 1),
                     "cx": width / 2, "cy": height / 2}

    def _physics(self):
        last = time.time()
        while self.running:
            time.sleep(0.005)
            now = time.time()
            self.world.step(now - last)
            last = now

    def _run(self):
        self.status = "running (simulated)"
        self.ok = True
        threading.Thread(target=self._physics, daemon=True, name="sim-physics").start()
        while self.running:
            t0 = time.time()
            bgr, depth = self.world.render(self.w, self.h, self.K)
            self.publish(bgr, depth)
            time.sleep(max(0.0, 1.0 / self.fps - (time.time() - t0)))
