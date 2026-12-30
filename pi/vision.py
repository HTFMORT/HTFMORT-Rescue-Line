"""
Sphere detection on the OAK-D Lite frames.

Setting "finder": who looks for the balls?
   "ai"      = BallNet, HTFMORT's own small trained network (models/ballnet.onnx).
               It knows silver and black balls by their look and works like YOLO:
               one look at the whole picture, 40 x 30 cells, each cell says
               "ball here?", where its centre is and how big it is.
   "classic" = the two methods below, without any training.
   "both"    = both together. If the network can't be loaded, "classic" is used.
 The depth camera and the floor check the network's balls too: size, on the floor.

The classic way: two detectors run on every frame (640x480) and are merged:

 A. Shape (colour image): OpenCV HoughCircles finds circles, then at least
    `min_cover` of the circle's outline must have a real brightness step
    (gradient >= edge_grad). Works at any distance, also closer than the depth
    camera can see (~12 cm), but a silver ball on a white floor can have a weak
    outline.
 B. Depth (3D): the floor is found as a plane in the depth image (RANSAC).
    Everything that sticks up from the floor by `min_pop_mm` .. 150 mm becomes
    a blob; a blob is a sphere if it is about as tall as it is wide and its
    size is between min/max_diam_mm. Works for shiny balls whatever their
    colour, needs the floor in view and the ball farther than ~12 cm.

 A circle that matches a 3D blob is accepted even with a weak outline. A flat
    circle (printed dot, tape) has no height above the floor and is rejected.
    Without depth the distance comes from the ball's size (nominal_diam_mm).
 Tracking: a detection becomes a numbered target after `confirm` frames in a
 row, so a lock stays on the same ball.
"""
import logging
import math
import threading
import time
from pathlib import Path

import cv2
import numpy as np

import linevision

log = logging.getLogger("vision")

DEFAULTS = {
    "finder": "ai",           # ai = trained network | classic = circles + depth bumps | both
    "ai_min": 0.5,            # how sure (0..1) the network must be about a new ball; a ball that is already a target
                              # needs only 0.6 x this, so it isn't lost in a bad frame
    "method": "alt",          # alt = HOUGH_GRADIENT_ALT (fast, strict) | both = + HOUGH_GRADIENT at half size (slow on patterned floors)
    "blur": 5,                # median blur size (odd)
    "canny": 140,             # Canny high threshold (Hough + edges view)
    "alt_quality": 0.70,      # ALT: how perfect the circle must be (0.5 .. 0.95)
    "grad_votes": 30,         # GRAD: accumulator votes (half-size image)
    "min_r_px": 6,
    "max_r_px": 170,
    "color_pass": True,       # also look for circles in the colour channels (ball vs its shadow, blue on red...)
    "edge_grad": 28,          # brightness step on the outline that counts as edge (Sobel, ~4x grey levels)
    "min_cover": 0.45,        # share of the outline with an edge pointing to the centre (no 3D support)
    "min_cover_3d": 0.15,     # same, when a depth bump confirms it
    "min_diam_mm": 25,
    "max_diam_mm": 120,
    "min_pop_mm": 12,         # must stick up this much from the floor / its surroundings
    "need_3d": True,          # reject flat circles when depth is available
    "depth_blobs": True,      # find balls as bumps on the floor in the depth image
    "on_floor": True,         # balls lie on the floor: reject circles above the horizon, floating, or the wrong size for where they touch the floor
    "max_float_mm": 40,       # how far above the floor a ball's centre may be (more = it is something else)
    "nominal_diam_mm": 50,    # used for distance when there is neither depth nor floor
    "confirm": 3,             # frames in a row before it becomes a target
    "max_cands": 40,
    "ignore": [],             # image areas to skip, e.g. the robot's own claw: [[x0, y0, x1, y1], ...] as 0..1
    "follow": True,           # keep the LOCKED ball by its look when the detector misses it
    "follow_min": 0.6,        # how similar (0..1) the picture must be to count as the ball
    "follow_px": 70,          # search this far (pixels, plus 1.5 ball radii) around where it should be
    "follow_colour": 0.7,     # ... and its colours must match this much (0..1)
}

COLORS = {  # BGR for drawing
    "silver": (230, 230, 230), "black": (90, 90, 90), "grey": (170, 170, 170), "red": (60, 60, 255),
    "orange": (40, 140, 255), "yellow": (40, 220, 240), "green": (80, 220, 80), "cyan": (230, 220, 60),
    "blue": (255, 140, 60), "purple": (230, 90, 200),
}
_ANG = np.linspace(0, 2 * np.pi, 72, endpoint=False)
_COS, _SIN = np.cos(_ANG), np.sin(_ANG)


def color_name(bgr_mean_hsv):
    h, s, v = bgr_mean_hsv
    if v < 70:
        return "black"
    if s < 45:
        return "silver" if v > 140 else "grey"
    if h < 10 or h >= 170:
        return "red"
    if h < 22:
        return "orange"
    if h < 35:
        return "yellow"
    if h < 85:
        return "green"
    if h < 100:
        return "cyan"
    if h < 130:
        return "blue"
    return "purple"


def _stretch(ch):
    """Contrast-stretch one channel between its 1st and 99th percentile."""
    lo, hi = np.percentile(ch, (1, 99))
    a = 255.0 / max(1.0, hi - lo)
    return cv2.convertScaleAbs(ch, alpha=a, beta=-lo * a)


def _label(img, text, x, y, bg):
    font = cv2.FONT_HERSHEY_SIMPLEX
    (tw, th), base = cv2.getTextSize(text, font, 0.45, 1)
    x = int(max(0, min(img.shape[1] - tw - 6, x)))
    y = int(max(th + 4, y))
    cv2.rectangle(img, (x, y - th - 4), (x + tw + 6, y + base), bg, -1)
    cv2.putText(img, text, (x + 3, y - 1), font, 0.45, (255, 255, 255), 1, cv2.LINE_AA)


class BallNet:
    """HTFMORT's own ball network. Picture 320 x 240 in, 5 numbers for each of the 40 x 30 cells out:
    silver?, black?, dx, dy (from the cell to the ball's centre, in cells), log(radius / 8 px)."""
    W, H, CELL = 320, 240, 8
    NAMES = ("silver", "black")

    def __init__(self, path):
        self.net = cv2.dnn.readNet(str(path))
        self.ms = 0.0
        self.find(np.zeros((480, 640, 3), np.uint8), 0.5)      # a broken file shows here, not in a run

    def find(self, bgr, thr):
        """-> [(x, y, r, name, score)] in pixels of the picture, best first."""
        t0 = time.time()
        h, w = bgr.shape[:2]
        k = min(self.W / w, self.H / h)
        small = cv2.resize(bgr, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA)
        if small.shape[:2] != (self.H, self.W):                # another shape: fill up below / right
            small = cv2.copyMakeBorder(small, 0, self.H - small.shape[0], 0, self.W - small.shape[1], cv2.BORDER_REPLICATE)
        self.net.setInput(cv2.dnn.blobFromImage(small, 1 / 255))
        o = self.net.forward()[0]
        p = 1 / (1 + np.exp(-np.clip(o[:2], -30, 30)))
        found = []
        for c in range(2):
            peak = (p[c] >= thr) & (p[c] >= cv2.dilate(p[c], np.ones((3, 3), np.uint8)))
            for iy, ix in zip(*np.nonzero(peak)):
                r = math.exp(min(4.0, float(o[4, iy, ix]))) * self.CELL
                found.append(((ix + 0.5 + float(o[2, iy, ix])) * self.CELL / k, (iy + 0.5 + float(o[3, iy, ix])) * self.CELL / k,
                              r / k, self.NAMES[c], float(p[c, iy, ix])))
        found.sort(key=lambda b: -b[4])
        keep = []
        for b in found:                                        # the same ball twice: keep the surer one
            if all(math.hypot(b[0] - a[0], b[1] - a[1]) > 0.6 * max(a[2], b[2]) for a in keep):
                keep.append(b)
        self.ms = 0.8 * self.ms + 0.2 * (time.time() - t0) * 1000
        return keep


class Detector:
    MODEL = Path(__file__).resolve().parent / "models" / "ballnet.onnx"

    def __init__(self, params=None):
        self.p = dict(DEFAULTS)
        self.ai, self.ai_err = None, ""
        try:
            self.ai = BallNet(self.MODEL)
        except Exception as e:
            self.ai_err = (str(e).strip().splitlines() or ["?"])[-1][:120]
            log.error("ball network not loaded, using the classic way: %s", self.ai_err)
        if params:
            self.p.update({k: v for k, v in params.items() if k in DEFAULTS})
        self.floor = None          # last floor plane (n, d) in camera frame, mm: n.P + d = height above floor
        self.floor_t = 0.0
        self.floor_info = None

    # ---- B: blobs sticking out of the floor -------------------------------
    def _depth_blobs(self, depth, K, step=4):
        p = self.p
        fx, fy, cx, cy = K
        h, w = depth.shape
        Z = depth[::step, ::step].astype(np.float32)
        gh, gw = Z.shape
        us = (np.arange(gw, dtype=np.float32) * step - cx) / fx
        vs = (np.arange(gh, dtype=np.float32) * step - cy) / fy
        X = us[None, :] * Z
        Y = vs[:, None] * Z
        valid = (Z > 100) & (Z < 3000)
        if valid.sum() < 200:
            self.floor_info = None
            return []
        P = np.stack([X, Y, Z], -1)
        pts = P[valid]
        # floor candidates: lower 2/3 of the image
        lower = valid.copy()
        lower[: gh // 3] = False
        fp = P[lower]
        if len(fp) < 100:
            self.floor_info = None
            return []
        rng = np.random.default_rng()
        sample = fp[rng.choice(len(fp), min(len(fp), 2500), replace=False)]
        best, best_n = None, 0
        if self.floor is not None:                   # try last frame's plane first
            n, d = self.floor
            cnt = int((np.abs(sample @ n + d) < 12).sum())
            best, best_n = (n, d), cnt
        for _ in range(50):
            a, b, c = sample[rng.choice(len(sample), 3, replace=False)]
            n = np.cross(b - a, c - a)
            nn = np.linalg.norm(n)
            if nn < 1e-6:
                continue
            n = n / nn
            if abs(n[1]) < 0.5:                      # must be floor-like (normal mostly along image "up")
                continue
            d = -float(n @ a)
            cnt = int((np.abs(sample @ n + d) < 12).sum())
            if cnt > best_n:
                best, best_n = (n, d), cnt
        if best is None or best_n < 0.3 * len(sample):
            self.floor, self.floor_info = None, None
            return []
        n, d = best
        inl = sample[np.abs(sample @ n + d) < 12]   # least-squares refine
        c0 = inl.mean(axis=0)
        _, _, vt = np.linalg.svd(inl - c0, full_matrices=False)
        n = vt[2]
        if n @ np.array([0, -1, 0]) < 0:              # point "up", towards the camera side
            n = -n
        d = -float(n @ c0)
        if d < 0:
            n, d = -n, -d
        self.floor = (n, d)
        self.floor_t = time.time()
        self.floor_info = {"cam_height_mm": round(d), "pitch_deg": round(float(np.degrees(np.arcsin(abs(n[2])))), 1)}
        H = np.where(valid, P @ n + d, 0)             # height above the floor
        mask = ((H > p["min_pop_mm"]) & (H < 160) & valid).astype(np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        nlab, lab, stats, cent = cv2.connectedComponentsWithStats(mask, connectivity=8)
        blobs = []
        for i in range(1, nlab):
            x0, y0, bw, bh, area = stats[i]
            if area < 4:
                continue
            m = lab == i
            zb = Z[m]
            zf = float(np.percentile(zb, 15))          # front of the ball
            hb = H[m]
            hgt = float(np.percentile(hb, 95))
            if float(np.percentile(hb, 5)) > p["min_pop_mm"] + 25:
                continue                               # does not touch the floor (the claw, something held up)
            wid = bw * step * zf / fx
            clipped = y0 + bh >= gh - 1 or x0 <= 0 or x0 + bw >= gw - 1
            if not clipped:
                if not (0.5 < hgt / max(wid, 1) < 2.0):
                    continue                           # wall foot, a box, a cable...
                if area / (bw * bh * np.pi / 4) < 0.45:
                    continue
            D = (hgt + wid) / 2
            if not (p["min_diam_mm"] <= D <= p["max_diam_mm"]):
                continue
            r = fx * (D / 2) / (zf + D / 2)
            # centre: middle of the blob's columns; vertical: top of blob + r
            bx = (x0 + bw / 2) * step
            by = min(y0 * step + r, (y0 + bh) * step)
            blobs.append({"x": float(bx), "y": float(by), "r": float(r), "Z": zf, "D": float(D), "pop": hgt})
        return blobs

    # ---- A: circles in the colour image -----------------------------------
    def _hough(self, blur, hi, chroma=None):
        p = self.p
        min_r, max_r = int(p["min_r_px"]), int(p["max_r_px"])
        out = []
        if hasattr(cv2, "HOUGH_GRADIENT_ALT"):
            c = cv2.HoughCircles(blur, cv2.HOUGH_GRADIENT_ALT, dp=1.5, minDist=max(8, min_r * 2),
                                 param1=hi * 2, param2=float(p["alt_quality"]), minRadius=min_r, maxRadius=max_r)
            if c is not None:
                out += [tuple(map(float, x[:3])) for x in c[0]]
        if chroma is not None and hasattr(cv2, "HOUGH_GRADIENT_ALT"):
            # colour channels at half size (fast): finds balls whose brightness matches the background
            for ch in chroma:
                c = cv2.HoughCircles(ch, cv2.HOUGH_GRADIENT_ALT, dp=1.5, minDist=max(6, min_r),
                                     param1=hi, param2=float(p["alt_quality"]),
                                     minRadius=max(3, min_r // 2), maxRadius=max_r // 2)
                if c is None:
                    continue
                for x in c[0]:
                    x = (float(x[0]) * 2, float(x[1]) * 2, float(x[2]) * 2)
                    if all(math.hypot(x[0] - o[0], x[1] - o[1]) > 0.5 * max(x[2], o[2]) or
                           not 0.7 < x[2] / o[2] < 1.4 for o in out):
                        out.append(x)
        if p["method"] in ("grad", "both") or not hasattr(cv2, "HOUGH_GRADIENT_ALT"):
            # classic Hough is very slow on textured floors: run it on a half-size image
            small = cv2.resize(blur, (blur.shape[1] // 2, blur.shape[0] // 2), interpolation=cv2.INTER_AREA)
            c = cv2.HoughCircles(small, cv2.HOUGH_GRADIENT, dp=1.0, minDist=max(6, min_r),
                                 param1=hi, param2=float(p["grad_votes"]),
                                 minRadius=max(3, min_r // 2), maxRadius=max_r // 2)
            if c is not None:
                for x in c[0][:60]:
                    x = (float(x[0]) * 2, float(x[1]) * 2, float(x[2]) * 2)
                    if all(math.hypot(x[0] - o[0], x[1] - o[1]) > 0.5 * max(x[2], o[2]) or
                           not 0.6 < x[2] / o[2] < 1.6 for o in out):
                        out.append(x)
        return out

    def _cover(self, x, y, r, gx, gy):
        """Share of the outline where the brightness changes ACROSS the circle (gradient pointing
        to/from the centre). A real ball's outline does; a patterned floor gives random directions."""
        h, w = gx.shape
        best = np.zeros(len(_COS), np.float32)
        ok = np.zeros(len(_COS), bool)
        for dr in (-1.5, 0.0, 1.5):
            xs = np.round(x + (r + dr) * _COS).astype(int)
            ys = np.round(y + (r + dr) * _SIN).astype(int)
            inside = (xs >= 0) & (xs < w) & (ys >= 0) & (ys < h)
            ok |= inside
            xs, ys = np.clip(xs, 0, w - 1), np.clip(ys, 0, h - 1)
            gxs, gys = gx[ys, xs], gy[ys, xs]
            rad = np.abs(gxs * _COS + gys * _SIN)
            tan = np.abs(-gxs * _SIN + gys * _COS)
            score = np.where((rad >= tan) & inside, rad, 0)
            best = np.maximum(best, score)
        if ok.mean() < 0.4:
            return None
        return float((best[ok] >= self.p["edge_grad"]).mean())

    def _floor_check(self, d, K):
        """Ball-on-the-floor tests. Sets d['D_floor']; returns a reject reason or ''."""
        n, dpl = self.floor
        fx, fy, cx, cy = K
        x, y, r = d["x"], d["y"], d["r"]
        ray = np.array([(x - cx) / fx, (y + 0.9 * r - cy) / fy, 1.0])
        den = float(n @ ray)
        if den >= -1e-3:
            return "above floor"
        zc = -dpl / den                       # z-depth where the ball touches the floor
        d["D_floor"] = 2 * r * zc / max(fx - r, 1)
        if d["Z"] is not None and d["D"] is not None:
            R = d["D"] / 2
            c = np.array([(x - cx) / fx, (y - cy) / fy, 1.0]) * (d["Z"] + R)
            d["float"] = float(n @ c + dpl) - R
            if d["float"] > self.p["max_float_mm"]:
                return f"floating {d['float']:.0f}mm"
        return ""

    def finder(self):
        """Who really looks for the balls now: "ai", "classic" or "both"."""
        f = self.p["finder"] if self.p["finder"] in ("ai", "both") else "classic"
        return f if self.ai is not None else "classic"

    def _ai_check(self, d, K, floor):
        """The network says ball. Can it be one, here on the floor and this big? -> reason or ''."""
        p, fx = self.p, K[0]
        if floor is not None and p["on_floor"]:
            zd, dd = d["Z"], d["D"]
            d["Z"] = d["D"] = None
            why = self._floor_check(d, K)              # only the geometry: sets D_floor
            if why:
                return why
            if zd is not None and 0.65 < dd / max(d["D_floor"], 1) < 1.5:
                d["Z"], d["D"] = zd, dd                # depth and geometry agree
            else:
                d["D"] = d["D_floor"]                  # a mirror ball fools the depth camera: don't use it
            if d["Z"] is not None:
                n, dpl = floor
                ray = np.array([(d["x"] - K[2]) / K[0], (d["y"] - K[3]) / K[1], 1.0])
                d["pop"] = float(n @ (ray * d["Z"]) + dpl)
                if p["need_3d"] and d["pop"] < p["min_pop_mm"] and d["score"] < 0.6:
                    return f"flat {d['pop']:.0f}mm"
        if d["D"] is not None and not (p["min_diam_mm"] <= d["D"] <= p["max_diam_mm"]):
            return f"size {d['D']:.0f}mm"
        return ""

    def detect(self, bgr, depth, K, known=()):
        """known: the targets of the last frame, [(x, y, r), ...]"""
        p = self.p
        finder = self.finder()
        h, w = bgr.shape[:2]
        fx = K[0]
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        k = int(p["blur"]) | 1
        blur = cv2.medianBlur(gray, k) if k > 1 else gray
        hi = float(p["canny"])
        edges = cv2.Canny(blur, hi / 2, hi)
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
        chroma = gx = gy = None
        if finder != "ai":
            gx = cv2.Sobel(blur, cv2.CV_32F, 1, 0, ksize=3)
            gy = cv2.Sobel(blur, cv2.CV_32F, 0, 1, ksize=3)
            if p["color_pass"]:
                # colour edges: per pixel keep the strongest of brightness / red-green / blue-yellow
                lab = cv2.cvtColor(cv2.medianBlur(bgr, k) if k > 1 else bgr, cv2.COLOR_BGR2LAB)
                mag = gx * gx + gy * gy
                for i in (1, 2):
                    cx_ = cv2.Sobel(lab[..., i], cv2.CV_32F, 1, 0, ksize=3) * 2.0
                    cy_ = cv2.Sobel(lab[..., i], cv2.CV_32F, 0, 1, ksize=3) * 2.0
                    m2 = cx_ * cx_ + cy_ * cy_
                    sel = m2 > mag
                    gx = np.where(sel, cx_, gx)
                    gy = np.where(sel, cy_, gy)
                    mag = np.maximum(mag, m2)
                half = (bgr.shape[1] // 2, bgr.shape[0] // 2)
                chroma = [_stretch(cv2.resize(lab[..., i], half, interpolation=cv2.INTER_AREA)) for i in (1, 2)]
        blobs = []
        if depth is not None and p["depth_blobs"]:
            try:
                blobs = self._depth_blobs(depth, K)
            except Exception as e:
                log.warning("depth blobs: %s", e)
        floor = self.floor if (self.floor is not None and time.time() - self.floor_t < 2.0) else None

        def describe(x, y, r, src, cover):
            d = {"x": x, "y": y, "r": r, "Z": None, "D": None, "pop": None, "float": None,
                 "ok": True, "why": "", "color": "?", "src": src, "cover": cover}
            step = max(1, int(r / 24))           # sample big circles sparsely (speed)
            x0, x1 = int(max(0, x - r * 1.75)), int(min(w, x + r * 1.75 + 1))
            y0, y1 = int(max(0, y - r * 1.75)), int(min(h, y + r * 1.75 + 1))
            if x1 <= x0 or y1 <= y0:
                return None
            xs, ys = np.arange(x0, x1, step), np.arange(y0, y1, step)
            ggx, ggy = np.meshgrid(xs - x, ys - y)
            rho = np.sqrt(ggx * ggx + ggy * ggy) / max(r, 1)
            core = rho < 0.6
            if core.any():
                d["color"] = color_name(hsv[y0:y1:step, x0:x1:step][core].mean(axis=0))
            if depth is not None:
                dd = depth[y0:y1:step, x0:x1:step].astype(np.float32)
                inner = dd[(rho < 0.5) & (dd > 0)]
                if inner.size >= max(4, 0.3 * (rho < 0.5).sum()):
                    Zc = float(np.median(inner))
                    d["Z"] = Zc
                    d["D"] = 2 * r * Zc / max(fx - r, 1)
                    outer = dd[(rho > 1.25) & (rho < 1.7) & (dd > 0)]
                    if outer.size > 6:
                        d["pop"] = float(np.percentile(outer, 60)) - Zc
            return d

        zones = [(z[0] * w, z[1] * h, z[2] * w, z[3] * h) for z in p.get("ignore", [])]

        def judge(d, has_blob):
            if any(z[0] <= d["x"] <= z[2] and z[1] <= d["y"] <= z[3] for z in zones):
                return "ignored"
            if floor is not None and p["on_floor"]:
                why = self._floor_check(d, K)
                if why:
                    return why
                if d["Z"] is not None and not has_blob and p["need_3d"]:
                    # the front of a ball is about half its size above the floor; a printed circle is at 0
                    n, dpl = floor
                    ray = np.array([(d["x"] - K[2]) / K[0], (d["y"] - K[3]) / K[1], 1.0])
                    d["pop"] = float(n @ (ray * d["Z"]) + dpl)
                    if d["pop"] < p["min_pop_mm"]:
                        return f"flat {d['pop']:.0f}mm"
                if d["D"] is None:
                    d["D"] = d["D_floor"]        # no stereo depth: size from where it touches the floor
            if d["cover"] < (p["min_cover_3d"] if has_blob else p["min_cover"]):
                return f"edge {d['cover']:.2f}"
            if d["D"] is not None and not (p["min_diam_mm"] <= d["D"] <= p["max_diam_mm"]):
                return f"size {d['D']:.0f}mm"
            if floor is None and not has_blob and p["need_3d"] and d["pop"] is not None and d["pop"] < p["min_pop_mm"]:
                return f"flat {d['pop']:.0f}mm"
            return ""

        # the trained network
        cands = []
        sure = float(p["ai_min"])
        for (x, y, r, name, score) in (self.ai.find(bgr, 0.6 * sure) if finder != "classic" else []):
            if score < sure and not any(math.hypot(x - q[0], y - q[1]) < 0.8 * q[2] + 12 and 0.6 < r / max(q[2], 1) < 1.7 for q in known):
                continue
            d = describe(x, y, r, "ai", score)         # "cover" = how sure the network is
            if d is None:
                continue
            d["color"], d["score"] = name, round(score, 2)
            if any(z[0] <= x <= z[2] and z[1] <= y <= z[3] for z in zones):
                d["ok"], d["why"] = False, "ignored"
            else:
                why = self._ai_check(d, K, floor)
                d["ok"], d["why"] = not why, why
            cands.append(d)
        if finder == "ai":
            return cands, edges

        # A: circles, cheapest test first (outline), then the rest for the best ones
        circ = []
        for (x, y, r) in self._hough(blur, hi, chroma):
            cov = self._cover(x, y, r, gx, gy)
            if cov is not None:
                circ.append((cov, x, y, r))
        circ.sort(reverse=True)
        used = set()
        for cov, x, y, r in circ[: int(p["max_cands"])]:
            d = describe(x, y, r, "shape", cov)
            if d is None:
                continue
            match = None
            for bi, b in enumerate(blobs):
                if bi not in used and math.hypot(b["x"] - x, b["y"] - y) < max(r, b["r"]) and 0.5 < r / b["r"] < 2.0:
                    match = bi
                    break
            if match is not None:
                used.add(match)
                b = blobs[match]
                d["src"], d["pop"] = "shape+3d", b["pop"]
                if d["D"] is None:
                    d["Z"], d["D"] = b["Z"], b["D"]
            why = judge(d, match is not None)
            d["ok"], d["why"] = not why, why
            cands.append(d)
        # B: depth bumps without a circle are still spheres (they passed the 3D shape tests)
        for bi, b in enumerate(blobs):
            if bi in used:
                continue
            d = describe(b["x"], b["y"], b["r"], "3d", self._cover(b["x"], b["y"], b["r"], gx, gy) or 0.0)
            if d is None:
                continue
            d.update(Z=b["Z"], D=b["D"], pop=b["pop"])
            if any(z[0] <= d["x"] <= z[2] and z[1] <= d["y"] <= z[3] for z in zones):
                d["ok"], d["why"] = False, "ignored"
            cands.append(d)
        # drop duplicates: keep the accepted / better-outlined one
        cands.sort(key=lambda c: (not c["ok"], c["src"] != "ai", -c["cover"]))
        final = []
        for c in cands:
            if c["ok"] and any(f["ok"] and math.hypot(f["x"] - c["x"], f["y"] - c["y"]) < max(f["r"], c["r"])
                               for f in final):
                continue
            final.append(c)
        return final, edges


class LockFollower:
    """Keeps the LOCKED ball when the detector misses it (no depth near the claw, its own
    shadow, a dark picture...). Each time the detector does see it, the follower stores a
    small colour picture of the ball with a bit of floor around it. When a frame comes
    without a detection, it looks for that picture again near where the ball should be,
    at a few sizes (the ball grows while the robot drives closer). A good match counts as
    a sighting (src "follow"); a weak one doesn't, and the track ages as usual."""

    SCALES = (0.9, 1.0, 1.12)

    def __init__(self):
        self.tid = None
        self.tpl = None           # BGR picture, square, 2.4 x ball radius
        self.tpl_hist = None      # its colours (HSV histogram of the disc)
        self.tpl_r = 0.0
        self.tpl_t = 0.0
        self.score = None         # last match score, for the overlay / logs

    @staticmethod
    def _hist(bgr, x, y, r):
        """Colour make-up (HSV histogram) of the disc of radius r at (x, y); None if outside."""
        h, w = bgr.shape[:2]
        rr = max(3, int(round(r)))
        x0, y0, x1, y1 = int(x) - rr, int(y) - rr, int(x) + rr + 1, int(y) + rr + 1
        if x0 < 0 or y0 < 0 or x1 > w or y1 > h:
            return None
        patch = bgr[y0:y1, x0:x1]
        m = np.zeros(patch.shape[:2], np.uint8)
        cv2.circle(m, (rr, rr), max(2, int(0.95 * rr)), 255, -1)
        hst = cv2.calcHist([cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)], [0, 1, 2], m, [12, 6, 6],
                           [0, 180, 0, 256, 0, 256])
        cv2.normalize(hst, hst)
        return hst

    def colour_match(self, bgr, x, y, r):
        """0..1: how much the colours inside the disc match the remembered ball (None = unknown)."""
        if self.tpl_hist is None:
            return None
        hst = self._hist(bgr, x, y, r)
        if hst is None:
            return None
        return max(0.0, float(cv2.compareHist(self.tpl_hist, hst, cv2.HISTCMP_CORREL)))

    def _learn(self, bgr, t, now):
        h, w = bgr.shape[:2]
        r = t["r"]
        half = int(round(1.2 * r))
        x, y = int(round(t["x"])), int(round(t["y"]))
        if half < 6 or x - half < 0 or y - half < 0 or x + half >= w or y + half >= h:
            return                                  # partly outside the picture: keep the old one
        hst = self._hist(bgr, x, y, r)
        if hst is None:
            return
        self.tpl = bgr[y - half:y + half, x - half:x + half].copy()
        self.tpl_hist = hst
        self.tpl_r, self.tpl_t = r, now

    def similarity(self, bgr, x, y, r):
        """Does the spot (pixels) look like the remembered ball? Colour match 0..1, None = no
        picture yet. On the recordings: the ball 0.99 (median), carpet circles 0.04."""
        return self.colour_match(bgr, x, y, r)

    def update(self, bgr, depth, tracks, tid, now, p, zones=()):
        self.score = None
        if not p.get("follow", True) or tid is None or tid not in tracks:
            self.tid, self.tpl, self.tpl_hist = None, None, None
            return
        t = tracks[tid]
        if tid != self.tid:
            self.tid, self.tpl, self.tpl_hist = tid, None, None
        if t["miss"] == 0:
            if t.get("src") != "follow":
                self._learn(bgr, t, now)            # a real detection: remember how it looks now
            return
        if self.tpl is None:
            return
        h, w = bgr.shape[:2]
        reach = float(p.get("follow_px", 90)) + 1.5 * t["r"]
        side0 = self.tpl.shape[0]
        f = 2 if side0 >= 32 else 1                 # big ball: search at half size (4x less work)
        big = int(round(side0 * max(self.SCALES)))
        x0 = int(max(0, t["x"] - reach - big / 2))
        y0 = int(max(0, t["y"] - reach - big / 2))
        x1 = int(min(w, t["x"] + reach + big / 2))
        y1 = int(min(h, t["y"] + reach + big / 2))
        region = bgr[y0:y1, x0:x1]
        if f > 1:
            region = cv2.resize(region, ((x1 - x0) // f, (y1 - y0) // f), interpolation=cv2.INTER_AREA)
        best = (-1.0, 0, 0, 0)
        for k in self.SCALES:
            side = int(round(side0 * k / f))
            if side < 8 or region.shape[0] <= side or region.shape[1] <= side:
                continue
            tp = cv2.resize(self.tpl, (side, side), interpolation=cv2.INTER_AREA)
            res = cv2.matchTemplate(region, tp, cv2.TM_CCOEFF_NORMED)
            _, mx, _, loc = cv2.minMaxLoc(res)
            if mx > best[0]:
                best = (mx, x0 + (loc[0] + side / 2) * f, y0 + (loc[1] + side / 2) * f, self.tpl_r * k)
        score, x, y, r = best
        self.score = round(float(score), 2)
        if score < float(p.get("follow_min", 0.6)):
            return
        cm = self.colour_match(bgr, x, y, r)
        if cm is not None and cm < float(p.get("follow_colour", 0.7)):
            self.score = round(min(score, cm), 2)
            return                                  # same pattern, wrong colours: not the ball
        if any(z[0] <= x <= z[2] and z[1] <= y <= z[3] for z in zones):
            return
        t["vx"] = 0.5 * t["vx"] + 0.5 * (x - t["x"])
        t["vy"] = 0.5 * t["vy"] + 0.5 * (y - t["y"])
        t["x"], t["y"], t["r"] = x, y, r
        Z = None
        if depth is not None:
            yy, xx = int(min(h - 1, max(0, y))), int(min(w - 1, max(0, x)))
            rr = max(2, int(r * 0.4))
            core = depth[max(0, yy - rr):yy + rr, max(0, xx - rr):xx + rr]
            core = core[core > 0]
            if core.size >= 6:
                Z = float(np.median(core))
        if Z is not None:
            t["Z"], t["Z_t"] = Z, now
        t["src"], t["miss"], t["seen"] = "follow", 0, now
        t["hits"] += 1
        if score >= 0.8 and now - self.tpl_t > 0.5:
            self._learn(bgr, t, now)                # very sure: keep up with size / light changes


class Tracker:
    """Keeps an id on each ball from frame to frame (constant-velocity guess)."""

    def __init__(self):
        self.tracks = {}
        self.next_id = 1

    def update(self, dets, confirm, now):
        tracks = list(self.tracks.values())
        used, tdone, pairs = set(), set(), []
        for ti, t in enumerate(tracks):
            px, py = t["x"] + t["vx"], t["y"] + t["vy"]
            gate = 0.8 * t["r"] + 30 + 0.5 * math.hypot(t["vx"], t["vy"])
            for di, d in enumerate(dets):
                dist = math.hypot(px - d["x"], py - d["y"])
                if dist < gate and 0.5 < d["r"] / max(t["r"], 1) < 2.0:
                    pairs.append((dist / gate, ti, di))
        pairs.sort()
        for _, ti, di in pairs:
            if ti in tdone or di in used:
                continue
            tdone.add(ti)
            used.add(di)
            t, d = tracks[ti], dets[di]
            a = 0.6
            t["vx"] = 0.5 * t["vx"] + 0.5 * (d["x"] - t["x"])
            t["vy"] = 0.5 * t["vy"] + 0.5 * (d["y"] - t["y"])
            for key in ("x", "y", "r"):
                t[key] = a * d[key] + (1 - a) * t[key]
            for key in ("Z", "D"):
                if d[key] is not None:
                    t[key] = d[key] if t[key] is None else a * d[key] + (1 - a) * t[key]
                    t[key + "_t"] = now
            t["color"], t["cover"], t["src"] = d["color"], d["cover"], d.get("src", "")
            t["hits"] += 1
            t["miss"] = 0
            t["seen"] = now
        for ti, t in enumerate(tracks):
            if ti not in tdone:
                t["miss"] += 1
                t["x"] += t["vx"]
                t["y"] += t["vy"]
                t["vx"] *= 0.5
                t["vy"] *= 0.5
                if t["miss"] > 8:
                    del self.tracks[t["id"]]
        for di, d in enumerate(dets):
            if di not in used:
                tid = self.next_id
                self.next_id += 1
                self.tracks[tid] = {"id": tid, "x": d["x"], "y": d["y"], "r": d["r"], "vx": 0.0, "vy": 0.0,
                                    "Z": d["Z"], "D": d["D"], "Z_t": now if d["Z"] else 0,
                                    "D_t": now if d["D"] else 0, "color": d["color"], "cover": d["cover"],
                                    "src": d.get("src", ""), "hits": 1, "miss": 0, "seen": now}
        # two tracks on the same ball: keep the older one
        alive = sorted(self.tracks.values(), key=lambda t: -t["hits"])
        for i, t in enumerate(alive):
            for o in alive[:i]:
                if o["id"] in self.tracks and math.hypot(o["x"] - t["x"], o["y"] - t["y"]) < max(o["r"], t["r"]):
                    self.tracks.pop(t["id"], None)
                    break
        for t in self.tracks.values():
            t["conf"] = t["hits"] >= confirm
            if t["Z"] is not None and now - t.get("Z_t", 0) > 0.6:
                t["Z"] = None              # depth went away (too close): don't use an old value
        return self.tracks


class VisionRunner:
    """Pulls camera frames, detects, tracks, and renders the debug views."""

    def __init__(self, camera, params, overlay_info):
        self.cam = camera
        self.det = Detector(params)
        self.trk = Tracker()
        self.follow = LockFollower()
        self.overlay_info = overlay_info      # callable -> dict(locked, pickup, state, msg)
        self.lock = threading.Lock()
        self.latest = None                    # dict with frame, depth, cands, tracks, edges, t, seq
        self.proc_ms = 0.0
        self.running = True
        self.snap_dir = None
        self.mode = "balls"                   # "line": competition line following (no ball detection)
        self.line = linevision.LineVision()

    def start(self):
        threading.Thread(target=self._run, daemon=True, name="vision").start()
        return self

    def set_params(self, params):
        p = dict(self.det.p)
        for k, v in params.items():
            if k not in DEFAULTS:
                continue
            ref = DEFAULTS[k]
            if isinstance(ref, list):
                p[k] = [list(map(float, z))[:4] for z in v if len(z) >= 4]
            elif isinstance(ref, bool):
                p[k] = bool(v)
            elif isinstance(ref, int):
                p[k] = int(float(v))
            elif isinstance(ref, float):
                p[k] = float(v)
            else:
                p[k] = str(v)
        self.det.p = p

    def _run(self):
        seq = 0
        while self.running:
            f = self.cam.wait_frame(seq, timeout=1.0)
            if f is None or f[3] == seq:
                continue
            bgr, depth, t, seq = f
            K = self.cam.K
            if K is None:
                continue
            t0 = time.time()
            if self.mode == "line":
                try:
                    obs = self.line.process(bgr, depth, K, t, seq)
                except Exception as e:
                    log.exception("line vision failed: %s", e)
                    continue
                self.proc_ms = 0.8 * self.proc_ms + 0.2 * (time.time() - t0) * 1000
                with self.lock:
                    self.latest = {"bgr": bgr, "depth": depth, "cands": [], "tracks": {}, "edges": None,
                                   "t": t, "seq": seq, "K": K, "line": obs}
                continue
            try:
                cands, edges = self.det.detect(bgr, depth, K, [(q["x"] + q["vx"], q["y"] + q["vy"], q["r"])
                                                               for q in self.trk.tracks.values() if q.get("conf")])
                tracks = self.trk.update([c for c in cands if c["ok"]], int(self.det.p["confirm"]), t)
                self._follow(bgr, depth, t)
                tracks = {k: dict(v) for k, v in tracks.items()}
            except Exception as e:
                log.exception("vision failed: %s", e)
                continue
            self.proc_ms = 0.8 * self.proc_ms + 0.2 * (time.time() - t0) * 1000
            with self.lock:
                self.latest = {"bgr": bgr, "depth": depth, "cands": cands, "tracks": tracks,
                               "edges": edges, "t": t, "seq": seq, "K": K}

    def _follow(self, bgr, depth, now):
        """The locked ball: keep it by its look when the detector missed it this frame."""
        try:
            info = self.overlay_info() if self.overlay_info else {}
        except Exception:
            info = {}
        h, w = bgr.shape[:2]
        zones = [(z[0] * w, z[1] * h, z[2] * w, z[3] * h) for z in self.det.p.get("ignore", [])]
        try:
            self.follow.update(bgr, depth, self.trk.tracks, (info or {}).get("locked"), now, self.det.p, zones)
        except Exception as e:
            log.warning("lock follower: %s", e)

    def similar(self, x, y, r):
        """Does the spot (x, y as 0..1, r in pixels) in the latest frame look like the locked
        ball? 0..1, None when there is no picture of it yet."""
        s = self.snapshot()
        if s is None:
            return None
        h, w = s["bgr"].shape[:2]
        try:
            return self.follow.similarity(s["bgr"], x * w, y * h, r)
        except Exception:
            return None

    # ---- public helpers -------------------------------------------------
    def finder_info(self):
        """For the page: who looks for the balls, how long the network needs, why it can't."""
        d = self.det
        return {"finder": d.finder(), "ai_ms": round(d.ai.ms, 1) if d.ai else None, "ai_err": d.ai_err}

    def snapshot(self):
        with self.lock:
            return self.latest

    def targets(self):
        s = self.snapshot()
        if not s:
            return [], None
        h, w = s["bgr"].shape[:2]
        out = []
        for t in s["tracks"].values():
            if not t["conf"] or t["miss"] > 2:
                continue
            out.append(self.describe(t, w, h, s["K"]))
        out.sort(key=lambda d: d["dist"] if d["dist"] is not None else 9e9)
        return out, (w, h)

    def describe(self, t, w, h, K):
        dist = self.distance(t, K)
        return {"id": t["id"], "x": round(t["x"] / w, 4), "y": round(t["y"] / h, 4), "r": round(t["r"], 1),
                "dist": None if dist is None else round(dist), "depth": t["Z"] is not None,
                "diam": None if t["D"] is None else round(t["D"]), "color": t["color"],
                "cover": round(t["cover"], 2), "miss": t["miss"], "src": t.get("src", "")}

    def distance(self, t, K):
        """Distance (mm, along the optical axis, to the front of the ball)."""
        if t["Z"] is not None:
            return t["Z"]
        D = t["D"] or self.det.p["nominal_diam_mm"]
        return K[0] * D / (2 * max(t["r"], 1)) - D / 2

    def line_length(self):
        """The length of the black line in view, as drawn in the picture: {"mm", "to": crossing | end | view}, or None."""
        s = self.snapshot()
        if not s or s.get("line") is None:
            return None
        r = self.line.ruler(s["bgr"], s["K"], s["seq"])
        return {"mm": round(r["mm"]), "to": r["to"]} if r else None

    # ---- drawing --------------------------------------------------------
    def render(self, view="overlay", show_all=False, quality=70, size=None):
        s = self.snapshot()
        if s is None:
            img = np.zeros((self.cam.h, self.cam.w, 3), np.uint8)
            cv2.putText(img, self.cam.status[:60], (16, self.cam.h // 2), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                        (180, 180, 180), 1, cv2.LINE_AA)
            return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])[1].tobytes()
        bgr, depth = s["bgr"], s["depth"]
        h, w = bgr.shape[:2]
        info = {}
        if s.get("line") is not None:
            try:
                info = self.overlay_info() or {}
            except Exception:
                info = {}
            ld = info["line_draw"] = dict(info.get("line_draw") or {})
            if view in ("cal", "overlay") and "not running" in (ld.get("hud") or ""):       # calibrating: how long the line in view is
                ld.update(ruler=self.line.ruler(bgr, s["K"], s["seq"]), ruler_text=not size)
        if view in ("line", "cal") or (view == "edges" and s.get("edges") is None):    # cal: with everything that counts as green or red
            img = self.line.render(dict(info.get("line_draw") or {}, colours=view == "cal"), scale=3) if s.get("line") is not None else \
                cv2.putText(np.zeros((240, 300, 3), np.uint8), "line view off", (60, 120),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1)
            if size:
                img = cv2.resize(img, size, interpolation=cv2.INTER_AREA)
            return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])[1].tobytes()
        if view == "depth":
            d = np.clip(depth.astype(np.float32), 0, 1500) / 1500 * 255
            img = cv2.applyColorMap(d.astype(np.uint8), cv2.COLORMAP_TURBO)
            img[depth == 0] = (0, 0, 0)
        elif view == "edges":
            img = cv2.cvtColor(s["edges"], cv2.COLOR_GRAY2BGR)
        else:
            img = bgr.copy()
        if view != "raw":
            if s.get("line") is not None:
                self.line.draw_overlay(img, info.get("line_draw"))
                hud = f"{self.cam.fps_meas:4.1f} fps  line {self.proc_ms:4.1f} ms  " + \
                    ((info.get("line_draw") or {}).get("hud") or "")
                _label(img, hud[:90], 6, 20, (20, 20, 20))
            else:
                self._draw(img, s, show_all, w, h)
        if size:                                   # small preview for the robot's own screen
            img = cv2.resize(img, size, interpolation=cv2.INTER_AREA)
        return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])[1].tobytes()

    def _draw(self, img, s, show_all, w, h):
        info = self.overlay_info() or {}
        locked = info.get("locked")
        font = cv2.FONT_HERSHEY_SIMPLEX
        cv2.line(img, (w // 2, h // 2 - 8), (w // 2, h // 2 + 8), (120, 120, 120), 1)
        cv2.line(img, (w // 2 - 8, h // 2), (w // 2 + 8, h // 2), (120, 120, 120), 1)
        pk = info.get("pickup")
        if pk:
            px, py = int(pk["u"] * w), int(pk["v"] * h)
            cv2.drawMarker(img, (px, py), (255, 0, 255), cv2.MARKER_TILTED_CROSS, 18, 2)
            cv2.putText(img, "pickup", (px + 10, py - 8), font, 0.45, (255, 0, 255), 1, cv2.LINE_AA)
        if show_all:
            for z in self.det.p.get("ignore", []):
                cv2.rectangle(img, (int(z[0] * w), int(z[1] * h)), (int(z[2] * w), int(z[3] * h)), (90, 90, 90), 1)
                cv2.putText(img, "ignored", (int(z[0] * w) + 3, int(z[1] * h) + 13), font, 0.4, (160, 160, 160), 1, cv2.LINE_AA)
            for c in s["cands"]:
                if not c["ok"]:
                    cv2.circle(img, (int(c["x"]), int(c["y"])), int(c["r"]), (110, 110, 110), 1, cv2.LINE_AA)
                    cv2.putText(img, c["why"], (int(c["x"] - c["r"]), int(c["y"] - c["r"] - 4)), font, 0.4,
                                (200, 200, 200), 1, cv2.LINE_AA)
        for t in s["tracks"].values():
            if t["miss"] > 2:
                continue
            x, y, r = int(t["x"]), int(t["y"]), int(t["r"])
            if not t["conf"]:
                cv2.circle(img, (x, y), r, (0, 200, 255), 1, cv2.LINE_AA)
                continue
            col = COLORS.get(t["color"], (0, 255, 0))
            is_locked = locked == t["id"]
            if is_locked:
                cv2.circle(img, (x, y), r + 6, (46, 90, 255), 3, cv2.LINE_AA)
                cv2.line(img, (x - r - 14, y), (x - r - 2, y), (46, 90, 255), 2)
                cv2.line(img, (x + r + 2, y), (x + r + 14, y), (46, 90, 255), 2)
                cv2.line(img, (x, y - r - 14), (x, y - r - 2), (46, 90, 255), 2)
                cv2.line(img, (x, y + r + 2), (x, y + r + 14), (46, 90, 255), 2)
            cv2.circle(img, (x, y), r, (0, 255, 120), 2, cv2.LINE_AA)
            cv2.circle(img, (x, y), 2, col, -1)
            dist = self.distance(t, s["K"])
            label = f"#{t['id']} {t['color']} {dist / 10:.0f}cm" + ("" if t["Z"] is not None else "~")
            if t["D"]:
                label += f" D{t['D']:.0f}"
            _label(img, label, x - r, y - r - 8 if y - r - 8 > 16 else y + r + 18,
                   (46, 90, 255) if is_locked else (30, 30, 30))
        hud = f"{self.cam.fps_meas:4.1f} fps  vision {self.proc_ms:4.1f} ms"
        if info.get("state") and info["state"] != "idle":
            hud += f"   {info['state'].upper()}"
        fl = getattr(self.det, "floor_info", None)
        if fl:
            hud += f"   floor: cam {fl['cam_height_mm']} mm high, {fl['pitch_deg']} deg down"
        _label(img, hud, 6, 20, (20, 20, 20))
