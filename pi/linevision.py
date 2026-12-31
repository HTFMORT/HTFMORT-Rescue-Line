"""
What the camera sees of the competition field (RoboCup Junior Rescue Line), per frame.

The colour picture is warped into a bird's-eye MAP of the floor in front of the
robot, in robot coordinates (millimetres):

        x = to the right, y = forward, origin = on the floor between the tracks
            (the point the robot turns around)

so the camera sitting to the side and looking down at an angle does not matter
any more, once its position and angle are set (cfg "line": cam_x_mm, cam_y_mm,
cam_h_mm, pitch_deg, roll_deg, yaw_deg; the page's "Calibrate on a straight line"
measures pitch, yaw and the sideways offset).

In the map it finds:
  line      the black line the robot is on (the piece that starts at the bottom
            of the map closest to where it was last frame), and where it leaves the
            box in front of the robot: ahead / left / right ("exits"). Each exit has a
            steering target: a point along the line, look_mm from the bottom.
            No exit = the line ends in view ("end"); black farther ahead in the same
            direction = probably a gap.
  markers   green squares (25 mm). "before" = black line just beyond it (it belongs
            to the coming intersection), "after" = black just behind it (ignore).
            side L/R = which side of the line it is on.
  red       red strip across the path (goal).
  silver    grey/shiny band across the path where the line ends (evacuation zone).
  obstacle  from the depth image: something taller than obst_h_mm right in front. Sorted into
            "obstacle" (on the line: go round it) and "wall" / "aside" (wider than a tile, or
            the line doesn't lead into it, or white when the floor in front can't be seen):
            ignored, the line turns away from those.
"""
import collections
import heapq
import logging
import math
import time

import cv2
import numpy as np

log = logging.getLogger("linevision")

GREEN_TOP = 88                 # highest hue (0-179) that can be a green square
DEFAULTS = {
    # camera position in robot coordinates (mm) and angles (deg)
    "cam_x_mm": 70.0,          # to the right of the robot's centre line
    "cam_y_mm": 30.0,          # in front of the turning centre (simulator; the real robot: 136, from the v14 CAD,
                               # set once by server.py; Calibrate can't measure it)
    "cam_h_mm": 190.0,         # lens height above the floor (the depth camera measured ~191 mm)
    "pitch_deg": 55.0,         # looking down (0 = straight ahead, 90 = straight down)
    "roll_deg": 0.0,
    "yaw_deg": 0.0,            # + = camera turned to the right
    "front_mm": 120.0,         # front edge of the robot (y), for obstacle distances
    # bird's-eye map
    "map_x_mm": 200.0,         # half width
    "map_y0_mm": 40.0,         # nearest floor in the map
    "map_y1_mm": 380.0,        # farthest
    "mm_px": 4.0,
    "mask_y_mm": 0.0,          # floor nearer than this is hidden by the robot itself: ignored
    "box_x_mm": 90.0,          # exits are looked for in this box: +-box_x ...
    "box_y_mm": 170.0,         # ... and this far from the nearest visible floor
    "entry_mm": 50.0,          # the bottom strip of the map where the line under the robot starts
    "look_mm": 60.0,           # steering target: this far along the line from the bottom
    # colours (OpenCV HSV: H 0-180, S/V 0-255)
    "black_ratio": 0.50,       # black = darker than this share of the floor's brightness ...
    "black_max_v": 120,        # ... and darker than this
    "green_h": [35, 95],
    "green_s": 60,
    "green_v": 35,
    "red_h": [-10, 8],         # hue from .. to, negative = below 180 (red lies on both ends of the scale)
    "red_s": 90,
    "red_v": 50,
    "red_min_w_mm": 110,       # a red strip at least this wide across the path = goal
    "silver": True,            # look for the silver strip (evacuation zone entrance)
    "silver_s": 50,            # silver = less colour than this ...
    "silver_hi": 0.88,         # ... and darker than this share of the floor's brightness (or shining)
    # obstacles (depth image)
    "obstacle": True,
    "obst_h_mm": 90,           # taller than this (obstacles are >= 15 cm; ramps stay below)
    "obst_mm": 110,            # closer than this to the robot's front
    "obst_half_w_mm": 100,     # corridor half width
    "obst_min_px": 10,         # this many depth points (every 4th pixel) make an obstacle
    # obstacle or wall? (rules: obstacles sit on the line, max one tile; the line stays >= 10 cm
    # from walls and from obstacles that aren't on the robot's path)
    "obst_wall_w_mm": 350,     # a tall thing wider than this is a wall
    "obst_line_mm": 70,        # the line reaches to within this of its foot: it's on the path
    "obst_white_s": 50,        # can't see the floor in front of it: white (saturation below this) = wall
}

SIDE_NAME = {1: "top", 2: "left", 3: "right"}



def _dp(P, tol):
    """Douglas-Peucker: indexes of the points kept so the polyline stays within tol of P."""
    n = len(P)
    if n < 3:
        return list(range(n))
    keep = [0, n - 1]
    stack = [(0, n - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        d = P[b] - P[a]
        L = float(np.hypot(d[0], d[1]))
        q = P[a + 1:b] - P[a]
        dist = np.abs(q[:, 0] * d[1] - q[:, 1] * d[0]) / L if L > 1e-6 else np.hypot(q[:, 0], q[:, 1])
        k = int(np.argmax(dist))
        if dist[k] > tol:
            keep.append(a + 1 + k)
            stack += [(a, a + 1 + k), (a + 1 + k, b)]
    return sorted(keep)

def solidity(m, s, edge=None):
    """Share of the piece m (map pixels, s mm each) that is as solid as the line's tape (about 19 mm wide).
    The line: 0.6 .. 1. Printed letters and the seams of the tiles: 0 .. 0.4, their strokes are thinner.
    edge: pixels outside the view; given, a piece cut off by it isn't taken for thin there."""
    ys, xs = np.nonzero(m)
    if not len(ys):
        return 0.0
    r0, r1, c0, c1 = max(0, ys.min() - 3), ys.max() + 4, max(0, xs.min() - 3), xs.max() + 4
    p = m[r0:r1, c0:c1]
    q = p if edge is None else p | edge[r0:r1, c0:c1]
    dt = cv2.distanceTransform(np.pad(q, 1).astype(np.uint8), cv2.DIST_L2, 5)[1:-1, 1:-1] * s
    core = (dt >= 8.5) & p
    if not core.any():
        return 0.0
    d2 = cv2.distanceTransform((~core).astype(np.uint8), cv2.DIST_L2, 5) * s
    return float(((d2 <= 8.5) & p).sum() / p.sum())


def fnum(c, k):
    return float(c.get(k, DEFAULTS[k]))


class Geometry:
    """Camera <-> floor, and the bird's-eye map grid. Rebuilt when the settings change."""

    KEYS = ("cam_x_mm", "cam_y_mm", "cam_h_mm", "pitch_deg", "roll_deg", "yaw_deg", "map_x_mm",
            "map_y0_mm", "map_y1_mm", "mm_px", "mask_y_mm", "box_x_mm", "box_y_mm", "entry_mm")

    @classmethod
    def key(cls, c, K, size):
        return tuple(fnum(c, k) for k in cls.KEYS) + tuple(round(float(x), 2) for x in K) + tuple(size)

    def __init__(self, c, K, size):
        self.K = [float(x) for x in K]
        self.w, self.h = size
        th, ph, ps = (math.radians(fnum(c, k)) for k in ("pitch_deg", "roll_deg", "yaw_deg"))
        xc = np.array([1.0, 0.0, 0.0])
        yc = np.array([0.0, -math.sin(th), -math.cos(th)])       # image down
        zc = np.array([0.0, math.cos(th), -math.sin(th)])         # optical axis
        xr = math.cos(ph) * xc + math.sin(ph) * yc
        yr = -math.sin(ph) * xc + math.cos(ph) * yc
        Rz = np.array([[math.cos(ps), math.sin(ps), 0.0], [-math.sin(ps), math.cos(ps), 0.0], [0.0, 0.0, 1.0]])
        self.R = Rz @ np.column_stack([xr, yr, zc])                # camera -> robot
        self.C = np.array([fnum(c, "cam_x_mm"), fnum(c, "cam_y_mm"), fnum(c, "cam_h_mm")])
        s = self.s = fnum(c, "mm_px")
        mx, y0, y1 = fnum(c, "map_x_mm"), fnum(c, "map_y0_mm"), fnum(c, "map_y1_mm")
        W, H = int(round(2 * mx / s)), int(round((y1 - y0) / s))
        self.W, self.H = W, H
        self.xs = (-mx + (np.arange(W) + 0.5) * s).astype(np.float32)
        self.ys = (y1 - (np.arange(H) + 0.5) * s).astype(np.float32)
        X, Y = np.meshgrid(self.xs, self.ys)
        self.X, self.Y = X, Y
        u, v, ok = self.floor_to_image(X, Y)
        valid = ok & (Y >= fnum(c, "mask_y_mm"))
        self.mapx = np.where(valid, u, -10).astype(np.float32)
        self.mapy = np.where(valid, v, -10).astype(np.float32)
        self.valid = valid
        near_rows = valid & (np.abs(X) <= 60)
        if not near_rows.any():
            near_rows = valid
        self.y_near = float(Y[near_rows].min()) if near_rows.any() else y0
        # the box in front of the robot where exits are looked for, and its edges
        bx, by, en = fnum(c, "box_x_mm"), fnum(c, "box_y_mm"), fnum(c, "entry_mm")
        roi = valid & (np.abs(X) <= bx) & (Y <= self.y_near + by)
        self.roi = roi
        self.entry = roi & (Y <= self.y_near + en)
        pad = np.pad(roi, 1, constant_values=False)
        up = ~pad[:-2, 1:-1] & roi
        down = ~pad[2:, 1:-1] & roi
        left = ~pad[1:-1, :-2] & roi
        right = ~pad[1:-1, 2:] & roi
        side = np.zeros((H, W), np.uint8)
        side[down] = 4
        side[right] = 3
        side[left] = 2
        side[up] = 1
        self.side = side                     # 1 top, 2 left, 3 right, 4 bottom (entry pixels never count as exits)
        self.box_top = self.y_near + by

    # ---- projections
    def floor_to_image(self, X, Y):
        fx, fy, cx, cy = self.K
        P = np.stack([np.asarray(X, np.float64) - self.C[0], np.asarray(Y, np.float64) - self.C[1],
                      np.full(np.shape(X), -self.C[2])], -1)
        Pc = P @ self.R                      # = (R^T P^T)^T
        z = Pc[..., 2]
        with np.errstate(divide="ignore", invalid="ignore"):
            u = cx + fx * Pc[..., 0] / z
            v = cy + fy * Pc[..., 1] / z
        ok = (z > 30) & (u >= 0) & (u <= self.w - 1) & (v >= 0) & (v <= self.h - 1)
        return u, v, ok

    def image_to_floor(self, u, v):
        fx, fy, cx, cy = self.K
        d = np.stack([(np.asarray(u, np.float64) - cx) / fx, (np.asarray(v, np.float64) - cy) / fy,
                      np.ones(np.shape(u))], -1) @ self.R.T
        with np.errstate(divide="ignore", invalid="ignore"):
            t = -self.C[2] / d[..., 2]
        ok = d[..., 2] < -1e-3
        return self.C[0] + t * d[..., 0], self.C[1] + t * d[..., 1], ok

    def depth_points(self, depth, step=4):
        """Depth image -> robot coordinates (X, Y, height) of every step-th pixel."""
        fx, fy, cx, cy = self.K
        Z = depth[::step, ::step].astype(np.float32)
        gh, gw = Z.shape
        u = (np.arange(gw, dtype=np.float32) * step - cx) / fx
        v = (np.arange(gh, dtype=np.float32) * step - cy) / fy
        Pc = np.stack([u[None, :] * Z, v[:, None] * Z, Z], -1)
        P = Pc @ self.R.T.astype(np.float32) + self.C.astype(np.float32)
        ok = (Z > 80) & (Z < 1500)
        return P[..., 0], P[..., 1], P[..., 2], ok

    def px(self, x, y):
        """mm -> map pixel (col, row)."""
        return (x - self.xs[0]) / self.s, (self.ys[0] - y) / self.s


class FloorMotion:
    """How far the robot really drove (mm), from two pictures of the floor: tape, print, seams and creases come
    closer. The gyro says how much it turned. For when no track encoder counts: reckoned from the motor power it was
    wrong by up to 80 mm behind a turn, when the tracks hardly moved (Dec 26, 2026, 22:19)."""

    EDGE, LEAST = 0.012, 0.2      # weaker edges don't count; least amount of edges in view

    def __init__(self):
        self.key = None
        self.g = None
        self.sure, self.en = False, 0.0                       # the last match: many clear edges, fitting well

    @staticmethod
    def prep(V, valid):
        """What tells the way driven: edges across it (how much brighter the floor gets going forward). Lighting and
        lines along the way fall out: from those alone it would seem to stand still."""
        v, m = V.astype(np.float32), valid.astype(np.float32)
        mean = cv2.blur(v * m, (17, 17)) / np.maximum(cv2.blur(m, (17, 17)), 0.05)
        er = cv2.erode(valid.astype(np.uint8), np.ones((7, 7), np.uint8)).astype(np.float32)
        d = cv2.GaussianBlur(np.clip((v - mean) / np.maximum(mean, 20), -0.35, 0.35), (3, 3), 0)
        e = cv2.Sobel(d, cv2.CV_32F, 0, 1, ksize=3) / 8
        return np.sign(e) * np.maximum(np.abs(e) - FloorMotion.EDGE, 0) * er, er

    def _score(self, img, mask, rot, d):
        g = self.g
        a, h = math.radians(rot), math.radians(rot / 2)
        ca, sa = math.cos(a), math.sin(a)
        # a floor point (X, Y) seen now was at (px, py) in the key picture
        px = self.X * ca + self.Y * sa + d * math.sin(h)
        py = self.Y * ca - self.X * sa + d * math.cos(h)
        u, v = ((px - self.x0) / g.s).astype(np.float32), ((self.y0 - py) / g.s).astype(np.float32)
        ok = (cv2.remap(self.key[1], u, v, cv2.INTER_LINEAR) > 0.9) & (mask > 0)
        if int(ok.sum()) < 700:
            return -1.0
        p, q = cv2.remap(self.key[0], u, v, cv2.INTER_LINEAR)[ok], img[ok]
        pp, qq = float((p * p).sum()), float((q * q).sum())
        if min(pp, qq) < self.LEAST:
            return -1.0                                       # hardly any edges: can't tell
        self.en = min(pp, qq)
        return float((p * q).sum() / math.sqrt(pp * qq))

    def match(self, g, img, mask, rot, guess):
        """mm driven since the key picture, or None when the floor doesn't show it (nothing but a straight line in
        view, too blurred). rot = degrees turned right since then, guess = what the motor power says."""
        if self.g is not g:
            self.g = g
            self.X, self.Y = np.meshgrid(np.asarray(g.xs, np.float32), np.asarray(g.ys, np.float32))
            self.x0, self.y0 = float(g.xs[0]), float(g.ys[0])
        lo, hi = min(-10.0, guess * 1.3 - 10), max(16.0, guess * 1.6 + 16)
        sc = {}

        def score(d):
            d = round(d, 1)
            if d not in sc:
                sc[d] = self._score(img, mask, rot, d)
            return sc[d]
        n = int((hi - lo) / 4) + 1
        best = max((lo + 4 * i for i in range(n)), key=score)
        if not lo + 2 < best < lo + 4 * (n - 1) - 2:
            return None                                       # at the edge: it may be outside
        best = max((best - 2, best, best + 2), key=score)
        a, b, c = score(best - 2), score(best), score(best + 2)
        if b < 0.55 or a < -0.99 or c < -0.99 or b - max(score(best - 9), score(best + 9)) < 0.04:
            return None
        self.sure = b >= 0.8 and self._score(img, mask, rot, best) > 0 and self.en >= 1.0
        q = a - 2 * b + c
        return best + ((a - c) / q if q < 0 else 0.0)


class LineVision:
    def __init__(self, cfg=None):
        self.cfg = dict(DEFAULTS)
        if cfg:
            self.set_cfg(cfg)
        self.geo = None
        self.geo_key = None
        self.pred_x = 0.0          # where the line under the robot was last frame (mm)
        self.self_mask = None      # image areas that are the robot itself (learned at the run start)
        self.learn_frames = 0
        self.last = None
        self.colours = None        # (green, red) of the last map, for the Calibration page
        self._rul = (None, None, None)                 # ruler(): (picture number, its result, its own geometry)
        self._rul_next = 0.0
        self.floors = collections.deque(maxlen=4)      # (seq, floor picture, mask) for FloorMotion

    def set_cfg(self, cfg):
        c = dict(DEFAULTS)
        c.update({k: v for k, v in cfg.items() if k in DEFAULTS})
        self.cfg = c

    def reset_track(self, x=0.0):
        self.pred_x = float(x)

    def learn_self(self, frames=8):
        """Next frames: tall things right in front of the robot are the robot itself (claw...)."""
        self.self_mask = None
        self.learn_frames = frames

    def geometry(self, K, size):
        key = Geometry.key(self.cfg, K, size)
        if key != self.geo_key:
            self.geo = Geometry(self.cfg, K, size)
            self.geo_key = key
        return self.geo

    # ------------------------------------------------------------------ frame
    def process(self, bgr, depth, K, t=0.0, seq=0):
        c = self.cfg
        h, w = bgr.shape[:2]
        g = self.geometry(K, (w, h))
        s = g.s
        obs = {"t": t, "seq": seq, "y_near": g.y_near, "box_top": g.box_top, "line": False, "entry": False,
               "exits": [], "end": None, "gap": None, "markers": [], "red": None, "silver": None,
               "obstacle": None, "free": None, "ang": None, "entry_x": None, "target": None, "stem": None}
        if depth is not None and self.learn_frames > 0:
            self._learn_self(depth, g)
        bird = cv2.remap(bgr, g.mapx, g.mapy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        valid = g.valid
        if self.self_mask is not None:
            sm = cv2.remap(self.self_mask, g.mapx / 4, g.mapy / 4, cv2.INTER_NEAREST)
            valid = valid & (sm == 0)
        hsv = cv2.cvtColor(bird, cv2.COLOR_BGR2HSV)
        H, S, V = hsv[..., 0], hsv[..., 1], hsv[..., 2]
        self.floors.append((seq,) + FloorMotion.prep(V, valid))
        Vb = cv2.medianBlur(V, 3)
        if valid.sum() < 50:
            obs["ok"] = False
            self.last = (obs, bird, None)
            return obs
        row_floor, glob = self._row_floor(g, Vb, valid)
        thr = np.minimum(fnum(c, "black_max_v"), fnum(c, "black_ratio") * row_floor)[:, None]
        obs["floor_v"] = round(glob, 1)
        green = valid & self._is_green(H, S, V)
        red = valid & self._is_red(H, S, V)
        colour = cv2.dilate((green | red).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        black = valid & (Vb < thr) & ~colour
        self._colour = colour
        black = cv2.morphologyEx(black.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)) > 0
        black &= valid
        obs["ok"] = True

        n, lab, stats, _ = cv2.connectedComponentsWithStats(black.astype(np.uint8), connectivity=8)
        X, Y = g.X, g.Y
        # ---- the line under the robot
        best, best_d, best_x = 0, 1e9, None
        if n > 1:
            el = lab[g.entry]
            ex = X[g.entry]
            for i in range(1, n):
                sel = el == i
                cnt = int(sel.sum())
                if cnt < 3:
                    continue
                mxv = float(ex[sel].mean())
                d = abs(mxv - self.pred_x)
                if d < best_d and stats[i, cv2.CC_STAT_AREA] >= 25 and solidity(lab == i, s, ~valid) < 0.3:
                    continue                                   # printed letters, a tile seam: not the line
                if d < best_d:
                    best, best_d, best_x = i, d, mxv
        if best and best_d <= 110:
            obs["line"] = obs["entry"] = True
            obs["entry_x"] = best_x
            obs["solid"] = round(solidity(lab == best, s), 2)
            self.pred_x = 0.5 * self.pred_x + 0.5 * best_x
            self._trace_line(obs, g, lab == best, lab, n, stats, best)
            try:
                self._route(obs, g, lab == best, black)
            except Exception as e:                       # never let the extra look ahead break the line
                obs["route"] = None
                obs["route_err"] = str(e)
        elif n > 1:
            # not under the robot: the closest piece of line in view (after a gap, a turn...)
            near, near_d, near_pt = 0, 1e9, None
            for i in range(1, n):
                if stats[i, cv2.CC_STAT_AREA] * s * s < 400:          # < ~ 2 x 1 cm
                    continue
                m = lab == i
                if solidity(m, s) < 0.5:
                    continue                                          # printed letters, a tile seam
                dx, dy = X[m] - self.pred_x, Y[m] - g.y_near
                dd = np.hypot(dx, dy)
                j = int(np.argmin(dd))
                if dd[j] < near_d:
                    near, near_d, near_pt = i, float(dd[j]), (float(X[m][j]), float(Y[m][j]))
            if near:
                obs["line"] = True
                obs["target"] = near_pt
                m = lab == near
                k = max(1, int(m.sum()) // 30)
                obs["near"] = {"x": near_pt[0], "y": near_pt[1], "d": near_d,
                               "len": float(stats[near, cv2.CC_STAT_AREA] * s * s / 15.0),
                               "pts": list(zip(X[m][::k].tolist(), Y[m][::k].tolist()))}
        # ---- green squares
        obs["markers"] = self._markers(g, green, black, lab, obs, best if obs["entry"] else 0)
        self._side_from_stem(obs)
        # ---- red goal strip
        obs["red"] = self._strip(g, red, valid, fnum(c, "red_min_w_mm"), obs.get("path") if obs.get("entry") else None)
        # ---- silver strip (grey / shiny band across the path, no black line beyond)
        if c.get("silver", True):
            grey = self._is_silver(valid & ~black & ~colour, S, V, Vb, thr, row_floor)
            obs["silver"] = self._band(g, grey, valid, black)
        # ---- obstacle in front (depth)
        if depth is not None and c.get("obstacle", True):
            linem = (lab == best) if obs["entry"] else black
            obs["obstacle"], obs["free"] = self._obstacle(depth, g, bgr, linem)
        self.last = (obs, bird, black)
        self.colours = (green, red)
        return obs

    @staticmethod
    def _row_floor(g, Vb, valid):
        """Floor brightness per row (lighting changes with distance / shadows), and of the whole map."""
        vf = np.where(valid, Vb, 0).astype(np.float32)
        nvalid = valid.sum(axis=1)
        rowp = np.sort(vf, axis=1)
        idx = np.clip(g.W - 1 - (nvalid * 0.25).astype(int), 0, g.W - 1)       # 75th percentile of the valid ones
        row_floor = rowp[np.arange(g.H), idx]
        glob = float(np.percentile(Vb[valid], 75))
        row_floor = np.where(nvalid >= 6, row_floor, glob)
        return cv2.blur(row_floor.astype(np.float32).reshape(-1, 1), (1, 9)).ravel(), glob

    # ------------------------------------------------------------------ line
    def _trace_line(self, obs, g, comp, lab, n, stats, best):
        c = self.cfg
        s = g.s
        W, H = g.W, g.H
        roi = g.roi & comp
        mflat = roi.ravel().tolist()
        dist = [-1] * (W * H)
        dq = collections.deque()
        seeds = np.flatnonzero((g.entry & comp).ravel())
        if len(seeds):
            rows = seeds // W
            seeds = seeds[rows >= rows.max() - 2]          # only the nearest rows: distances count from there
        for i in seeds.tolist():
            if mflat[i]:
                dist[i] = 0
                dq.append(i)
        if not dq:
            return
        while dq:
            i = dq.popleft()
            r, col = divmod(i, W)
            d1 = dist[i] + 1
            for dr in (-1, 0, 1):
                rr = r + dr
                if rr < 0 or rr >= H:
                    continue
                base = rr * W
                for dc in (-1, 0, 1):
                    cc = col + dc
                    if (dr or dc) and 0 <= cc < W:
                        j = base + cc
                        if mflat[j] and dist[j] < 0:
                            dist[j] = d1
                            dq.append(j)
        D = np.array(dist, np.int32).reshape(H, W)
        reached = D >= 0
        side = g.side
        look = max(2, int(fnum(c, "look_mm") / s))
        ex0 = obs["entry_x"]

        def path_to(idx):
            path = [idx]
            i = idx
            while dist[i] > 0:
                r, col = divmod(i, W)
                nxt = None
                for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
                    rr, cc = r + dr, col + dc
                    if 0 <= rr < H and 0 <= cc < W and dist[rr * W + cc] == dist[i] - 1:
                        nxt = rr * W + cc
                        break
                if nxt is None:
                    break
                path.append(nxt)
                i = nxt
            return path[::-1]                 # entry -> idx

        def centre(i):
            r, col = divmod(i, W)
            r0, r1, c0, c1 = max(0, r - 3), min(H, r + 4), max(0, col - 3), min(W, col + 4)
            m = reached[r0:r1, c0:c1]
            if not m.any():
                return float(g.xs[col]), float(g.ys[r])
            return float(g.X[r0:r1, c0:c1][m].mean()), float(g.Y[r0:r1, c0:c1][m].mean())

        def target_on(path):
            k = min(len(path) - 1, look)
            return centre(path[k])

        def angle_of(path, mm=60):
            k = min(len(path) - 1, max(1, int(mm / s)))
            x0, y0 = centre(path[0])
            x1, y1 = centre(path[k])
            return math.degrees(math.atan2(x1 - x0, max(1e-3, y1 - y0))) if k > 0 else 0.0

        # exits: where the line leaves the box (not at the bottom)
        exits = []
        # (a branch leaving through the side of the view low down, at a corner, counts too)
        ex_mask = reached & (side >= 1) & (side <= 3) & (~g.entry | (D >= int(24 / s)))
        for code in (1, 2, 3):
            idx = np.flatnonzero((ex_mask & (side == code)).ravel())
            if not len(idx):
                continue
            rows, cols = np.divmod(idx, W)
            key = cols if code == 1 else rows
            order = np.argsort(key)
            idx, key = idx[order], key[order]
            groups, cur = [], [int(idx[0])]
            for a, b, i in zip(key[:-1], key[1:], idx[1:]):
                if b - a > 2:
                    groups.append(cur)
                    cur = []
                cur.append(int(i))
            groups.append(cur)
            for gr in groups:
                best = min(gr, key=lambda i: dist[i])
                xs = [g.X.flat[i] for i in gr]
                ys = [g.Y.flat[i] for i in gr]
                p = path_to(best)
                tx, ty = target_on(p)
                exits.append({"side": SIDE_NAME[code], "x": float(np.mean(xs)), "y": float(np.mean(ys)),
                              "tx": tx, "ty": ty, "len": len(p) * s, "path": p,
                              "ang": math.degrees(math.atan2(float(np.mean(xs)) - ex0,
                                                             max(1.0, float(np.mean(ys)) - g.y_near)))})
        # merge exits that touch (a branch leaving through a corner of the box)
        merged = []
        for e in sorted(exits, key=lambda e: e["len"]):
            if any(math.hypot(e["x"] - m["x"], e["y"] - m["y"]) < 4 * s for m in merged):
                continue
            merged.append(e)
        obs["exits"] = merged
        if merged:
            st = min(merged, key=lambda e: abs(e["ang"]))
            obs["ang"] = angle_of(st["path"])
            obs["target"] = (st["tx"], st["ty"])
            obs["path"] = [centre(i) for i in st["path"][::3]]
            obs["leaves"] = st["side"]                            # where the line leaves the view
        else:
            # the line ends inside the box
            far = int(np.argmax(np.where(reached, D, -1).ravel()))
            p = path_to(far)
            ex, ey = centre(far)
            r, col = divmod(far, W)
            near_edge = not g.valid[max(0, r - 2):r + 3, max(0, col - 2):col + 3].all()
            obs["end"] = {"x": ex, "y": ey, "len": len(p) * s, "edge": bool(near_edge)}
            obs["target"] = target_on(p)
            obs["path"] = [centre(i) for i in p[::3]]
            sides = side[reached]
            nl, nr = int((sides == 2).sum()), int((sides == 3).sum())
            if nl or nr:                                          # only its last bit, in a lower corner of the view
                obs["leaves"] = "right" if nr > nl else "left"
            obs["ang"] = angle_of(p)
            # black farther on in the same direction = the line after a gap
            k0 = max(0, len(p) - 1 - int(40 / s))
            x0, y0 = centre(p[k0])
            dx, dy = ex - x0, ey - y0
            nrm = math.hypot(dx, dy)
            if nrm < 1:
                dx, dy, nrm = 0.0, 1.0, 1.0
            dx, dy = dx / nrm, dy / nrm
            other = (lab > 0) & (lab != lab.flat[far]) & g.valid
            if other.any():
                ox, oy = g.X[other] - ex, g.Y[other] - ey
                along = ox * dx + oy * dy
                lat = np.abs(ox * dy - oy * dx)
                m = (along > 8) & (along < 320) & (lat < 70)
                if m.sum() >= 4:
                    j = int(np.argmin(np.where(m, along, 1e9)))
                    obs["gap"] = {"x": float(g.X[other][j]), "y": float(g.Y[other][j]), "d": float(along[j])}
        obs["stem"] = self._stem(g, reached, ex0, obs)
        for e in obs["exits"]:
            e["pts"] = [centre(i) for i in e.pop("path")[::3]]

    def _stem(self, g, reached, ex0, obs):
        """The straight piece of line the robot is on: from the bottom of the view up to where
        the black gets much wider than a line (a crossing / T) or jumps sideways (a bend).
        Fitted as x = a + b*y (b = sideways mm per mm forward). Used near green squares, so the
        robot drives straight into the middle of the crossing instead of cutting towards a
        branch. None when less than 25 mm of it is visible (or the robot is already on the
        crossing)."""
        s = g.s
        rows = np.flatnonzero(reached.any(axis=1))
        if not len(rows):
            return None
        pts, widths = [], []
        xc, miss = float(ex0), 0
        for r in range(int(rows.max()), -1, -1):         # bottom (near) row upwards
            cols = np.flatnonzero(reached[r])
            if not len(cols):
                miss += 1
                if pts and miss > 2:
                    break
                continue
            miss = 0
            runs = np.split(cols, np.flatnonzero(np.diff(cols) > 1) + 1)
            run = min(runs, key=lambda q: abs(float(g.xs[q].mean()) - xc))
            col = getattr(self, "_colour", None)
            if col is not None and col[r, max(0, run[0] - 2):run[-1] + 3].any():
                continue                                  # next to a green square: its edge eats into the line
            x0, x1 = float(g.xs[run[0]]) - s / 2, float(g.xs[run[-1]]) + s / 2
            cx, wd = 0.5 * (x0 + x1), x1 - x0
            if abs(cx - xc) > 25:
                break                                     # jumps sideways: a bend
            if not widths and wd > 42:
                return None                               # already on the crossing
            if len(widths) >= 3 and wd > max(40.0, 1.7 * float(np.median(widths))):
                break                                     # the crossing starts here
            widths.append(wd)
            pts.append((cx, float(g.ys[r])))
            if len(pts) >= 4:                             # follow a slanted line
                xc = cx + (pts[-1][0] - pts[-4][0]) / 3
            else:
                xc = cx
        if len(pts) < max(5, int(25 / s)):
            return None
        P = np.array(pts)
        b, a = np.polyfit(P[:, 1], P[:, 0], 1)
        y_bot, y_top = float(P[:, 1].min()), float(P[:, 1].max())
        ty = obs["y_near"] + fnum(self.cfg, "look_mm")
        return {"a": float(a), "b": float(b), "ang": math.degrees(math.atan(b)), "y_bot": y_bot, "y_top": y_top,
                "len": (y_top - y_bot) * math.sqrt(1 + b * b), "w": float(np.median(widths)),
                "tx": float(a + b * ty), "ty": float(ty)}

    def _route(self, obs, g, comp, black):
        """The line ahead over the whole map (not only the box), as a simplified polyline in robot
        mm from under the robot to its farthest point, with its bends. For sharp corners: the camera
        doesn't see the last ~20 cm in front of the robot, so the robot must remember where the
        corner is, drive up to it and turn there (a zigzag's second corner too)."""
        s = g.s
        W, H = g.W, g.H
        m = comp & g.valid
        # walk along the core of the line (one pixel in from each edge): the shortest path then can't
        # cut across the inside of a corner or a zigzag by more than a few mm
        core = (cv2.erode(m.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0) & m
        seeds = np.flatnonzero((g.entry & core).ravel())
        if len(seeds) and core.sum() >= 0.25 * m.sum():
            walk = core
        else:
            walk = m
            seeds = np.flatnonzero((g.entry & m).ravel())
        mflat = walk.ravel().tolist()
        if not len(seeds):
            return
        rows = seeds // W
        seeds = seeds[rows >= rows.max() - 2]
        dist = [-1] * (W * H)
        dq = collections.deque()
        for i in seeds.tolist():
            dist[i] = 0
            dq.append(i)
        while dq:
            i = dq.popleft()
            r, col = divmod(i, W)
            d1 = dist[i] + 1
            for dr in (-1, 0, 1):
                rr = r + dr
                if 0 <= rr < H:
                    for dc in (-1, 0, 1):
                        cc = col + dc
                        if (dr or dc) and 0 <= cc < W:
                            j = rr * W + cc
                            if mflat[j] and dist[j] < 0:
                                dist[j] = d1
                                dq.append(j)
        D = np.array(dist, np.int32)
        far = int(np.argmax(D))
        if D[far] < int(40 / s):
            return
        path = [far]
        i = far
        while dist[i] > 0:
            r, col = divmod(i, W)
            nxt = None
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
                rr, cc = r + dr, col + dc
                if 0 <= rr < H and 0 <= cc < W and dist[rr * W + cc] == dist[i] - 1:
                    nxt = rr * W + cc
                    break
            if nxt is None:
                break
            path.append(nxt)
            i = nxt
        path = path[::-1]
        # the middle of the line along that path (the shortest path hugs the inside of bends)
        pts = []
        for i in path[::2] + [path[-1]]:
            r, col = divmod(i, W)
            r0, r1, c0, c1 = max(0, r - 2), min(H, r + 3), max(0, col - 2), min(W, col + 3)
            w = m[r0:r1, c0:c1]
            pts.append((float(g.X[r0:r1, c0:c1][w].mean()), float(g.Y[r0:r1, c0:c1][w].mean())))
        P = np.array(pts, np.float32)
        # line-wide black only for the checks below: thin tile seams and specks don't count
        thick = cv2.morphologyEx(black.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0
        keep = _dp(P, 6.0)
        V = P[keep]
        r_far, c_far = divmod(far, W)
        edge = not g.valid[max(0, r_far - 2):r_far + 3, max(0, c_far - 2):c_far + 3].all()
        route = {"pts": [[round(float(x), 1), round(float(y), 1)] for x, y in V], "edge": bool(edge),
                 "end": [round(float(P[-1, 0]), 1), round(float(P[-1, 1]), 1)], "bends": []}
        obs["route"] = route
        if len(V) < 3:
            return

        def fit_dir(a, b):
            """Direction (deg, + = right of straight ahead) of the route points between vertices a and b."""
            q = P[keep[a]:keep[b] + 1]
            if len(q) < 2:
                q = V[[a, b]]
            d = q[-1] - q[0]
            if len(q) >= 3:
                u, sv, vt = np.linalg.svd(q - q.mean(axis=0))
                v = vt[0]
                if v[0] * d[0] + v[1] * d[1] < 0:
                    v = -v
                d = v
            return math.degrees(math.atan2(float(d[0]), float(d[1])))

        seg_len = [float(np.hypot(*(V[i + 1] - V[i]))) for i in range(len(V) - 1)]
        head = [math.degrees(math.atan2(float(V[i + 1][0] - V[i][0]), float(V[i + 1][1] - V[i][1]))) for i in range(len(V) - 1)]
        # bends: vertices turning >= 25 deg; neighbours closer than 30 mm count as one bend
        groups, i = [], 1
        while i < len(V) - 1:
            t = (head[i] - head[i - 1] + 180) % 360 - 180
            if abs(t) < 25:
                i += 1
                continue
            a, b = i, i
            while b + 1 < len(V) - 1 and seg_len[b] < 30:
                t2 = (head[b + 1] - head[b] + 180) % 360 - 180
                if abs(t2) < 10:
                    break
                b += 1
            groups.append((a, b))
            i = b + 1
        prev_apex = None
        bends = []
        for gi, (a, b) in enumerate(groups):
            ia = groups[gi - 1][1] if gi else 0
            ib = groups[gi + 1][0] if gi + 1 < len(groups) else len(V) - 1
            h_in, h_out = fit_dir(ia, a), fit_dir(b, ib)
            turn = (h_out - h_in + 180) % 360 - 180
            if abs(turn) < 30:
                continue
            # apex = where the incoming and outgoing lines cross
            p0, d0 = V[a], np.array([math.sin(math.radians(h_in)), math.cos(math.radians(h_in))])
            p1, d1 = V[b], np.array([math.sin(math.radians(h_out)), math.cos(math.radians(h_out))])
            den = d0[0] * d1[1] - d0[1] * d1[0]
            apex = V[a] if abs(den) < 0.2 else p0 + d0 * (((p1 - p0)[0] * d1[1] - (p1 - p0)[1] * d1[0]) / den)
            if np.hypot(*(apex - V[a])) > 40:
                apex = (V[a] + V[b]) / 2
            # black going on straight past the apex = a crossing, not a corner (where the map doesn't
            # reach that far yet, it can't tell: "cont" None, decided once closer); black going the
            # other way too = a T or a crossing ("branch"): the green squares decide there, not this
            def probe(d):
                hits = seen = 0
                for k in range(35, 71, 7):              # clear of the corner's own outer edge
                    x, y = apex + d * k
                    cx, cy = g.px(float(x), float(y))
                    cx, cy = int(round(cx)), int(round(cy))
                    if 2 <= cy < H - 2 and 2 <= cx < W - 2 and g.valid[cy - 2:cy + 3, cx - 2:cx + 3].all():
                        seen += 1
                        hits += bool(thick[cy - 2:cy + 3, cx - 2:cx + 3].any())
                return hits, seen
            hits, seen = probe(d0)
            bh, bs = probe(-d1)
            start = np.array([0.0, float(V[0][1])]) if prev_apex is None else prev_apex
            bends.append({"x": round(float(apex[0]), 1), "y": round(float(apex[1]), 1), "deg": round(turn, 1),
                          "in_ang": round(h_in, 1), "out_ang": round(h_out, 1), "in_str": a - ia <= 1,
                          "in_len": round(float(np.hypot(*(apex - start))), 1),
                          "cont": True if hits >= 3 else (False if seen >= 4 else None),   # 6 samples
                          "branch": bh >= 3})
            prev_apex = apex
        # one corner the path cut into two half bends (same way, apexes close): join them
        k = 0
        while k + 1 < len(bends):
            b0, b1 = bends[k], bends[k + 1]
            if b0["deg"] * b1["deg"] > 0 and math.hypot(b1["x"] - b0["x"], b1["y"] - b0["y"]) < 45:
                h_in, h_out = b0["in_ang"], b1["out_ang"]
                d0 = np.array([math.sin(math.radians(h_in)), math.cos(math.radians(h_in))])
                d1 = np.array([math.sin(math.radians(h_out)), math.cos(math.radians(h_out))])
                p0, p1 = np.array([b0["x"], b0["y"]]), np.array([b1["x"], b1["y"]])
                den = d0[0] * d1[1] - d0[1] * d1[0]
                apex = (p0 + p1) / 2 if abs(den) < 0.2 else p0 + d0 * (((p1 - p0)[0] * d1[1] - (p1 - p0)[1] * d1[0]) / den)
                if np.hypot(*(apex - (p0 + p1) / 2)) > 50:
                    apex = (p0 + p1) / 2
                start = np.array([0.0, float(V[0][1])]) if k == 0 else np.array([bends[k - 1]["x"], bends[k - 1]["y"]])
                bends[k] = {"x": round(float(apex[0]), 1), "y": round(float(apex[1]), 1),
                            "deg": round((h_out - h_in + 180) % 360 - 180, 1), "in_ang": h_in, "out_ang": h_out,
                            "in_str": b0["in_str"],
                            "in_len": round(float(np.hypot(*(apex - start))), 1),
                            "cont": True if (b0["cont"] or b1["cont"]) else (None if b0["cont"] is None else False),
                            "branch": b0["branch"] or b1["branch"]}
                del bends[k + 1]
            else:
                k += 1
        for k, bd in enumerate(bends):
            if k:
                bd["in_len"] = round(math.hypot(bd["x"] - bends[k - 1]["x"], bd["y"] - bends[k - 1]["y"]), 1)
            nxt = np.array([bends[k + 1]["x"], bends[k + 1]["y"]]) if k + 1 < len(bends) else P[-1]
            bd["out_len"] = round(float(np.hypot(nxt[0] - bd["x"], nxt[1] - bd["y"])), 1)
        route["bends"] = bends

    @staticmethod
    def _line_x(obs, y):
        """Where the line the robot is on would be at y mm ahead (past its end: straight on)."""
        st, p = obs.get("stem"), obs.get("path")
        if st:
            return st["a"] + st["b"] * y
        return min(p, key=lambda q: abs(q[1] - y))[0] if p else obs.get("entry_x") or 0.0

    @staticmethod
    def _side_from_stem(obs):
        """Which side of the line a green square is on, from the straight piece of line the robot
        is on (carried on up through the crossing). A square sits in the corner between that line
        and a branch, and the branch can blur into the square's rows far away; the stem can't."""
        st = obs.get("stem")
        if not st:
            return
        for m in obs.get("markers") or []:
            if m["y"] > st["y_top"] + 150:
                continue
            lx = st["a"] + st["b"] * m["y"]
            if abs(m["x"] - lx) >= 10:
                m["side"] = "L" if m["x"] < lx else "R"
                m["line_x"] = round(lx, 1)

    # ------------------------------------------------------------------ green
    def _markers(self, g, green, black, lab, obs, on=0):
        """on = label of the line the robot is on (0: none under it). A square belongs to that line; one beside another
        piece of black far from it is something else (a green thread in the carpet, Dec 30, 2026: it turned off the mat)."""
        s = g.s
        n, mlab, stats, cents = cv2.connectedComponentsWithStats(green.astype(np.uint8), connectivity=8)
        out = []
        a_nom = (25.0 / s) ** 2
        for i in range(1, n):
            area = stats[i, cv2.CC_STAT_AREA]
            if not (0.3 * a_nom <= area <= 2.8 * a_nom):
                continue
            x0, y0, bw, bh = stats[i, 0], stats[i, 1], stats[i, 2], stats[i, 3]
            cx = float(g.xs[0] + cents[i][0] * s)
            cy = float(g.ys[0] - cents[i][1] * s)
            top_y = float(g.ys[y0]) + s / 2                 # far edge
            bot_y = float(g.ys[min(g.H - 1, y0 + bh - 1)]) - s / 2
            cols = slice(x0, x0 + bw)
            k = int(round(32 / s))
            ra, rb = max(0, y0 - k), y0                     # rows just beyond the square
            rc, rd = y0 + bh, min(g.H, y0 + bh + k)         # rows just before it
            va, vb = g.valid[ra:rb, cols], g.valid[rc:rd, cols]
            ahead = black[ra:rb, cols].sum() / max(1, va.sum()) if rb > ra else 0.0
            behind = black[rc:rd, cols].sum() / max(1, vb.sum()) if rd > rc else 0.0
            # the line next to it: the nearest line-wide piece of black in the square's rows (a branch
            # of the crossing reaching into these rows is much wider, so it can't pass for the line;
            # once the straight piece of line is found, _side_from_stem() checks this again)
            line_x = None
            cand = []
            for r in range(max(0, int(cents[i][1]) - 2), min(g.H, int(cents[i][1]) + 3)):
                cc = np.flatnonzero(black[r])
                if len(cc):
                    for run in np.split(cc, np.flatnonzero(np.diff(cc) > 1) + 1):
                        xm = float(g.xs[run].mean())
                        if len(run) * s <= 45 and abs(xm - cx) < 90:
                            cand.append(xm)
            if cand:
                cand = np.array(cand)
                j = int(np.argmin(np.abs(cand - cx)))
                line_x = float(np.median(cand[np.abs(cand - cand[j]) < 25]))
            rows = slice(max(0, int(cents[i][1]) - 2), min(g.H, int(cents[i][1]) + 3))
            bx = g.X[rows][black[rows]]
            if line_x is None and len(bx):
                d = np.abs(bx - cx)
                j = int(np.argmin(d))
                if d[j] < 90:
                    near = bx[np.abs(bx - bx[j]) < 25]
                    line_x = float(near.mean())
            if line_x is None:
                continue
            if on:
                around = lab[max(0, y0 - k):min(g.H, y0 + bh + k), max(0, x0 - k):min(g.W, x0 + bw + k)]
                if not (around == on).any() and abs(cx - self._line_x(obs, cy)) > 100:
                    continue
            pos = "before" if ahead >= 0.25 and ahead >= behind else ("after" if behind >= 0.25 else "?")
            cross_y = None
            if pos == "before":
                bb = black[ra:rb, cols]
                rr = np.nonzero(bb.any(axis=1))[0]
                if len(rr):
                    cross_y = float(np.mean(g.ys[ra + rr]))
            if y0 <= 0 or y0 + bh >= g.H or not g.valid[max(0, y0 - 1):y0 + bh + 1, max(0, x0 - 1):x0 + bw + 1].all():
                pos = "?" if pos == "before" else pos        # cut off by the edge of the view: not sure
            out.append({"x": round(cx, 1), "y": round(cy, 1), "top": top_y, "bot": bot_y,
                        "side": "L" if cx < line_x else "R", "pos": pos, "cross_y": cross_y,
                        "line_x": line_x, "ahead": round(float(ahead), 2), "behind": round(float(behind), 2)})
        return out

    # ------------------------------------------------------------------ strips
    @staticmethod
    def _across(xs, ys, path):
        """The strip lies across the line and the line reaches it. A red edge of the mat, running along
        beside the line, isn't the goal. No line in view: across the robot's way."""
        P = np.stack([xs, ys], -1).astype(float)
        c = P.mean(0)
        w, v = np.linalg.eigh(np.cov((P - c).T))
        ax = v[:, 1]                                           # the strip's long direction
        d = np.array([0.0, 1.0])
        if path is not None and len(path) >= 3:
            L = np.asarray(path, float)
            q = P[::max(1, len(P) // 150)]
            dd = np.hypot(L[:, None, 0] - q[None, :, 0], L[:, None, 1] - q[None, :, 1]).min(1)
            k = int(dd.argmin())
            if dd[k] > 60:
                return False
            a, b = max(0, k - 4), min(len(L) - 1, k + 4)
            if np.hypot(*(L[b] - L[a])) >= 20:
                d = (L[b] - L[a]) / np.hypot(*(L[b] - L[a]))
        return abs(float(ax @ d)) < 0.77                       # 40 deg or more between them

    def _strip(self, g, mask, valid, min_w, path=None):
        """A long thin coloured strip (the 25 x 300 mm red goal strip) across the path."""
        s = g.s
        n, lab, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
        best = None
        for i in range(1, n):
            x0, y0, bw, bh, area = stats[i]
            if area * s * s < 1200:                   # smaller than ~ 25 x 50 mm
                continue
            m = lab[y0:y0 + bh, x0:x0 + bw] == i
            xs, ys = g.X[y0:y0 + bh, x0:x0 + bw][m], g.Y[y0:y0 + bh, x0:x0 + bw][m]
            pts = np.stack([xs, ys], -1).astype(np.float32)
            (_, _), (rw, rh), _ = cv2.minAreaRect(pts)
            long_, thin = max(rw, rh) + s, min(rw, rh) + s
            row = min(g.H - 1, y0 + bh // 2)
            vis = valid[row].sum() * s
            if thin < 8 or thin > 70 or long_ < min(min_w, 0.6 * vis):
                continue
            near = np.abs(xs) < 110
            if not near.any():
                continue
            y_near = float(ys[near].min())
            if not self._across(xs, ys, path):
                continue
            if best is None or y_near < best["y"]:
                best = {"y": y_near, "y_far": float(ys.max()), "w": float(long_)}
        return best

    def _band(self, g, grey, valid, black):
        """A grey band across the path, 1-6 cm deep, with no black line beyond it."""
        s = g.s
        cols = np.abs(g.xs) <= 110
        gv = grey[:, cols]
        vv = valid[:, cols]
        nv = vv.sum(axis=1)
        frac = np.where(nv >= 12, gv.sum(axis=1) / np.maximum(nv, 1), 0)
        rows = frac >= 0.55
        best = None
        r = 0
        while r < g.H:
            if rows[r]:
                r0 = r
                while r < g.H and rows[r]:
                    r += 1
                hmm = (r - r0) * s
                if 10 <= hmm <= 70:
                    beyond = black[max(0, r0 - int(60 / s)):r0, cols].sum()
                    if beyond < 6:
                        y = float(g.ys[r - 1])
                        if best is None or y < best["y"]:
                            best = {"y": y, "y_far": float(g.ys[r0]), "h": hmm,
                                    "frac": round(float(frac[r0:r].mean()), 2)}
            else:
                r += 1
        return best

    # ------------------------------------------------------------------ depth
    def _learn_self(self, depth, g):
        X, Y, Hh, ok = g.depth_points(depth, 4)
        m = ok & (Hh > 30) & (Y < fnum(self.cfg, "front_mm") + 100)
        m = cv2.dilate(m.astype(np.uint8) * 255, np.ones((5, 5), np.uint8))
        self.self_mask = m if self.self_mask is None else np.maximum(self.self_mask, m)
        self.learn_frames -= 1
        if self.learn_frames == 0 and self.self_mask is not None and not self.self_mask.any():
            self.self_mask = None

    def _obstacle(self, depth, g, bgr=None, linem=None):
        c = self.cfg
        X, Y, Hh, ok = g.depth_points(depth, 4)
        if self.self_mask is not None and self.self_mask.shape == X.shape:
            ok = ok & (self.self_mask == 0)
        front = fnum(c, "front_mm")
        tall = ok & (Hh > fnum(c, "obst_h_mm")) & (Hh < 450)
        corr = tall & (np.abs(X) < fnum(c, "obst_half_w_mm")) & (Y > front - 30) & \
            (Y < front + fnum(c, "obst_mm"))
        # keep points with company (stereo noise on a white floor gives lonely points)
        nb = cv2.boxFilter(corr.astype(np.float32), -1, (5, 5), normalize=False)
        m = corr & (nb >= 4)
        hit = None
        if int(m.sum()) >= fnum(c, "obst_min_px"):
            ys, xs = Y[m], X[m]
            hit = {"d": float(np.percentile(ys, 10) - front), "x0": float(xs.min()), "x1": float(xs.max()),
                   "n": int(m.sum())}
            hit.update(self._obstacle_kind(g, X, Y, tall, m, bgr, linem, ok & (Hh > 40) & (Hh < 450)))
        # free space left / right (for going round)
        side = tall & (Y > front - 50) & (Y < front + 300)
        free = {"L": int((side & (X < -80) & (X > -350)).sum()), "R": int((side & (X > 80) & (X < 350)).sum())}
        return hit, free

    def _obstacle_kind(self, g, X, Y, tall, m, bgr, linem, low):
        """Obstacle or wall? The whole tall thing the hit belongs to (not just the part in the
        corridor): wider than obst_wall_w_mm = wall. Otherwise: does the line lead to its foot?
        Yes = obstacle (rules: obstacles sit on the line). No = aside / wall (the line stays at
        least 10 cm from walls and from obstacles not on the path). Floor in front of it not
        visible: its colour decides (white = wall, anything else = obstacle)."""
        c = self.cfg
        nb = cv2.boxFilter(tall.astype(np.float32), -1, (5, 5), normalize=False)
        clean = (tall & (nb >= 4)).astype(np.uint8)
        n, lab = cv2.connectedComponents(clean, connectivity=8)
        ids = np.unique(lab[m & (clean > 0)])
        ids = ids[ids > 0]
        obj = np.isin(lab, ids) if len(ids) else m
        xs, ys = X[obj], Y[obj]
        x0, x1 = float(np.percentile(xs, 3)), float(np.percentile(xs, 97))
        width = x1 - x0
        cols = np.flatnonzero(obj.any(axis=0))
        cut = bool(len(cols)) and (cols[0] == 0 or cols[-1] == obj.shape[1] - 1)
        base = float(np.percentile(ys, 5))
        out = {"width": round(width), "cut": cut, "base": round(base)}
        # how far it reaches left and right, for going round it: this close the picture shows only a narrow
        # band of it above obst_h_mm, and with a tilted camera not on both sides, so look lower down too
        lo = (low & (Y > base - 30) & (Y < base + 200)).astype(np.uint8)
        lo &= (cv2.boxFilter(lo.astype(np.float32), -1, (5, 5), normalize=False) >= 4).astype(np.uint8)
        nl, ll = cv2.connectedComponents(lo, connectivity=8)
        il = np.unique(ll[obj & (lo > 0)])
        wide = np.isin(ll, il[il > 0]) | obj
        out["ox0"], out["ox1"] = (round(float(v)) for v in np.percentile(X[wide], (2, 98)))
        # colour of the thing (depth is aligned to the colour picture)
        if bgr is not None:
            small = bgr[::4, ::4]
            if small.shape[:2] != obj.shape:
                small = cv2.resize(bgr, (obj.shape[1], obj.shape[0]), interpolation=cv2.INTER_AREA)
            hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)[obj]
            if len(hsv):
                out["sat"] = int(np.median(hsv[:, 1]))
                out["val"] = int(np.median(hsv[:, 2]))
                out["hue"] = int(np.median(hsv[:, 0]))
        white = out.get("sat", 255) < fnum(c, "obst_white_s") and out.get("val", 0) > 100
        out["white"] = bool(white)
        # does the line lead to its foot? (look in front of it, over its width)
        line_in = None
        if linem is not None:
            win = (g.Y >= base - fnum(c, "obst_line_mm")) & (g.Y <= base - 5) & \
                (g.X >= x0 - 30) & (g.X <= x1 + 30)
            seen = win & g.valid
            rows = np.flatnonzero(seen.any(axis=1))
            if len(rows) and len(rows) * g.s >= 25:
                line_in = bool((linem & seen).sum() * g.s * g.s >= 150)
        out["line_in"] = line_in
        if width > fnum(c, "obst_wall_w_mm"):
            kind, why = "wall", f"{round(width)} mm wide"
        elif line_in is True:
            kind, why = "obstacle", "on the line"
        elif line_in is False:
            kind, why = "aside", "the line doesn't lead to it"
        elif white:
            kind, why = "wall", "white"
        else:
            kind, why = "obstacle", "not white"
        out["kind"], out["why"] = kind, why
        return out

    def _is_green(self, H, S, V):
        """The taught green, or any strong green. A mat can have two greens: on Dec 26, 2026 the pale taped
        squares (hue 52-68, the taught range was 41-70) and darker printed ones (hue 74-83, saturation 250),
        which counted as black line, so the robot drove past them. The pale floor (saturation 60-80) stays out.
        Never above hue 88: the white floor under the robot's lights has hue 90-107. Taught up to 98 it counted
        as green, and near green no corner is planned: it left the line at the octagon (Dec 26, 20:38)."""
        c = self.cfg
        g0, g1 = c.get("green_h", DEFAULTS["green_h"])
        g1 = min(g1, GREEN_TOP)
        bright = V >= fnum(c, "green_v")
        return bright & (((H >= g0) & (H <= g1) & (S >= fnum(c, "green_s"))) |
                         ((H >= 38) & (H <= 88) & (S >= max(120.0, fnum(c, "green_s")))))

    def _is_red(self, H, S, V):
        c = self.cfg
        h0, h1 = c.get("red_h", DEFAULTS["red_h"])
        hue = (H >= h0 + 180) | (H <= h1) if h0 < 0 else (H >= h0) & (H <= h1)
        return hue & (S >= fnum(c, "red_s")) & (V >= fnum(c, "red_v"))

    def _is_silver(self, where, S, V, Vb, thr, row_floor, hi=None, s_max=None):
        """Grey: no colour, darker than the floor but not black; or shining when the floor doesn't."""
        hi = fnum(self.cfg, "silver_hi") if hi is None else hi
        s_max = fnum(self.cfg, "silver_s") if s_max is None else s_max
        rf = row_floor[:, None]
        return where & (S < s_max) & (((Vb > thr * 1.3) & (Vb < hi * rf)) | ((V >= 250) & (rf < 225)))

    # ------------------------------------------------------------------ calibration
    def _cal_map(self, bgr, K):
        """The map in colours, for measuring: geometry, usable part, hue, saturation, brightness, smoothed brightness."""
        h, w = bgr.shape[:2]
        g = self.geometry(K, (w, h))
        bird = cv2.remap(bgr, g.mapx, g.mapy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        valid = g.valid.copy()
        if self.self_mask is not None:
            valid &= cv2.remap(self.self_mask, g.mapx / 4, g.mapy / 4, cv2.INTER_NEAREST) == 0
        hsv = cv2.cvtColor(bird, cv2.COLOR_BGR2HSV)
        H, S, V = (hsv[..., i].astype(np.int32) for i in range(3))
        return g, valid, H, S, V, cv2.medianBlur(hsv[..., 2], 3)

    def calibrate_black(self, bgr, K):
        """A piece of the black line and the floor in view, any shape: black_ratio in the middle between the tape and the
        floor (there the line keeps its real width), black_max_v just above that on the brightest floor in view.
        Returns (ok, why, result)."""
        g, valid, H, S, V, Vb = self._cal_map(bgr, K)
        s = g.s
        if valid.sum() < 200:
            return False, "no floor in view", None
        rf, _ = self._row_floor(g, Vb, valid)
        ratio = Vb / np.maximum(rf[:, None], 1.0)
        colour = cv2.dilate((self._is_green(H, S, V) | self._is_red(H, S, V)).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        best = None
        for t in (0.45, 0.55, 0.35, 0.65, 0.75):
            m = (valid & ~colour & (ratio < t)).astype(np.uint8)
            n, lab, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
            line, parts = np.zeros(m.shape, bool), []
            for i in range(1, n):
                if st[i, cv2.CC_STAT_AREA] * s * s < 19 * 60:             # at least 6 cm of line
                    continue
                p = lab == i
                # as thick as the tape (19 mm, more where lines meet): not letters, seams, a carpet, the robot's shadow
                half = float(cv2.distanceTransform(np.pad(p, 1).astype(np.uint8), cv2.DIST_L2, 5).max()) * s
                if 6 <= half <= 20 and solidity(p, s, ~valid) >= 0.6:
                    parts.append((float(np.median(ratio[p])), p))
            for q, p in parts:                                        # grey print isn't the line: only what is as black as the blackest
                if q <= min(0.5, min(parts, key=lambda a: a[0])[0] + 0.15):
                    line |= p
            if line.sum() > (best[0].sum() if best else 0) * 1.3:
                best = (line, m > 0)
        if best is None:
            return False, "no black line found: put the robot so that the map shows a piece of line (6 cm or more) and floor beside it", None
        line, dark = best
        core = cv2.erode(line.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        core = core if core.sum() >= 20 else line
        near = cv2.dilate((dark | colour).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        floor = valid & ~near
        if floor.sum() < 0.35 * valid.sum():
            return False, "too little floor beside the line in view: the map should show mostly floor", None
        r_line, r_floor = float(np.percentile(ratio[core], 90)), float(np.percentile(ratio[floor], 2))
        lo, hi = r_line + 0.05, r_floor - 0.05
        thr = (float(np.median(ratio[core])) + float(np.median(ratio[floor]))) / 2
        warn = []
        if lo <= hi:
            thr = min(max(thr, lo), hi, thr + 0.1)
        else:
            warn.append("the line and the darkest part of the floor are almost equally dark (a shadow, dirt, shiny tape?): check with Preview")
        thr = round(min(max(thr, 0.2), 0.9), 2)
        max_v = int(np.clip(round(max(thr * float(rf[valid.any(axis=1)].max()), 1.25 * np.percentile(Vb[core], 98)) * 1.03), 40, 200))
        blk = valid & ~colour & (Vb < np.minimum(max_v, thr * rf[:, None]))
        if blk[core].mean() < 0.9:
            warn.append(f"only {100 * blk[core].mean():.0f} % of the line passes (a reflection on it?)")
        res = {"black_ratio": thr, "black_max_v": max_v, "line": [round(float(np.median(ratio[core])), 2), round(r_line, 2)],
               "floor": [round(r_floor, 2), round(float(np.median(ratio[floor])), 2)], "found_pct": round(100 * float(blk[core].mean())),
               "floor_pct": round(100 * float(blk[floor].mean()), 1), "mm2": round(float(line.sum()) * s * s), "warn": warn}
        return True, "", res

    def calibrate_red(self, bgr, K):
        """The red strip (or a longer piece of the same red) in view: red_h, red_s, red_v so that it passes and the floor
        doesn't. The hue is only ever made wider than the standard. Returns (ok, why, result)."""
        g, valid, H, S, V, Vb = self._cal_map(bgr, K)
        s = g.s
        hue = (H + 90) % 180 - 90                             # red around 0: -20 .. 14
        k3 = np.ones((3, 3), np.uint8)
        cand = cv2.morphologyEx((valid & (hue >= -20) & (hue <= 14) & (S >= 70) & (V >= 35)).astype(np.uint8), cv2.MORPH_OPEN, k3)
        n, lab, st, _ = cv2.connectedComponentsWithStats(cand, connectivity=8)
        blobs = []
        for i in range(1, n):
            mm2 = st[i, cv2.CC_STAT_AREA] * s * s
            if mm2 < 1200:                                    # smaller than ~ 25 x 50 mm
                continue
            m = lab == i
            ys, xs = np.nonzero(m)
            (_, _), (rw, rh), _ = cv2.minAreaRect(np.stack([xs, ys], -1).astype(np.float32))
            long_, thin = max(rw, rh) * s + s, min(rw, rh) * s + s
            if not 12 <= thin <= 70 or long_ < 60 or mm2 < 0.6 * long_ * thin:
                continue                                      # a strip: long, thin and filled
            blobs.append((float(np.median(S[m])) * min(long_, 250), i, float(np.median(hue[m])), float(np.median(S[m])), long_, thin))
        if not blobs:
            return False, "no red strip found: put it in front of the robot, where the map shows floor, at least 6 cm of it in view", None
        blobs.sort(reverse=True)
        _, _, h_ref, s_ref, long_, thin = blobs[0]
        red = np.isin(lab, [b[1] for b in blobs if abs(b[2] - h_ref) <= 6 and b[3] >= 0.7 * s_ref])
        core = cv2.erode(red.astype(np.uint8), k3) > 0
        core = core if core.sum() >= 20 else red
        d0, d1 = DEFAULTS["red_h"]
        h0 = int(max(-20, min(d0, np.percentile(hue[core], 5) - 4)))
        h1 = int(min(14, max(d1, np.percentile(hue[core], 95) + 4)))
        other = valid & ~(cv2.dilate(red.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0) & (hue >= h0) & (hue <= h1) \
            & (V >= 0.5 * np.median(V[valid]))                # reddish floor; dark things beside the field don't count
        floor_s = float(np.percentile(S[other], 99)) if other.sum() > 50 else 0.0
        red_s = float(np.percentile(S[core], 5))
        lo, hi = max(80.0, floor_s + 10), red_s * 0.85
        warn = []
        if lo <= hi:
            s_thr = (lo + hi) / 2
        else:
            s_thr = max(60.0, 0.7 * red_s)
            warn.append("something else in view is almost as red as the strip (a carpet beside the field?): turn the robot so that "
                        "only the field is in view and calibrate again" if floor_s > 70 else "the strip looks pale: is the light too strong?")
        s_thr = int(round(s_thr))
        v_thr = int(np.clip(round(np.percentile(V[core], 5) * 0.4), 20, 110))
        ok = (hue >= h0) & (hue <= h1) & (S >= s_thr) & (V >= v_thr)
        found = float(ok[core].mean())
        if found < 0.9:
            warn.append(f"only {found * 100:.0f} % of the strip passes (a reflection on it?)")
        return True, "", {"red_h": [h0, h1], "red_s": s_thr, "red_v": v_thr, "strip": [round(long_), round(thin)],
                          "red": {k: [int(np.percentile(a[core], 5)), int(np.percentile(a[core], 95))] for k, a in (("h", hue), ("s", S), ("v", V))},
                          "floor_s": round(floor_s), "found_pct": round(found * 100), "warn": warn}

    def calibrate_silver(self, bgr, K):
        """The silver strip across the path, where the line ends. Tries the settings one after the other with the same search
        as in the run and takes the middle of those that find a band as deep as the tape. Returns (ok, why, result)."""
        c = self.cfg
        g, valid, H, S, V, Vb = self._cal_map(bgr, K)
        if valid.sum() < 200:
            return False, "no floor in view", None
        rf, _ = self._row_floor(g, Vb, valid)
        thr = np.minimum(fnum(c, "black_max_v"), fnum(c, "black_ratio") * rf)[:, None]
        colour = cv2.dilate((self._is_green(H, S, V) | self._is_red(H, S, V)).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        black = cv2.morphologyEx((valid & (Vb < thr) & ~colour).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)) > 0
        his = [round(0.68 + 0.02 * i, 2) for i in range(15)]                    # 0.68 .. 0.96
        for s_max in (50, 70, 90):
            run, best = [], []
            for hi in his:
                b = self._band(g, self._is_silver(valid & ~black & ~colour, S, V, Vb, thr, rf, hi, s_max), valid, black)
                if b and 14 <= b["h"] <= 45 and (not run or abs(b["y"] - run[-1][1]["y"]) <= 12):
                    run.append((hi, b))
                    best = run if len(run) > len(best) else best
                else:
                    run = []
            if len(best) >= 3:
                hi, b = best[len(best) // 2]
                if len(best) == len(his):                     # it shines: the darkness doesn't matter
                    hi = DEFAULTS["silver_hi"]
                return True, "", {"silver_s": s_max, "silver_hi": hi, "y": round(b["y"]), "deep_mm": round(b["h"]),
                                  "range": [best[0][0], best[-1][0]], "shines": len(best) == len(his),
                                  "warn": [] if len(best) >= 5 else ["it hardly differs from the floor: check with Preview from a few places"]}
        return False, "no silver strip found: put the robot straight in front of it, 5 to 15 cm away, the strip right across the map " \
                      "and no black line behind it. Calibrate black first", None

    def calibrate_floor(self, depth, K):
        """Tilt, roll and lens height from the floor in the depth picture: no line needed. Returns (ok, why, result)."""
        fl, why = self.floor_from_depth(depth, K)
        if not fl:
            return False, why, None
        d = fl["pitch_deg"] - fnum(self.cfg, "pitch_deg")
        fl["warn"] = [f"the tilt is {abs(d):.1f}° {'more' if d > 0 else 'less'} than before: did the camera or its servo move? Then "
                      "calibrate on a straight line too, as soon as you can"] if abs(d) > 4 else []
        return True, "", fl

    def calibrate_green(self, bgr, K):
        """Green square(s) in view (anywhere on the map): measure their colour and the floor's, and
        pick green_h / green_s / green_v so the squares pass with margin and the floor doesn't.
        Returns (ok, why, result)."""
        c = self.cfg
        h, w = bgr.shape[:2]
        g = self.geometry(K, (w, h))
        s = g.s
        bird = cv2.remap(bgr, g.mapx, g.mapy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        valid = g.valid.copy()
        if self.self_mask is not None:
            sm = cv2.remap(self.self_mask, g.mapx / 4, g.mapy / 4, cv2.INTER_NEAREST)
            valid &= sm == 0
        hsv = cv2.cvtColor(bird, cv2.COLOR_BGR2HSV)
        H, S, V = (hsv[..., i].astype(np.int32) for i in range(3))
        k3 = np.ones((3, 3), np.uint8)
        # anything greenish (loose), then keep the blobs the size and shape of a 25 mm square
        cand = (valid & (H >= 25) & (H <= 100) & (S >= 35) & (V >= 25)).astype(np.uint8)
        cand = cv2.morphologyEx(cand, cv2.MORPH_OPEN, k3)
        n, lab, st, _ = cv2.connectedComponentsWithStats(cand, connectivity=8)
        a0 = 25.0 * 25.0
        blobs = []
        for i in range(1, n):
            x, y, bw, bh, area = st[i]
            mm2 = area * s * s
            if not (0.3 * a0 <= mm2 <= 2.8 * a0) or area < 0.45 * bw * bh or not 0.4 <= bw / max(bh, 1) <= 2.5:
                continue
            m = lab == i
            hm, sm_, vm = float(np.median(H[m])), float(np.median(S[m])), float(np.median(V[m]))
            # how much it looks like a green square: saturated, green hue, 25 x 25 mm
            score = sm_ * max(0.05, 1 - abs(hm - 60) / 40) * math.exp(-abs(math.log(mm2 / a0)))
            blobs.append((score, i, hm, sm_))
        if not blobs:
            return False, "no green square found: put one (or more) in front of the robot, where the map shows floor", None
        blobs.sort(reverse=True)
        _, _, h_ref, s_ref = blobs[0]
        sq = np.zeros(cand.shape, bool)
        picked = ignored = 0
        for score, i, hm, sm_ in blobs:                 # squares = same colour as the best one
            if abs(hm - h_ref) <= 10 and sm_ >= 0.6 * s_ref:
                sq |= lab == i
                picked += 1
            else:
                ignored += 1
        core = cv2.erode(sq.astype(np.uint8), k3) > 0
        if core.sum() >= 6:
            sq_in = core
        else:
            sq_in = sq
        hs, ss, vs = H[sq_in], S[sq_in], V[sq_in]
        h_lo = int(max(25, np.percentile(hs, 2) - 8))
        h_hi = int(min(GREEN_TOP, np.percentile(hs, 98) + 8))
        # the floor: not the squares or their edges, not the dark line
        near = cv2.dilate(sq.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
        vmed = float(np.median(V[valid])) if valid.any() else 128.0
        floor = valid & ~near & (V >= 0.5 * vmed)
        fl = floor & (H >= h_lo) & (H <= h_hi)
        floor_s = float(np.percentile(S[fl], 99.5)) if fl.sum() > 50 else 0.0
        sq_s = float(np.percentile(ss, 10))
        warn = []
        lo, hi = floor_s + 8, sq_s * 0.75
        if lo <= hi:
            s_thr = lo + 0.3 * (hi - lo)
        else:
            s_thr = (floor_s + sq_s) / 2
            warn.append("the floor is almost as green as the square (light colour?): check with Preview")
        s_thr = int(np.clip(round(s_thr), 15, 220))
        v_thr = int(np.clip(round(np.percentile(vs, 5) * 0.3), 15, 120))

        def test(s_t):
            gm = valid & (H >= h_lo) & (H <= h_hi) & (S >= s_t) & (V >= v_thr)
            found = float((gm & sq_in).sum()) / max(1, int(sq_in.sum()))
            other = (gm & ~cv2.dilate(sq.astype(np.uint8), np.ones((9, 9), np.uint8)).astype(bool)).astype(np.uint8)
            other = cv2.morphologyEx(other, cv2.MORPH_OPEN, k3)
            m2, _, st2, _ = cv2.connectedComponentsWithStats(other, connectivity=8)
            false = sum(1 for j in range(1, m2) if st2[j, cv2.CC_STAT_AREA] * s * s >= 0.3 * a0)
            return found, false

        found, false = test(s_thr)
        while false and s_thr + 5 <= sq_s * 0.9:          # something else on the floor still looks green
            s_thr += 5
            found, false = test(s_thr)
        if false:
            warn.append(f"{false} other green-looking spot{'s' if false > 1 else ''} in view (not the squares)")
        if found < 0.9:
            warn.append(f"only {found * 100:.0f} % of the square passes")
        res = {"green_h": [h_lo, h_hi], "green_s": s_thr, "green_v": v_thr, "squares": picked, "ignored": ignored,
               "square": {k: [int(np.percentile(a, 5)), int(np.percentile(a, 95))] for k, a in (("h", hs), ("s", ss), ("v", vs))},
               "floor_s": round(floor_s), "found_pct": round(found * 100), "false": false, "warn": warn}
        return True, "", res

    @staticmethod
    def floor_from_depth(depth, K, step=4):
        """Camera tilt (pitch), sideways tilt (roll) and lens height measured from the floor in the
        depth picture. Returns (dict, "") or (None, why)."""
        if depth is None:
            return None, "no depth picture"
        fx, fy, cx, cy = (float(v) for v in K)
        Z = np.asarray(depth)[::step, ::step].astype(np.float32)
        gh, gw = Z.shape
        us = (np.arange(gw, dtype=np.float32) * step - cx) / fx
        vs = (np.arange(gh, dtype=np.float32) * step - cy) / fy
        P = np.stack([us[None, :] * Z, vs[:, None] * Z, Z], -1)
        valid = (Z > 80) & (Z < 2500)
        valid[: gh // 3] = False                    # the floor is in the lower part of the picture
        pts = P[valid]
        if len(pts) < 300:
            return None, "the depth camera sees too little floor"
        rng = np.random.default_rng(1)
        sample = pts[rng.choice(len(pts), min(len(pts), 4000), replace=False)]
        best, best_n = None, 0
        for _ in range(200):
            a, b, c = sample[rng.choice(len(sample), 3, replace=False)]
            n = np.cross(b - a, c - a)
            nn = np.linalg.norm(n)
            if nn < 1e-6:
                continue
            n = n / nn
            if abs(n[1]) < 0.2 and abs(n[2]) < 0.2:  # a wall seen straight on, not the floor
                continue
            d = -float(n @ a)
            cnt = int((np.abs(sample @ n + d) < 8).sum())
            if cnt > best_n:
                best, best_n = (n, d), cnt
        if best is None or best_n < 0.4 * len(sample):
            return None, "no flat floor found in the depth picture (something in front of the camera?)"
        n, d = best
        inl = sample[np.abs(sample @ n + d) < 8]
        c0 = inl.mean(axis=0)
        n = np.linalg.svd(inl - c0, full_matrices=False)[2][2]
        if n[1] > 0:                                # point it up (image up is -y)
            n = -n
        d = -float(n @ c0)
        if d < 0:
            return None, "the floor plane came out behind the camera"
        pitch = math.degrees(math.asin(max(-1.0, min(1.0, -float(n[2])))))
        roll = math.degrees(math.atan2(-float(n[0]), -float(n[1])))
        return {"pitch_deg": round(pitch, 1), "roll_deg": round(roll, 1), "cam_h_mm": round(d, 1),
                "floor_pts": int(len(inl))}, ""

    def calibrate_straight(self, bgr, K, line_w_mm=None, depth=None, strict=False):
        """strict: refuse a line that isn't straight (turn and side offset would come out wrong). Robot centred on a straight line, pointing along it. Tilt, roll and lens height come from the
        floor in the depth picture; yaw (line straight ahead) and cam_x (line under the centre) from the
        line. Without depth, the tilt comes from the line (edges parallel)."""
        c = dict(self.cfg)
        fl, fl_why = self.floor_from_depth(depth, K)
        if fl:
            for k in ("pitch_deg", "roll_deg", "cam_h_mm"):
                c[k] = fl[k]
        h, w = bgr.shape[:2]
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
        H, S = hsv[..., 0], hsv[..., 1]
        V = cv2.medianBlur(hsv[..., 2], 5)
        # black as in the map: darker than black_ratio x the floor of its own row (light falls off with
        # distance) and than black_max_v, and not green / red. No saturation limit: under cold light
        # black tape looks dark blue and quite saturated.
        rowf = np.percentile(V, 75, axis=1).astype(np.float32)
        rowf = cv2.blur(rowf.reshape(-1, 1), (1, 15)).ravel()
        thr = np.minimum(fnum(c, "black_max_v"), fnum(c, "black_ratio") * rowf)[:, None]
        colour = self._is_green(H, S, V) | \
                 self._is_red(H, S, V)
        m = ((V < thr) & ~colour).astype(np.uint8)
        if self.self_mask is not None:                  # the robot's own parts (learned from depth)
            sm = cv2.resize(self.self_mask, (w, h), interpolation=cv2.INTER_NEAREST)
            m[sm > 0] = 0
        m[: int(h * 0.15)] = 0
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        n, lab, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
        if n < 2:
            return False, "no black line in the picture: is the robot on the line? (Seeing: raise Black below x floor)", None
        i = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_HEIGHT]))
        if stats[i, cv2.CC_STAT_HEIGHT] < h * 0.3:
            pct = round(100 * stats[i, cv2.CC_STAT_HEIGHT] / h)
            return False, f"the line must run from the bottom of the picture well up into it (the longest dark " \
                          f"piece found covers {pct} % of the picture's height, 30 % needed). Check with Raw " \
                          "that the arm or claws don't hide the line, and that the robot points along it", None
        comp = lab == i
        rows = []
        for v in range(int(h * 0.15), h, 4):
            xs = np.flatnonzero(comp[v])
            if len(xs) < 2:
                continue
            # the longest run in this row
            br = np.flatnonzero(np.diff(xs) > 1)
            starts = np.r_[xs[0], xs[br + 1]]
            ends = np.r_[xs[br], xs[-1]]
            k = int(np.argmax(ends - starts))
            rows.append((v, float(starts[k]) - 0.5, float(ends[k]) + 0.5))
        if len(rows) < 8:
            return False, "too little of the line visible", None
        rows = np.array(rows)

        def project(cc):
            gg = Geometry(cc, K, (w, h))
            xl, yl, okl = gg.image_to_floor(rows[:, 1], rows[:, 0])
            xr, yr, okr = gg.image_to_floor(rows[:, 2], rows[:, 0])
            ok = okl & okr & (yl > 0) & (yl < 800)
            return xl[ok], yl[ok], xr[ok], yr[ok]

        def width_slope(p):
            cc = dict(c, pitch_deg=p)
            xl, yl, xr, yr = project(cc)
            if len(xl) < 6:
                return 1e9
            wd = xr - xl
            A = np.vstack([(yl + yr) / 2, np.ones(len(wd))]).T
            k, _ = np.linalg.lstsq(A, wd, rcond=None)[0]
            return k

        if not fl:
            # no depth: the tilt where the line keeps the same width near and far (whole range searched)
            p0 = fnum(c, "pitch_deg")
            grid = np.arange(5.0, 89.0, 0.5)
            ks = np.array([width_slope(p) for p in grid])
            zc = np.flatnonzero((np.sign(ks[:-1]) != np.sign(ks[1:])) & (np.abs(ks[:-1]) < 1e8) & (np.abs(ks[1:]) < 1e8))
            if not len(zc):
                return False, f"could not measure the camera tilt ({fl_why}; from the line: no answer). " \
                              "Is the robot centred on a straight line, pointing along it?", None
            j = int(zc[np.argmin(np.abs(grid[zc] - p0))])
            a, b = ks[j], ks[j + 1]
            c["pitch_deg"] = round(float(grid[j] + 0.5 * a / (a - b)), 1)
        # yaw: the line's centre must go straight ahead
        def drift(yaw):
            xl, yl, xr, yr = project(dict(c, yaw_deg=yaw))
            xm, ym = (xl + xr) / 2, (yl + yr) / 2
            near = ym <= ym.min() + 250                  # only the nearest 25 cm: the line may bend further on
            if near.sum() >= 6:
                xm, ym = xm[near], ym[near]
            A = np.vstack([ym, np.ones(len(ym))]).T
            return np.linalg.lstsq(A, xm, rcond=None)[0]
        y0 = fnum(c, "yaw_deg")
        lo, hi = y0 - 15, y0 + 15
        for _ in range(30):
            mid = (lo + hi) / 2
            if drift(mid)[0] < 0:
                lo = mid           # the line seems to drift left: the camera is turned more to the right
            else:
                hi = mid
        yaw = (lo + hi) / 2
        aimed = abs(drift(yaw)[0]) <= 0.05
        if not aimed:
            yaw = y0
        c["yaw_deg"] = round(yaw, 1)
        k, a = drift(yaw)
        xl, yl, xr, yr = project(c)
        x_near = float(a + k * np.min((yl + yr) / 2))
        c["cam_x_mm"] = round(fnum(c, "cam_x_mm") - x_near, 1)
        width = float(np.median(xr - xl))
        # is it straight? The nearest 25 cm, as they lie on the floor now
        xm, ym, wd = (xl + xr) / 2, (yl + yr) / 2, xr - xl
        near = ym <= ym.min() + 250
        reach = float(np.ptp(ym[near]))
        A = np.vstack([ym[near], np.ones(int(near.sum()))]).T
        off = np.abs(xm[near] - A @ np.linalg.lstsq(A, xm[near], rcond=None)[0])
        bent = float(np.percentile(off, 95))
        wide = float((wd[near] > 1.7 * max(width, 1)).mean())
        why = []
        if reach < 150:
            why.append(f"only {reach:.0f} mm of it can be seen in one piece (a gap or a corner?), 150 mm needed")
        if bent > 4:
            why.append(f"it bends: up to {bent:.0f} mm beside a straight line")
        if wide > 0.06:
            why.append("another line meets it")
        if not aimed:
            why.append("it runs more than 15° to the side: point the robot along it")
        if why and strict:
            return False, "this line isn't straight: " + "; ".join(why) + ". Use a straight piece, or " \
                          "press Only tilt and height, which needs no line", None
        res = {"pitch_deg": c["pitch_deg"], "yaw_deg": c["yaw_deg"], "cam_x_mm": c["cam_x_mm"],
               "line_w_mm": round(width, 1), "seen_mm": [round(float(yl.min())), round(float(yl.max()))],
               "from_depth": bool(fl), "straight": not why, "bent_mm": round(bent, 1)}
        if fl:
            res["roll_deg"], res["cam_h_mm"] = c["roll_deg"], c["cam_h_mm"]
        elif line_w_mm:
            c["cam_h_mm"] = round(fnum(c, "cam_h_mm") * float(line_w_mm) / max(width, 1), 1)
            res["cam_h_mm"] = c["cam_h_mm"]
        warn = []
        if why:
            warn.append("the line isn't straight (" + "; ".join(why) + "): the turn and the side offset are probably wrong. Undo brings the old values back")
        dy, dx = c["yaw_deg"] - y0, c["cam_x_mm"] - fnum(self.cfg, "cam_x_mm")
        if not why and (abs(dy) > 4 or abs(dx) > 15):
            warn.append(f"a big change against before (turn {dy:+.1f}°, side {dx:+.0f} mm): was the robot centred on the line and pointing along it?")
        if c["pitch_deg"] < 35:
            warn.append(f"the camera looks almost straight ahead ({c['pitch_deg']}° down): tilt it down to "
                        "about 50-60° (its slider is in the Line tab, Camera & arm), press Save tilt and calibrate again")
        if not 12 <= width <= 32:
            warn.append(f"the line measures {round(width, 1)} mm (tape is about 19-20 mm): is the robot on the line?")
        if res["seen_mm"][0] > fnum(c, "front_mm") + 120:
            warn.append(f"the nearest floor seen is {res['seen_mm'][0]} mm ahead: the camera should see "
                        "the floor right in front of the robot")
        res["warn"] = warn
        return True, "", res

    # ------------------------------------------------------------------ drawing
    RULER_FAR = 640.0          # mm ahead: the camera sees farther than the map, the line there is measured too

    def ruler(self, bgr, K, seq=None):
        """How long the piece of line in front of the robot is, from where it comes into view to the next crossing, its
        end or the edge of the picture, measured along its middle on the floor (so with the camera position as it is
        set: next to a real ruler it shows whether that is right). For the page, never used by the run.
        {"pts": middle line, mm from the robot, "mm": length, "to": "crossing" | "end" | "view"} or None."""
        t = time.time()
        if seq is not None and (self._rul[0] == seq or t < self._rul_next):       # (it may take a third of the time at most)
            return self._rul[1]
        h, w = bgr.shape[:2]
        c = dict(self.cfg, mm_px=2.0, map_x_mm=260.0)
        c["map_y1_mm"] = max(fnum(c, "map_y1_mm"), self.RULER_FAR)
        g = self._rul[2]
        if g is None or g.made != Geometry.key(c, K, (w, h)):
            g = Geometry(c, K, (w, h))
            g.made = Geometry.key(c, K, (w, h))
        try:
            r = self._ruler(bgr, g)
        except Exception:                                 # only a drawing: it must not take the picture away
            log.exception("ruler")
            r = None
        self._rul, self._rul_next = (seq, r, g), t + 3 * (time.time() - t)
        return r

    def _ruler(self, bgr, g):
        s, c = g.s, self.cfg
        obs = self.last[0] if self.last else {}
        if not obs.get("line"):
            return None                                       # the same line as in the run, or none
        at = obs["path"][0] if obs.get("entry") and obs.get("path") else obs.get("target")
        if not at:
            return None
        bird = cv2.remap(bgr, g.mapx, g.mapy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
        valid = g.valid.copy()
        if self.self_mask is not None:
            valid &= cv2.remap(self.self_mask, g.mapx / 4, g.mapy / 4, cv2.INTER_NEAREST) == 0
        if valid.sum() < 200:
            return None
        hsv = cv2.cvtColor(bird, cv2.COLOR_BGR2HSV)
        H, S, V = (hsv[..., i].astype(np.int32) for i in range(3))
        Vb = cv2.medianBlur(hsv[..., 2], 3)
        rf, _ = self._row_floor(g, Vb, valid)
        thr = np.minimum(fnum(c, "black_max_v"), fnum(c, "black_ratio") * rf)[:, None]
        colour = cv2.dilate((valid & (self._is_green(H, S, V) | self._is_red(H, S, V))).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        black = (valid & (Vb < thr) & ~colour).astype(np.uint8)
        raw = valid & (V < thr) & ~colour
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        black = cv2.morphologyEx(cv2.morphologyEx(black, cv2.MORPH_CLOSE, k), cv2.MORPH_OPEN, k)      # tile seams, print
        n, lab, st, _ = cv2.connectedComponentsWithStats(black, connectivity=8)
        best, near = None, 25.0
        for i in range(1, n):
            if st[i, cv2.CC_STAT_AREA] * s * s < 600:
                continue
            m = lab == i
            d = float(np.hypot(g.X[m] - at[0], g.Y[m] - at[1]).min())
            if d < near and solidity(m, s, ~valid) >= 0.5:
                best, near = m, d
        if best is None:
            return None
        # its core, one line wide: from the nearest point to the farthest one along the line
        half = cv2.distanceTransform(np.pad(best | ~valid, 1).astype(np.uint8), cv2.DIST_L2, 5)[1:-1, 1:-1]
        half[~best] = 0
        hw = float(np.median(half[(half > 2) & (half >= cv2.dilate(half, np.ones((3, 3), np.uint8)) - 0.01)])) if (half > 2).any() else 0
        core = half >= max(1.5, 0.45 * hw)
        nc, cl, cs, _ = cv2.connectedComponentsWithStats(core.astype(np.uint8), connectivity=8)
        if hw < 2 or nc < 2:
            return None
        core = cl == 1 + int(np.argmax(cs[1:, cv2.CC_STAT_AREA]))
        W = g.W
        rows, cols = np.nonzero(core)
        # the piece starts where it is closest to the robot, in its own end there
        i0 = int(np.argmin(np.hypot(g.X[rows, cols] - at[0], g.Y[rows, cols] - at[1])))
        start = self._far_from(core, W, int(rows[i0]) * W + int(cols[i0]), 1.8 * hw)
        # the middle of the line around every point
        r = int(round(1.2 * hw)) + 1
        yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
        disc = (yy * yy + xx * xx <= r * r).astype(np.float32)
        b = best.astype(np.float32)
        area = np.maximum(cv2.filter2D(b, -1, disc, borderType=cv2.BORDER_CONSTANT), 1)
        rr, cc = np.mgrid[0:g.H, 0:W].astype(np.float32)
        mr, mc = (cv2.filter2D(b * q, -1, disc, borderType=cv2.BORDER_CONSTANT) / area for q in (rr, cc))

        def middle(path):
            pr, pc = np.divmod(np.array(path), W)
            M = np.stack([mr[pr, pc], mc[pr, pc]], -1).astype(np.float64)
            return M, self._fork(best, half, valid, M, hw)
        path = self._walk(core, half, W, start, hw)
        M, mid = middle(path)
        if mid is None and len(path) > 4:                     # no crossing: the whole piece, from its end nearer to the robot
            way = self._walk(core, half, W, path[-1], hw)[::-1]
            M2, mid2 = middle(way)
            if mid2 is None:
                M = M2
        to = "view"
        if mid is not None:
            to, M = "crossing", M[:1 + int(np.argmin(np.hypot(*(M - mid).T)))]
        if len(M) < 5:
            return None
        L = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(M, axis=0).T))])
        # near an end (and a crossing) the middle is pulled aside: from where the circle fits straight on
        i0, i1 = int(np.searchsorted(L, r)), int(np.searchsorted(L, L[-1] - (2.8 * hw if to == "crossing" else r)))
        if i1 - i0 < 3:
            i0, i1 = int(np.searchsorted(L, 0.25 * L[-1])), int(np.searchsorted(L, 0.75 * L[-1]))
        Q = M[i0:i1 + 1]
        if len(Q) < 3:
            return None
        # straight pieces with the corners where they meet: a middle line cuts every corner short
        keep = _dp(Q.astype(np.float32), 3.0 / s)
        vert = [Q[0]]
        lines = [self._fit(Q[a:b + 1]) for a, b in zip(keep[:-1], keep[1:])]
        vert[0] = lines[0][0] + ((Q[0] - lines[0][0]) @ lines[0][1]) * lines[0][1]
        for (p0, d0), (p1, d1), q in zip(lines[:-1], lines[1:], keep[1:-1]):
            v = Q[q]
            den = d0[0] * d1[1] - d0[1] * d1[0]
            if abs(den) > 0.25:                                           # a turn of 15 degrees or more
                x = p0 + d0 * (((p1 - p0)[0] * d1[1] - (p1 - p0)[1] * d1[0]) / den)
                if np.hypot(*(x - v)) <= 1.5 * hw:
                    v = x
            vert.append(v)
        vert.append(lines[-1][0] + ((Q[-1] - lines[-1][0]) @ lines[-1][1]) * lines[-1][1])

        def go(p, d):
            """from p on in the direction d to where the black ends"""
            e, x, miss = p, p, 0
            for _ in range(int(16 * hw)):
                x = x + 0.25 * d
                y0, x0 = int(round(x[0])), int(round(x[1]))
                if not (0 <= y0 < g.H and 0 <= x0 < W and raw[y0, x0]):
                    miss += 1
                    if miss > 4:
                        break
                    continue
                e, miss = x, 0
            return e
        first = go(vert[0], -lines[0][1])
        d = lines[-1][1]
        if to == "crossing":
            last = vert[-1] + d * max(0.0, float((mid - vert[-1]) @ d))   # its middle, straight on from here
        else:
            last = go(vert[-1], d)
            y0, x0 = int(last[0]), int(last[1])
            to = "end" if valid[max(0, y0 - 3):y0 + 4, max(0, x0 - 3):x0 + 4].all() and 3 < y0 < g.H - 4 and 3 < x0 < W - 4 else "view"
        Q = np.vstack([first] + vert + [last])
        X = g.xs[0] + Q[:, 1] * s
        Y = g.ys[0] - Q[:, 0] * s
        mm = float(np.hypot(np.diff(X), np.diff(Y)).sum())
        if mm < 30:
            return None
        return {"pts": np.stack([X, Y], -1), "mm": mm, "to": to}

    @staticmethod
    def _fork(best, half, valid, M, hw):
        """The first place along the middle line M where the line forks (row, col), or None."""
        H, W = best.shape
        a = np.arange(0, 2 * math.pi, 2 * math.pi / 96)
        R = 2.6 * hw
        ui = np.clip(np.round(M[:, 1:2] + R * np.cos(a)).astype(int), 0, W - 1)
        vi = np.clip(np.round(M[:, 0:1] + R * np.sin(a)).astype(int), 0, H - 1)
        ring = best[vi, ui]
        three = (ring & ~np.roll(ring, 1, axis=1)).sum(axis=1) >= 3       # a circle around the point cuts the line three times
        i = 0
        while i + 2 < len(M):
            if not three[i:i + 3].all():
                i += 1
                continue
            j = i
            while j + 1 < len(M) and three[j + 1]:
                j += 1
            near = np.zeros(best.shape, np.uint8)             # the middle of the crossing: most black around it
            for q in range(i, j + 1):
                cv2.circle(near, (int(M[q, 1]), int(M[q, 0])), int(2 * hw), 1, -1)
            hv = np.where((near > 0) & best, half, 0)
            ry, rx = np.nonzero(hv >= hv.max() - 0.6)
            d = np.hypot(ry - M[i, 0], rx - M[i, 1])          # (the first one, if there are more)
            sel = d <= d.min() + 2 * hw
            y, x = float(ry[sel].mean()), float(rx[sel].mean())
            # really three arms? the tip of a sharp corner is short, and another piece close by doesn't come from here
            rr, cc = np.ogrid[0:H, 0:W]
            D = np.hypot(rr - y, cc - x)
            out = 5.5 * hw
            _, lab = cv2.connectedComponents((best & (D <= out)).astype(np.uint8), connectivity=8)
            c0 = lab[int(round(y)), int(round(x))]
            arms = (lab == c0) & (c0 > 0) & (D > 2.8 * hw)
            n, al = cv2.connectedComponents(arms.astype(np.uint8), connectivity=8)
            rim = (D > out - 1.5) | (cv2.erode(valid.astype(np.uint8), np.ones((3, 3), np.uint8), borderValue=0) == 0)
            if sum(bool((rim & (al == k)).any()) for k in range(1, n)) >= 3:
                return np.array([y, x])
            i = j + 1
        return None

    @staticmethod
    def _fit(q):
        """Straight line through points: (a point on it, direction from the first to the last)"""
        n = len(q)
        if n > 8:
            q = q[n // 6:n - n // 6]                                     # (round towards the corners)
        o = q.mean(axis=0)
        d = np.linalg.svd(q - o)[2][0] if n > 2 else q[-1] - q[0]
        d = d / max(1e-6, float(np.hypot(*d)))
        return o, d if d @ (q[-1] - q[0]) >= 0 else -d

    @staticmethod
    def _far_from(core, W, i, d):
        """the lowest point of the core within d pixels of i"""
        r, c = divmod(i, W)
        rows, cols = np.nonzero(core)
        m = np.hypot(rows - r, cols - c) <= d
        j = int(np.argmax(rows[m]))
        return int(rows[m][j]) * W + int(cols[m][j])

    @staticmethod
    def _walk(core, half, W, start, hw):
        """Way along the middle of the core from start to its farthest point, as pixel numbers."""
        flat = np.pad(core, 1).ravel().tolist()
        dear = np.pad(1.0 + 3.0 * np.clip(1 - half / hw, 0, 1), 1).ravel().tolist()        # off the middle: a detour
        w2 = W + 2
        i0 = (start // W + 1) * w2 + start % W + 1
        cost, came, long_, hq = {i0: 0.0}, {i0: -1}, {i0: 0.0}, [(0.0, i0)]
        steps = [(d, 1.0) for d in (-w2, w2, -1, 1)] + [(d, 1.4142) for d in (-w2 - 1, -w2 + 1, w2 - 1, w2 + 1)]
        while hq:
            q, i = heapq.heappop(hq)
            if q > cost[i]:
                continue
            for d, n in steps:
                j = i + d
                if flat[j]:
                    c = q + n * dear[j]
                    if c < cost.get(j, 1e9):
                        cost[j], came[j], long_[j] = c, i, long_[i] + n
                        heapq.heappush(hq, (c, j))
        last, path = max(long_, key=long_.get), []
        while last >= 0:
            path.append((last // w2 - 1) * W + last % w2 - 1)
            last = came[last]
        return path[::-1]

    RULER_TO = {"crossing": "to the crossing", "end": "to its end", "view": "in view"}

    def _draw_ruler(self, img, r, P, text=True):
        """The measured line with a mark every 5 cm (numbers every 10 cm) and its length."""
        pts, font = r["pts"], cv2.FONT_HERSHEY_SIMPLEX
        px = [P(x, y) for x, y in pts]
        px = [p for p in px if p]
        if len(px) < 2:
            return
        white, dark = (255, 255, 255), (30, 20, 20)
        z = 1.0 if img.shape[1] >= 500 else 0.68                          # the map is a small picture
        pens = ((dark, 5), (white, 2)) if z == 1 else ((dark, 3), (white, 1))
        for col, t in pens:
            cv2.polylines(img, [np.array(px, np.int32)], False, col, t, cv2.LINE_AA)
        if not text:
            return
        L = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))])

        def at(mm):
            return np.array([np.interp(mm, L, pts[:, 0]), np.interp(mm, L, pts[:, 1])])

        def put(t, x, y, size):
            (tw, th), _ = cv2.getTextSize(t, font, size, 1)
            q = 5 if size > 0.45 else 3
            x, y = int(np.clip(x, q, max(q, img.shape[1] - tw - q))), int(np.clip(y + th // 2, th + q, img.shape[0] - q - 1))
            cv2.rectangle(img, (x - q, y - th - q), (x + tw + q, y + q), dark, -1)
            cv2.putText(img, t, (x, y), font, size, white, 1, cv2.LINE_AA)
        for mm in [0.0] + list(np.arange(50, r["mm"] - 8, 50)) + [r["mm"]]:
            a, b = at(max(0, mm - 6)), at(min(r["mm"], mm + 6))
            d = (b - a) / max(1e-6, float(np.hypot(*(b - a))))
            o, big = at(mm), mm in (0.0, r["mm"]) or mm % 100 == 0
            q = np.array([d[1], -d[0]]) * (18 if big else 13)
            e, f = P(*(o - q)), P(*(o + q))
            if not e or not f:
                continue
            for col, t in pens:
                cv2.line(img, e, f, col, t, cv2.LINE_AA)
            if big and mm not in (0.0, r["mm"]) and r["mm"] - mm > 25:
                m = max(e, f)
                put(f"{mm / 10:.0f}", m[0] + 7, m[1], 0.45 * z)
        # the length, beside the middle of the line, inside the picture
        t = f"{r['mm'] / 10:.1f} cm {self.RULER_TO[r['to']]}"
        tw = cv2.getTextSize(t, font, 0.6 * z, 1)[0][0]
        o = P(*(at(r["mm"] * 0.5 if r["mm"] < 100 else round(r["mm"] * 0.5 / 100 - 0.25) * 100 + 25)))
        if not o:
            o = px[len(px) // 2]
        off = int(48 * z)
        put(t, o[0] + off if o[0] + off + tw < img.shape[1] - 6 or o[0] - off - tw < 0 else o[0] - off - tw, max(o[1], 40), 0.6 * z)

    def render(self, info=None, scale=3):
        """The bird's-eye map with what was found, for the page."""
        if self.last is None or self.geo is None:
            img = np.zeros((240, 300, 3), np.uint8)
            cv2.putText(img, "no line picture yet", (20, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)
            return img
        obs, bird, black = self.last
        g = self.geo
        img = bird.copy()
        img[~g.valid] = (img[~g.valid] * 0.25).astype(np.uint8) + np.uint8(30)
        if black is not None:
            img[black] = (img[black] * 0.4 + np.array([120, 40, 160]) * 0.6).astype(np.uint8)
        if (info or {}).get("colours") and self.colours is not None:     # Calibration page: what counts as green and red
            for m, col in zip(self.colours, ((60, 255, 60), (40, 40, 255))):
                if m.shape == img.shape[:2]:
                    img[m] = (img[m] * 0.25 + np.array(col) * 0.75).astype(np.uint8)
        img = cv2.resize(img, (g.W * scale, g.H * scale), interpolation=cv2.INTER_NEAREST)

        def P(x, y):
            cx, cy = g.px(x, y)
            return int(cx * scale), int(cy * scale)

        bx, by = fnum(self.cfg, "box_x_mm"), g.box_top
        cv2.rectangle(img, P(-bx, by), P(bx, g.y_near), (90, 90, 90), 1)
        cv2.line(img, P(-bx, g.y_near + fnum(self.cfg, "entry_mm")), P(bx, g.y_near + fnum(self.cfg, "entry_mm")),
                 (70, 70, 70), 1)
        font = cv2.FONT_HERSHEY_SIMPLEX
        for e in obs.get("exits", []):
            cv2.circle(img, P(e["x"], e["y"]), 5, (0, 200, 255), 2)
            cv2.circle(img, P(e["tx"], e["ty"]), 3, (0, 200, 255), -1)
        if obs.get("end"):
            cv2.drawMarker(img, P(obs["end"]["x"], obs["end"]["y"]), (0, 0, 255), cv2.MARKER_TILTED_CROSS, 14, 2)
        if obs.get("gap"):
            cv2.drawMarker(img, P(obs["gap"]["x"], obs["gap"]["y"]), (255, 200, 0), cv2.MARKER_DIAMOND, 14, 2)
        for m in obs.get("markers", []):
            col = (0, 255, 0) if m["pos"] == "before" else (0, 120, 0)
            cv2.circle(img, P(m["x"], m["y"]), 9, col, 2)
            cv2.putText(img, f"{m['side']}{'' if m['pos'] == 'before' else '-'}", P(m["x"] + 12, m["y"]), font, 0.45,
                        col, 1, cv2.LINE_AA)
        # sharp corners ahead (orange; grey = the line also goes on straight: a crossing, "?" = can't tell yet)
        lim = float(self.cfg.get("corner_deg", 55))
        for bd in (obs.get("route") or {}).get("bends", [])[:3]:
            if abs(bd["deg"]) < lim:
                continue
            col = (150, 150, 150) if bd["cont"] else (0, 140, 255)
            cv2.circle(img, P(bd["x"], bd["y"]), 7, col, 2)
            t = f"{'R' if bd['deg'] > 0 else 'L'}{abs(bd['deg']):.0f}{'?' if bd['cont'] is None else ''}"
            tx, ty = P(bd["x"], bd["y"])
            cv2.putText(img, t, (tx - 14, ty - 12), font, 0.42, col, 1, cv2.LINE_AA)
        for key, col in (("red", (0, 0, 255)), ("silver", (230, 230, 230))):
            b = obs.get(key)
            if b:
                cv2.rectangle(img, P(-bx, b["y_far"]), P(bx, b["y"]), col, 2)
        info = info or {}
        st = obs.get("stem")
        if st and (info.get("stem") or any(m["pos"] == "before" for m in obs.get("markers", []))):
            # the straight piece followed into a green crossing (branches ignored)
            cv2.line(img, P(st["a"] + st["b"] * st["y_bot"], st["y_bot"]), P(st["a"] + st["b"] * st["y_top"], st["y_top"]),
                     (255, 255, 0), 2, cv2.LINE_AA)
        tgt = info.get("target") or obs.get("target")
        if tgt:
            cv2.line(img, P(0, g.ys[-1]), P(*tgt), (255, 60, 255), 2, cv2.LINE_AA)
            cv2.circle(img, P(*tgt), 6, (255, 60, 255), -1)
        ob = obs.get("obstacle")
        if ob:
            if ob.get("kind", "obstacle") == "obstacle":
                cv2.putText(img, f"OBSTACLE {ob['d']:.0f}mm", (6, img.shape[0] - 10), font, 0.5, (0, 0, 255), 1, cv2.LINE_AA)
            else:
                t = "WALL" if ob["kind"] == "wall" else "NOT ON LINE"
                cv2.putText(img, f"{t} {ob['d']:.0f}mm: ignored ({ob.get('why', '')})", (6, img.shape[0] - 10), font, 0.45,
                            (200, 200, 200), 1, cv2.LINE_AA)
        if info.get("ruler"):
            self._draw_ruler(img, info["ruler"], lambda x, y: P(x, y) if g.ys[-1] <= y <= g.ys[0] + g.s else None, text=scale > 2)
        hud = info.get("hud")
        if hud:
            cv2.rectangle(img, (0, 0), (img.shape[1], 18), (20, 20, 20), -1)
            cv2.putText(img, hud[:60], (4, 13), font, 0.42, (255, 255, 255), 1, cv2.LINE_AA)
        return img

    def draw_overlay(self, img, info=None):
        """Same findings drawn on the camera picture."""
        if self.last is None or self.geo is None:
            return
        obs = self.last[0]
        g = self.geo
        sx, sy = img.shape[1] / g.w, img.shape[0] / g.h

        def P(x, y):
            u, v, ok = g.floor_to_image(np.array([x]), np.array([y]))
            return (int(u[0] * sx), int(v[0] * sy)) if ok[0] else None

        bx = fnum(self.cfg, "box_x_mm")
        pts = [P(x, y) for x, y in ((-bx, g.y_near), (-bx, g.box_top), (bx, g.box_top), (bx, g.y_near))]
        if all(pts):
            cv2.polylines(img, [np.array(pts, np.int32)], True, (120, 120, 120), 1, cv2.LINE_AA)
        for e in obs.get("exits", []):
            p = P(e["x"], e["y"])
            if p:
                cv2.circle(img, p, 7, (0, 200, 255), 2)
        for m in obs.get("markers", []):
            p = P(m["x"], m["y"])
            if p:
                cv2.circle(img, p, 12, (0, 255, 0) if m["pos"] == "before" else (0, 110, 0), 2)
                cv2.putText(img, m["side"], (p[0] + 14, p[1]), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
        st = obs.get("stem")
        if st and ((info or {}).get("stem") or any(m["pos"] == "before" for m in obs.get("markers", []))):
            a, b = P(st["a"] + st["b"] * st["y_bot"], st["y_bot"]), P(st["a"] + st["b"] * st["y_top"], st["y_top"])
            if a and b:
                cv2.line(img, a, b, (255, 255, 0), 3, cv2.LINE_AA)
        tgt = (info or {}).get("target") or obs.get("target")
        if tgt:
            p = P(*tgt)
            if p:
                cv2.circle(img, p, 8, (255, 60, 255), -1)
        if (info or {}).get("ruler"):
            self._draw_ruler(img, info["ruler"], P, text=info.get("ruler_text", True))
