"""
Simulated competition fields for --sim (and for testing the line follower):
white tiles, a 19 mm black line, 25 mm green squares, the red goal strip, a
silver strip, gaps and obstacles (boxes, with depth). Seen by the same camera as
camera.SimWorld (on the side gantry, tilted by the cam_tilt servo).

World units here: millimetres, x right, y up the field; the robot starts at
`start` = (x, y, heading) with heading 0 = facing +y, + = turned left (same as
camera.SimWorld.yaw, which is in metres / radians).

Fields: see COURSES (pick one with the page's simulator "Reset" or op sim_reset).
"""
import math

import cv2
import numpy as np

RES = 2.0          # mm per texture pixel
LINE_W = 19.0
WHITE = (228, 232, 235)
GREEN = (40, 150, 20)          # BGR
GREEN2 = (67, 110, 2)          # the darker, bluer green printed on Mohamed's mat (hue 78, saturation 250)
RED = (40, 30, 210)
SILVER = (178, 178, 172)
WOOD = (120, 140, 175)         # BGR, light wood
WALL = (226, 230, 233)         # white wall


class Course:
    def __init__(self, x0, y0, x1, y1):
        self.x0, self.y0 = x0, y0
        self.W = int((x1 - x0) / RES)
        self.H = int((y1 - y0) / RES)
        self.tex = np.zeros((self.H, self.W, 3), np.uint8)
        self.tex[:] = WHITE
        # tile seams every 300 mm (faint)
        for gx in range(int(math.ceil(x0 / 300)) * 300, int(x1), 300):
            cv2.line(self.tex, self.p(gx, y0), self.p(gx, y1), (212, 216, 219), 1)
        for gy in range(int(math.ceil(y0 / 300)) * 300, int(y1), 300):
            cv2.line(self.tex, self.p(x0, gy), self.p(x1, gy), (212, 216, 219), 1)
        self.route = []         # intended path (for scoring tests)
        self.boxes = []         # (cx, cy, w, d, h) mm
        self.ghosts = False     # the depth camera now and then sees a small thing that isn't there
        self.start = (0.0, 0.0, 0.0)
        self.goal = None        # (x, y) of the red strip centre

    def p(self, x, y):
        return int(round((x - self.x0) / RES)), int(round((self.y1() - y) / RES))

    def y1(self):
        return self.y0 + self.H * RES

    def line(self, pts, route=True):
        t = int(round(LINE_W / RES))
        for a, b in zip(pts[:-1], pts[1:]):
            cv2.line(self.tex, self.p(*a), self.p(*b), (22, 22, 24), t, cv2.LINE_AA)
        for q in pts:
            cv2.circle(self.tex, self.p(*q), t // 2, (22, 22, 24), -1, cv2.LINE_AA)
        if route:
            self.route.append(list(pts))

    def arc(self, cx, cy, r, a0, a1, n=24):
        return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
                 cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]

    def rect(self, cx, cy, w, h, col, ang=0.0):
        box = cv2.boxPoints(((float((cx - self.x0) / RES), float((self.y1() - cy) / RES)),
                             (w / RES, h / RES), -ang))
        cv2.fillPoly(self.tex, [np.round(box).astype(np.int32)], col, cv2.LINE_AA)

    def marker(self, cx, cy, qx, qy, gap=3.0, col=None):
        """Green square in quadrant (qx, qy) = (+-1, +-1) of the crossing at (cx, cy)."""
        o = LINE_W / 2 + 12.5 + gap
        self.rect(cx + qx * o, cy + qy * o, 25, 25, col or GREEN)

    def red(self, cx, cy, ang=0.0):
        self.rect(cx, cy, 300, 25, RED, ang)
        self.goal = (cx, cy)

    def silver(self, cx, cy, ang=0.0):
        self.rect(cx, cy, 250, 25, SILVER, ang)
        rng = np.random.default_rng(3)
        for _ in range(60):                      # shiny specks
            x = cx + rng.uniform(-120, 120)
            y = cy + rng.uniform(-10, 10)
            cv2.circle(self.tex, self.p(x, y), 1, (250, 250, 250), -1)
        self.goal = (cx, cy)

    def text(self, cx, cy, txt, w, ang=0.0, col=(30, 30, 32), th0=7):
        """Printed text, w mm wide, its middle at (cx, cy), turned by ang (deg, + = left): looks a bit like a line."""
        (tw, th), _ = cv2.getTextSize(txt, cv2.FONT_HERSHEY_DUPLEX, 2.0, th0)
        pat = np.zeros((th + 60, tw + 40), np.uint8)
        cv2.putText(pat, txt, (20, th + 20), cv2.FONT_HERSHEY_DUPLEX, 2.0, 255, th0, cv2.LINE_AA)
        M = cv2.getRotationMatrix2D((pat.shape[1] / 2, pat.shape[0] / 2), ang, w / RES / tw)
        px, py = self.p(cx, cy)
        M[:, 2] += (px - pat.shape[1] / 2, py - pat.shape[0] / 2)
        m = cv2.warpAffine(pat, M, (self.W, self.H), flags=cv2.INTER_AREA)[..., None] / 255.0
        self.tex[:] = (self.tex * (1 - m) + np.array(col) * m).astype(np.uint8)

    def box(self, cx, cy, w, d, h, col=WOOD):
        self.boxes.append((cx, cy, w, d, h, col))


def _course(name):
    if name == "f_octagon":     # Mohamed's printed mat, video of Dec 26, 16:43: bends of 45 deg close together, text beside them
        c = Course(-500, -500, 800, 900)
        c.line([(0, -150), (0, 300), (106, 406), (256, 406), (362, 300), (362, -250)])
        c.text(215, 556, "Checkpoint", 230)
        for x0, y0, x1, y1 in ((-500, 215, 800, 215), (180, -500, 180, 900)):     # thin dark tile lines
            cv2.line(c.tex, c.p(x0, y0), c.p(x1, y1), (70, 72, 74), 1)
        c.red(362, -200, 0)
        return c
    if name == "f_edge":        # his mat, video of Dec 26, 17:44: start right after a corner, the mat's red edge beside the line
        c = Course(-500, -300, 900, 900)
        c.line([(0, 205), (300, 205)], route=False)
        c.line([(0, 205), (0, 440), (110, 550), (260, 550), (370, 440), (370, -100)])
        c.rect(-135, 300, 28, 1200, RED)
        c.text(-95, 260, "Evacuation Zone", 260, 90)
        c.red(370, -50, 0)
        return c
    if name in ("f_octa90", "f_octa90b"):      # his mat, run of Dec 26, 22:19: two 45 deg bends, then a 90 deg corner only 135 mm further
        c = Course(-500, -500, 900, 900)
        if name == "f_octa90b":     # run of Dec 29, 23:53: another part of the course (dashes, then a zigzag) 27 cm behind that corner
            for q in ([(499, 640), (499, 505)], [(499, 484), (499, 387)],
                      [(493, 340), (499, 264), (537, 193), (456, 196), (466, 110), (535, 65), (515, -25), (600, -100), (600, -300)]):
                c.line(q, route=False)
        c.line([(0, -150), (0, 300), (95, 395), (230, 395), (230, -350)])
        c.text(290, 475, "Checkpoint", 200, 0, th0=4)      # 80 mm beside the line, strokes as thin as in the recording
        c.red(230, -300, 0)
        return c
    if name == "f_octa90c":       # as f_octa90b, but the 90 deg corner goes the other way
        c = Course(-500, -500, 900, 1200)
        c.line([(0, -150), (0, 300), (95, 395), (230, 395), (230, 900)])
        for q in ([(499, 640), (499, 505)], [(499, 484), (499, 387)], [(493, 340), (499, 264), (537, 193), (456, 196), (466, 110), (535, 65)]):
            c.line(q, route=False)
        c.red(230, 850, 0)
        return c
    if name == "f_mat":         # Mohamed's printed mat, video of Dec 26, 16:42: green right, a + crossing, a corner, text and
        c = Course(-700, -300, 1500, 1500)                      # printed areas, and a depth camera that sees ghosts
        c.line([(0, -150), (0, 350)])
        c.line([(0, 350), (0, 650), (0, 1100)], route=False)
        c.line([(0, 650), (150, 650), (170, 690), (330, 690)], route=False)
        c.line([(0, 350), (860, 350), (860, 500), (760, 600), (760, 1150)])
        c.line([(500, 100), (500, 600)], route=False)
        for y in (350, 650):
            c.marker(0, y, 1, -1)
            c.marker(0, y, 1, 1)
        c.rect(230, 480, 50, 25, (22, 22, 24))                  # a short black piece beside the line
        c.text(1010, 350, "Evacuation Zone", 260, 90)
        c.rect(1160, 330, 160, 160, (128, 124, 120))
        c.rect(1100, 620, 160, 160, (50, 110, 20), 45)
        c.red(760, 1100, 0)
        c.ghosts = True
        return c
    if name == "f_curves":
        c = Course(-700, -300, 700, 1400)
        pts = [(0, -150), (0, 300)] + c.arc(200, 300, 200, 180, 90)[1:] + [(400, 500)]
        pts += [(400, 500), (400, 750), (100, 750), (100, 1050), (-350, 1050), (-350, 1280)]
        c.line(pts)
        c.red(-350, 1230, 0)
        return c
    if name in ("f_cross_L", "f_cross_R"):
        q = -1 if name.endswith("L") else 1
        c = Course(-800, -300, 800, 1300)
        c.line([(0, -150), (0, 500)])
        c.line([(0, 500), (0, 1000)], route=False)              # wrong way: straight on
        c.line([(-q * 550, 500), (0, 500)], route=False)        # wrong way: other side
        c.line([(0, 500), (q * 550, 500), (q * 550, 1000)])
        c.marker(0, 500, q, -1)
        c.marker(0, 500, -q, 1)                                 # "after" square on the far side: ignore
        c.red(q * 550, 950, 0)
        return c
    if name == "f_cross_S":
        c = Course(-800, -300, 800, 1300)
        c.line([(0, -150), (0, 500), (0, 1100)])
        c.line([(-550, 500), (550, 500)], route=False)
        c.marker(0, 500, -1, 1)                                 # both beyond the crossing: ignore
        c.marker(0, 500, 1, 1)
        c.red(0, 1050, 0)
        return c
    if name in ("f_side2_L", "f_side2_R"):   # branch to one side, a square before AND after it on that side
        q = -1 if name.endswith("L") else 1
        c = Course(-800, -300, 800, 1300)
        c.line([(0, -150), (0, 500)])
        c.line([(0, 500), (0, 1100)], route=False)              # wrong way: straight on
        c.line([(0, 500), (q * 550, 500), (q * 550, 1000)])
        c.marker(0, 500, q, -1)                                 # before the crossing: turn this way
        c.marker(0, 500, q, 1)                                  # after it, same side: ignore (not a dead end)
        c.red(q * 550, 950, 0)
        return c
    if name == "f_corners":     # sharp 90 deg corners and an 80 mm zigzag step, no green
        c = Course(-700, -300, 900, 1500)
        c.line([(0, -150), (0, 400), (400, 400), (400, 700), (100, 700), (100, 780), (-300, 780), (-300, 1300)])
        c.red(-300, 1250, 0)
        return c
    if name == "f_zigzag":      # wiggly line: a jog with a diagonal, then a sawtooth (steer through, no corner turns)
        c = Course(-600, -300, 600, 1500)
        c.line([(0, -150), (0, 350), (-100, 350), (-22, 428), (-40, 480), (40, 560), (40, 800), (-30, 870), (40, 940),
                (-30, 1010), (40, 1080), (40, 1350)])
        c.red(40, 1300, 0)
        return c
    if name == "f_half":        # half squares: a small one to the left, a bigger one to the right
        c = Course(-600, -300, 700, 1500)
        c.line([(0, -150), (0, 300), (-100, 300), (-100, 400), (0, 400), (0, 700), (150, 700), (150, 850), (0, 850), (0, 1300)])
        c.red(0, 1250, 0)
        return c
    if name == "f_sharp":       # his mat, recording of Dec 30, 00:42: a pointed corner of about 98 deg between short pieces
        c = Course(-600, -300, 800, 1100)
        c.line([(0, -150), (0, 200), (-133, 291), (-24, 339), (48, 424), (248, 446), (264, 571), (264, 950)])
        c.red(264, 900, 0)
        return c
    if name == "f_corner_diag":  # a diagonal line, then a sharp right corner (no green), then a left one
        c = Course(-500, -300, 1100, 1100)
        c.line([(0, -150), (260, 300), (606, 100), (850, 525), (850, 900)])
        c.red(850, 850, 0)
        return c
    if name == "f_greens":      # three green turns in a row (right, left, left), decoy branches
        c = Course(-600, -300, 1100, 1300)
        c.line([(0, -150), (0, 450), (600, 450), (600, 1000), (100, 1000)])
        c.line([(-400, 450), (0, 450)], route=False)
        c.line([(600, 450), (950, 450)], route=False)
        c.line([(600, 1000), (950, 1000)], route=False)
        c.marker(0, 450, 1, -1)
        c.marker(600, 450, -1, 1)
        c.marker(600, 1000, -1, -1)
        c.red(150, 1000, 90)
        return c
    if name == "f_loop":        # crosses its own line: straight on there, although it knows that line already
        c = Course(-800, -300, 1500, 1300)
        c.line([(0, -150), (0, 700), (400, 700), (400, 250), (-400, 250), (-400, 800)])
        c.red(-400, 740, 0)
        return c
    if name == "f_near2":       # green right, then only 250 mm further green right again (run of Dec 26, 20:12:56),
        c = Course(-700, -900, 1200, 1100)                       # second squares in the darker green, one after it too
        c.line([(0, -150), (0, 450), (250, 450), (250, -500)])
        c.line([(-450, 450), (0, 450)], route=False)
        c.line([(250, 450), (800, 450)], route=False)
        c.marker(0, 450, 1, -1)
        c.marker(250, 450, -1, -1, col=GREEN2)
        c.marker(250, 450, 1, -1, col=GREEN2)
        c.red(250, -420, 0)
        return c
    if name == "f_X_red":       # + crossing, green right, a red strip just past the crossing straight on
        c = Course(-800, -300, 800, 1300)
        c.line([(0, -150), (0, 500)])
        c.line([(0, 500), (0, 900)], route=False)
        c.line([(-550, 500), (0, 500)], route=False)
        c.line([(0, 500), (550, 500), (550, 1000)])
        c.marker(0, 500, 1, -1)
        c.red(0, 610, 0)
        c.red(550, 950, 0)
        return c
    if name in ("f_T_L", "f_T_R", "f_T_red"):     # T junction (no straight on), green square before it
        q = -1 if name.endswith("L") else 1        # f_T_red: like f_T_R with a red strip on the other branch
        c = Course(-800, -300, 800, 1300)
        c.line([(0, -150), (0, 500)])
        c.line([(-q * 550, 500), (0, 500)], route=False)        # wrong way: other side
        c.line([(0, 500), (q * 550, 500), (q * 550, 1000)])
        c.marker(0, 500, q, -1)
        c.red(q * 550, 950, 0)
        if name == "f_T_red":
            c.red(-q * 180, 500, 90)               # across the branch not taken, close to the crossing
        return c
    if name == "f_dead":
        c = Course(-800, -900, 800, 900)
        c.line([(0, -800), (0, 450)])
        c.line([(-450, 450), (450, 450)], route=False)
        c.line([(0, 450), (0, 750)], route=False)
        c.marker(0, 450, -1, -1)
        c.marker(0, 450, 1, -1)
        c.red(0, -650, 0)
        c.route = [[(0, 0), (0, 450), (0, -650)]]
        return c
    if name == "f_halfdead":    # his mat, run of Dec 30, 21:55: a half square, and 17 cm behind it a dead end (it took the first for a corner)
        c = Course(-800, -900, 800, 1000)
        c.line([(0, -800), (0, 380), (-45, 400), (-45, 580)])
        c.line([(-450, 580), (250, 580)], route=False)
        c.marker(-45, 580, -1, -1)
        c.marker(-45, 580, 1, -1)
        c.red(0, -650, 0)
        c.route = [[(0, 0), (0, 380), (-45, 400), (-45, 580), (0, 380), (0, -650)]]
        return c
    if name == "f_gap":
        c = Course(-600, -300, 600, 1400)
        c.line([(0, -150), (0, 450)])
        c.line([(0, 650), (0, 1250)])
        c.route = [[(0, -150), (0, 1250)]]
        c.red(0, 1200, 0)
        return c
    if name in ("f_obst", "f_obst_white"):     # a block on the line (wooden, or white: rules allow any colour)
        c = Course(-800, -300, 800, 1600)
        c.line([(0, -150), (0, 1450)])
        c.box(0, 650, 110, 110, 180, WALL if name.endswith("white") else WOOD)
        c.red(0, 1400, 0)
        return c
    if name == "f_obst_wide":   # a wide block, a little to the right, and a wall on its left
        c = Course(-800, -300, 800, 1700)
        c.line([(0, -150), (0, 1550)])
        c.box(20, 680, 200, 160, 180, WOOD)
        c.box(-420, 700, 20, 1200, 150, WALL)
        c.red(0, 1500, 0)
        return c
    if name == "f_wall":        # the line turns 11 cm before a white wall: not an obstacle
        c = Course(-800, -300, 900, 1100)
        c.line([(0, -150), (0, 600), (600, 600)])
        c.box(0, 730, 1600, 20, 150, WALL)
        c.red(520, 600, 90)
        return c
    if name == "f_aside":       # a block straight ahead at a bend, but not on the line
        c = Course(-800, -300, 1100, 1100)
        c.line([(0, -150), (0, 300)] + c.arc(300, 300, 300, 180, 90)[1:] + [(800, 600)])
        c.box(-10, 700, 110, 110, 180)
        c.red(720, 600, 90)
        return c
    if name == "f_silver":
        c = Course(-600, -300, 600, 1100)
        c.line([(0, -150), (0, 750)])
        c.silver(0, 775, 0)
        return c
    if name == "f_exit":        # evacuation zone without walls: in at the bottom, the exit (black strip, then the line) on the right
        c = Course(-600, -300, 1100, 1900)
        c.line([(0, -150), (0, 750)])
        c.silver(0, 775, 0)
        c.line([(360, 1150), (800, 1150), (800, 1700)], route=False)
        c.rect(345, 1150, 25, 250, (20, 20, 20))
        c.red(800, 1650, 0)
        return c
    if name == "f_tour":        # a bit of everything, for the page's --sim
        c = Course(-900, -300, 1300, 2300)
        pts = [(0, -150), (0, 400)]
        c.line(pts)
        c.line([(-500, 400), (0, 400)], route=False)
        c.line([(0, 400), (0, 750)], route=False)
        c.marker(0, 400, 1, -1)
        c.line([(0, 400), (600, 400), (600, 900)])
        c.line([(600, 900), (600, 1150)])
        c.line([(600, 1350), (600, 1700)])                       # gap 1150..1350
        c.line([(300, 1700), (1000, 1700)], route=False)
        c.marker(600, 1700, 1, 1)                                # after: ignore -> straight
        c.line([(600, 1700), (600, 2150)])
        c.red(600, 2100, 0)
        return c
    raise KeyError(name)


COURSES = ["f_octagon", "f_octa90", "f_octa90b", "f_octa90c", "f_mat", "f_edge", "f_curves", "f_corners", "f_zigzag", "f_half", "f_sharp", "f_corner_diag", "f_cross_L", "f_cross_R", "f_side2_L", "f_side2_R", "f_T_L", "f_T_R", "f_T_red", "f_X_red", "f_greens", "f_near2", "f_loop", "f_cross_S", "f_dead", "f_halfdead", "f_gap", "f_obst", "f_obst_white", "f_obst_wide", "f_wall", "f_aside",
           "f_silver", "f_exit", "f_tour"]


class Field:
    """Renders a course for camera.SimWorld (pose in metres / radians)."""

    def __init__(self, name):
        self.name = name
        self.c = _course(name)
        self.cache_key = None
        self.hits = 0
        rng = np.random.default_rng(1)
        self.noise = [rng.normal(0, 3.0, (480, 640, 3)).astype(np.float32) for _ in range(3)]
        self.k = 0

    @property
    def start(self):
        x, y, a = self.c.start
        return x / 1000, y / 1000, math.radians(a)

    def blocked(self, x, y, r=0.11):
        X, Y = x * 1000, y * 1000
        for cx, cy, w, d, h, _ in self.c.boxes:
            dx = max(abs(X - cx) - w / 2, 0)
            dy = max(abs(Y - cy) - d / 2, 0)
            if math.hypot(dx, dy) < r * 1000:
                return True
        return False

    def _prep(self, w, h, K, th, cam):
        key = (w, h, tuple(K), round(th, 4), cam)
        if key == self.cache_key:
            return
        self.cache_key = key
        fx, fy, cx, cy = K
        cs, sn = math.cos(th), math.sin(th)
        us = (np.arange(w, dtype=np.float32) - cx) / fx
        vs = (np.arange(h, dtype=np.float32) - cy) / fy
        dx, dy = np.meshgrid(us, vs)
        down = dy * cs + sn
        with np.errstate(divide="ignore", invalid="ignore"):
            t = np.where(down > 1e-3, cam[2] / down, np.inf).astype(np.float32)
        self.t = t
        self.fin = np.isfinite(t) & (t < 6)
        self.fwd = np.where(self.fin, t * (cs - dy * sn), 0).astype(np.float32) * 1000
        self.side = np.where(self.fin, t * dx, 0).astype(np.float32) * 1000
        shade = np.clip(1.0 - np.nan_to_num(t, posinf=6) / 8, 0.35, 1.0)
        shade *= (1 - 0.10 * (np.arange(w) / w))[None, :]         # light from the left
        self.shade = shade.astype(np.float32)[..., None]
        self.depth0 = np.where(self.fin, t * 1000, 0).astype(np.float32)
        # ray directions in the robot frame (per metre of camera z), for boxes
        self.ray = np.stack([dx, cs - dy * sn, -(sn + dy * cs)], -1).astype(np.float32)

    def render(self, pose, w, h, K, th, cam):
        """pose = (x m, y m, yaw rad). Returns bgr uint8, depth uint16 (mm)."""
        self._prep(w, h, K, th, cam)
        x, y, yaw = pose
        X, Y = x * 1000, y * 1000
        camx, camy, camz = (v * 1000 for v in cam)
        co, si = math.cos(yaw), math.sin(yaw)
        sx = self.side + camx
        fy = self.fwd + camy
        wx = X + sx * co - fy * si
        wy = Y + sx * si + fy * co
        c = self.c
        mx = ((wx - c.x0) / RES).astype(np.float32)
        my = ((c.y1() - wy) / RES).astype(np.float32)
        img = cv2.remap(c.tex, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                        borderValue=(150, 160, 170))
        img = img.astype(np.float32)
        img[~self.fin] = (70, 60, 55)
        depth = self.depth0.copy()
        # obstacles: boxes, ray-cast
        for bx, by, bw, bd, bh, col in c.boxes:
            if math.hypot(bx - X, by - Y) > 1500 + max(bw, bd) / 2:
                continue
            # camera position + ray in world coordinates (mm), per unit of camera z
            ox = X + camx * co - camy * si
            oy = Y + camx * si + camy * co
            oz = camz
            r = self.ray
            rx = r[..., 0] * co - r[..., 1] * si
            ry = r[..., 0] * si + r[..., 1] * co
            rz = r[..., 2]
            tmin = np.zeros(rx.shape, np.float32)
            tmax = np.full(rx.shape, 1e9, np.float32)
            for o, d, lo, hi in ((ox, rx, bx - bw / 2, bx + bw / 2), (oy, ry, by - bd / 2, by + bd / 2),
                                 (oz, rz, 0.0, bh)):
                with np.errstate(divide="ignore", invalid="ignore"):
                    t1 = (lo - o) / d
                    t2 = (hi - o) / d
                a = np.minimum(t1, t2)
                b = np.maximum(t1, t2)
                par = np.abs(d) < 1e-6
                inside = (o >= lo) & (o <= hi)
                a = np.where(par, np.where(inside, -1e9, 1e9), a)
                b = np.where(par, np.where(inside, 1e9, -1e9), b)
                tmin = np.maximum(tmin, a)
                tmax = np.minimum(tmax, b)
            hit = (tmax >= tmin) & (tmin > 1) & ((tmin < depth) | ~self.fin)
            if hit.any():
                # face shading: top lighter
                img[hit] = col
                depth[hit] = tmin[hit]
        if c.ghosts and (int(X) + int(Y)) // 14 % 9 == 4:
            # stereo noise: a few points 47 mm in front of the robot, 9-12 cm high, that move along with it
            r = self.ray
            with np.errstate(divide="ignore", invalid="ignore"):
                z = (297 - camy) / r[..., 1]
            gx, gz = camx + r[..., 0] * z, camz + r[..., 2] * z
            g = (gx > -10) & (gx < 26) & (gz > 92) & (gz < 125) & (z > 0)
            depth[g] = z[g]
        img *= self.shade
        self.k = (self.k + 1) % 3
        nz = self.noise[self.k]
        if nz.shape[:2] == img.shape[:2]:
            img += nz
        bgr = np.clip(img, 0, 255).astype(np.uint8)
        bgr = cv2.GaussianBlur(bgr, (3, 3), 0)
        # stereo: white floor has little texture -> many holes
        depth *= (1 + np.random.normal(0, 0.008, depth.shape)).astype(np.float32)
        depth[depth < 110] = 0
        depth[np.random.random(depth.shape) < 0.35] = 0
        return bgr, depth.astype(np.uint16)
