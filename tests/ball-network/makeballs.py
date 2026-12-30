"""
Computer-made training pictures for the ball network.

A small ray tracer: floor, walls of the evacuation zone, red and green triangles, boxes, printed
circles and balls, seen by a camera at the height and angle of the robot's camera. A silver ball is
a mirror, so it shows the floor, the walls, the lamps and the robot itself. That is what makes it
hard to find, and why its picture has to be calculated and can't just be a grey disc.

Units: mm. World: x right, y ahead, z up, camera above (0, 0).
Every picture comes with the list of its balls: x, y, r (pixels of 640 x 480), class, visible part.
"""
import math
import sys

import cv2
import numpy as np

W, H = 640, 480
SILVER, BLACK = 0, 1
MATT = 0.2                 # share of silver balls that hardly mirror
NEAR = 0.0                 # share of balls put right in front of the claw


def smooth_noise(rng, h, w, cell, ch=1):
    a = rng.random((max(2, h // cell + 2), max(2, w // cell + 2), ch)).astype(np.float32)
    out = cv2.resize(a, (w, h), interpolation=cv2.INTER_CUBIC)
    return out.reshape(h, w, ch)


def rand_col(rng, lo=0.05, hi=0.95, sat=0.6):
    g = rng.uniform(lo, hi)
    c = g + (rng.random(3) - 0.5) * sat * g
    return np.clip(c, 0.01, 1).astype(np.float32)


# ---------------------------------------------------------------- floor and room pictures
def floor_texture(rng, carpets):
    """1024 x 1024 picture of the floor, 3 mm per pixel."""
    n = 1024
    kind = rng.random()
    if kind < 0.68:                                            # white floor of the field
        base = rng.uniform(0.68, 0.95) * (1 + (rng.random(3) - 0.5) * 0.08)
        t = np.ones((n, n, 3), np.float32) * base.astype(np.float32)
        t *= 1 + (smooth_noise(rng, n, n, 128) - 0.5) * rng.uniform(0, 0.14)
        t *= 1 + (smooth_noise(rng, n, n, 6) - 0.5) * rng.uniform(0, 0.08)
        if rng.random() < 0.5:                                 # tile seams
            s, o = int(rng.integers(90, 110)), int(rng.integers(0, 100))
            t[o::s] *= rng.uniform(0.5, 0.95)
            t[:, o::s] *= rng.uniform(0.5, 0.95)
        for _ in range(rng.integers(0, 14)):                   # dirt, scratches
            p = tuple(int(v) for v in rng.integers(0, n, 2))
            q = tuple(int(v) for v in (np.array(p) + rng.integers(-40, 40, 2)))
            cv2.line(t, p, q, tuple(float(v) for v in base * rng.uniform(0.3, 0.9)), int(rng.integers(1, 3)))
    elif kind < 0.86 and len(carpets):                         # floor cut out of a real picture
        c = carpets[rng.integers(len(carpets))]
        t = c.copy()
        if rng.random() < 0.5:
            t = t[:, ::-1]
        t = np.rot90(t, rng.integers(4)).copy()
        t = np.clip(t * rng.uniform(0.7, 2.6), 0, 1)
    else:                                                      # wood, tiles, anything
        a, b = rand_col(rng), rand_col(rng)
        m = smooth_noise(rng, n, n, int(rng.choice([4, 8, 16, 40, 90])))
        if rng.random() < 0.5:
            m = (m > 0.5).astype(np.float32)
        t = a * m + b * (1 - m)
        t = t * (1 + (smooth_noise(rng, n, n, 3) - 0.5) * 0.15)
    for _ in range(rng.integers(0, 3)):                        # black line, silver tape
        x = int(rng.integers(0, n))
        col = 0.05 if rng.random() < 0.7 else rng.uniform(0.6, 1.1)
        ang = rng.uniform(0, math.pi)
        c, s = math.cos(ang), math.sin(ang)
        p0 = (int(n / 2 + (x - n / 2) * s - 900 * c), int(n / 2 - (x - n / 2) * c - 900 * s))
        p1 = (int(n / 2 + (x - n / 2) * s + 900 * c), int(n / 2 - (x - n / 2) * c + 900 * s))
        cv2.line(t, p0, p1, (col, col, col), int(rng.integers(5, 9)))
    for _ in range(rng.integers(0, 5)):                        # printed circles, squares, letters: NOT balls
        p = tuple(int(v) for v in rng.integers(n // 4, 3 * n // 4, 2))
        col = tuple(float(v) for v in (rand_col(rng) if rng.random() < 0.5 else np.full(3, rng.uniform(0.02, 0.4))))
        k = rng.random()
        if k < 0.45:
            cv2.circle(t, p, int(rng.integers(4, 14)), col, -1 if rng.random() < 0.7 else 2)
        elif k < 0.7:
            cv2.rectangle(t, p, (p[0] + int(rng.integers(5, 40)), p[1] + int(rng.integers(5, 40))), col, -1)
        else:
            t8 = np.zeros((n, n), np.uint8)
            cv2.putText(t8, "".join(chr(int(c)) for c in rng.integers(65, 91, 5)), p, 0, rng.uniform(0.6, 2.5), 255, int(rng.integers(1, 6)))
            t[t8 > 127] = col
    return t.astype(np.float32)


def room_texture(rng, backs):
    """What lies beyond the field, by direction: 256 (angle) x 128 (height)."""
    e = np.ones((128, 256, 3), np.float32) * rand_col(rng, 0.1, 0.8, 0.3)
    e *= np.linspace(rng.uniform(0.8, 1.6), rng.uniform(0.3, 1.0), 128, dtype=np.float32)[:, None, None]
    if len(backs) and rng.random() < 0.4:
        b = backs[rng.integers(len(backs))]
        e[40:100] = np.tile(cv2.resize(b, (128, 60)), (1, 2, 1)) * rng.uniform(0.8, 3)
    for _ in range(rng.integers(3, 22)):                       # furniture, people, doors
        x, y = int(rng.integers(0, 256)), int(rng.integers(20, 100))
        w, h = int(rng.integers(4, 70)), int(rng.integers(4, 70))
        c = tuple(float(v) for v in rand_col(rng, 0.02, 0.9, 0.8))
        if rng.random() < 0.8:
            cv2.rectangle(e, (x, y), (x + w, y + h), c, -1)
        else:
            cv2.circle(e, (x, y), max(2, w // 4), c, -1)
    for _ in range(rng.integers(1, 6)):                        # lamps, windows
        x, y = int(rng.integers(0, 256)), int(rng.integers(0, 50))
        v = rng.uniform(2, 9)
        cv2.rectangle(e, (x, y), (x + int(rng.integers(3, 40)), y + int(rng.integers(2, 12))), (v, v, v * rng.uniform(0.8, 1.2)), -1)
    return cv2.GaussianBlur(e, (3, 3), 0)


class Scene:
    def __init__(s, rng, assets):
        s.rng = rng
        s.tex = floor_texture(rng, assets["carpets"])
        s.room = room_texture(rng, assets["backs"])
        s.quads = []                                           # upright walls: x0, y0, x1, y1, z0, z1, colour
        s.tops = []                                            # box lids: centre, axes, half sizes, height, colour
        s.off = rng.uniform(-800, 800, 2)
        s.light = np.array([rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(0.7, 2.0)])
        s.light /= np.linalg.norm(s.light)
        s.shadow, s.soft, s.ao = rng.uniform(0.0, 0.75), rng.uniform(0.15, 1.2), rng.uniform(0.3, 0.9)
        if rng.random() < 0.6:
            s.zone()
        for _ in range(rng.integers(0, 4)):
            s.box((rng.uniform(-600, 600), rng.uniform(250, 1500)), rng.uniform(15, 160), rng.uniform(15, 160),
                  rng.uniform(10, 180), rng.uniform(0, math.pi),
                  rand_col(rng) if rng.random() < 0.6 else np.full(3, rng.uniform(0.02, 0.9), np.float32))
        # the robot itself: only seen as a reflection
        s.box((rng.uniform(-90, 20), -rng.uniform(100, 170)), 105, rng.uniform(60, 130), rng.uniform(150, 330), 0,
              np.full(3, rng.uniform(0.03, 0.35), np.float32), hide=True)
        s.balls = []
        s.place_balls()

    def zone(s):
        rng = s.rng
        a = rng.uniform(0, 2 * math.pi)
        c, sn = math.cos(a), math.sin(a)
        lx, ly = (600, 450) if rng.random() < 0.8 else (rng.uniform(300, 900), rng.uniform(300, 900))
        ox, oy = rng.uniform(-300, 300), rng.uniform(150, 750)
        P = lambda x, y: (ox + x * c - y * sn, oy + x * sn + y * c)
        col = np.full(3, rng.uniform(0.4, 0.95), np.float32) if rng.random() < 0.7 else rand_col(rng, 0.25, 0.9, 0.5)
        h = rng.uniform(95, 260)
        cs = [P(-lx, -ly), P(lx, -ly), P(lx, ly), P(-lx, ly)]
        for i in range(4):
            s.quads.append((*cs[i], *cs[(i + 1) % 4], 0, h, col, False))
        for k, tc in enumerate(((0.75, 0.06, 0.07), (0.06, 0.5, 0.15))):
            tc = np.array(tc, np.float32) * rng.uniform(0.6, 1.3)
            sx, sy = (rng.choice([-1, 1]), -1 if k else 1)
            t = [P(sx * lx, sy * ly), P(sx * (lx - 300), sy * ly), P(sx * lx, sy * (ly - 300))]
            for i in range(3):
                s.quads.append((*t[i], *t[(i + 1) % 3], 0, rng.uniform(55, 65), tc, False))

    def box(s, p, hx, hy, h, a, col, hide=False):
        c, sn = math.cos(a), math.sin(a)
        q = [(p[0] + x * hx * c - y * hy * sn, p[1] + x * hx * sn + y * hy * c) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for i in range(4):
            s.quads.append((*q[i], *q[(i + 1) % 4], 0, h, col * s.rng.uniform(0.6, 1.0), hide))
        s.tops.append((p[0], p[1], c, sn, hx, hy, h, col, hide))

    def place_balls(s):
        rng = s.rng
        n = int(rng.choice([0, 1, 2, 3, 4, 5], p=[0.10, 0.25, 0.25, 0.22, 0.12, 0.06]))
        for i in range(n):
            for _ in range(30):
                k = rng.random()
                kind = "silver" if k < 0.50 else "black" if k < 0.86 else "other"
                R = rng.uniform(19, 28) if kind != "other" else rng.uniform(12, 60)
                y = 90 + 1500 * rng.random() ** 1.5
                if rng.random() < NEAR: y = rng.uniform(110, 420)
                x = rng.uniform(-0.75, 0.75) * (y + 120)
                if rng.random() < 0.25 and s.balls:            # two balls touching
                    b = s.balls[-1]
                    a = rng.uniform(0, 2 * math.pi)
                    x, y = b["p"][0] + math.cos(a) * (R + b["R"] + 1), b["p"][1] + math.sin(a) * (R + b["R"] + 1)
                if all(math.hypot(x - b["p"][0], y - b["p"][1]) >= R + b["R"] for b in s.balls) and \
                        not any(s._near(q, x, y, R) for q in s.quads):
                    break
            else:
                continue
            b = {"p": np.array([x, y, R]), "R": R, "kind": kind, "wob": None, "band": None}
            if kind == "silver":
                b.update(refl=rng.uniform(0.5, 0.95), rough=rng.choice([0, 0.03, 0.08, 0.2, 0.4]),
                         dif=rng.uniform(0, 0.35), col=np.full(3, rng.uniform(0.5, 0.9)), tint=1 + (rng.random(3) - 0.5) * 0.1)
                if rng.random() < MATT:                        # painted silver, brushed or worn: hardly a mirror
                    b.update(refl=rng.uniform(0.03, 0.4), rough=rng.choice([0.2, 0.4, 0.7]), dif=rng.uniform(0.7, 1.1), col=np.full(3, rng.uniform(0.4, 0.85)))
                if rng.random() < 0.3:                         # crumpled foil
                    b["wob"] = (rng.uniform(0.05, 0.35), rng.uniform(4, 14, (4, 3)) * rng.choice([-1, 1], (4, 3)), rng.uniform(0, 6, 4))
            elif kind == "black":
                c = rng.uniform(0.005, 0.07) * (1 + (rng.random(3) - 0.5) * rng.choice([0.1, 0.4, 1.4]))
                b.update(refl=rng.uniform(0.01, 0.07), rough=rng.choice([0, 0.05, 0.2, 0.5]), dif=1, col=c, tint=np.ones(3))
            else:
                c = rand_col(rng, 0.25, 0.9, 1.6)
                b.update(refl=rng.uniform(0.02, 0.06), rough=0.1, dif=1, col=c, tint=np.ones(3))
            if rng.random() < 0.3:                             # seam or stripe
                v = rng.normal(size=3)
                b["band"] = (v / np.linalg.norm(v), rng.uniform(0.01, 0.05), rng.uniform(0.2, 0.7) if kind != "silver" else rng.uniform(0.1, 0.5))
            s.balls.append(b)

    @staticmethod
    def _near(q, x, y, R):
        ax, ay, bx, by = q[:4]
        dx, dy = bx - ax, by - ay
        t = np.clip(((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy + 1e-6), 0, 1)
        return math.hypot(ax + t * dx - x, ay + t * dy - y) < R

    # ---- one ray -> what it hits
    def trace(s, O, D, depth=0, primary=False):
        n = len(D)
        best = np.full(n, 1e9, np.float32)
        col = np.zeros((n, 3), np.float32)
        ident = np.full(n, -1, np.int16)
        # the room, by direction
        az = (np.arctan2(D[:, 0], D[:, 1]) / (2 * np.pi) + 0.5) * 255
        el = np.clip(0.62 - D[:, 2] * 0.62, 0, 1) * 127
        col[:] = s.room[el.astype(np.int32), az.astype(np.int32) & 255]
        # floor
        with np.errstate(all="ignore"):
            t = np.where(D[:, 2] < -1e-4, -O[:, 2] / D[:, 2], 1e9)
        m = t < 4500
        if m.any():
            p = O[m] + D[m] * t[m, None]
            c = s.tex[((p[:, 1] + s.off[1]) / 3).astype(np.int32) & 1023, ((p[:, 0] + s.off[0]) / 3).astype(np.int32) & 1023]
            col[m] = c * s.lit(p)[:, None]
            best[m] = t[m]
        for (x0, y0, x1, y1, z0, z1, c, hide) in s.quads:
            if hide and primary:
                continue
            nx, ny = y1 - y0, x0 - x1
            L2 = nx * nx + ny * ny
            with np.errstate(all="ignore"):
                t = ((x0 - O[:, 0]) * nx + (y0 - O[:, 1]) * ny) / (D[:, 0] * nx + D[:, 1] * ny)
                px, py, pz = O[:, 0] + D[:, 0] * t, O[:, 1] + D[:, 1] * t, O[:, 2] + D[:, 2] * t
                f = ((px - x0) * (x1 - x0) + (py - y0) * (y1 - y0)) / L2
            m = (t > 1) & (t < best) & (f >= 0) & (f <= 1) & (pz >= z0) & (pz <= z1)
            if m.any():
                sh = 0.55 + 0.45 * abs(nx * s.light[0] + ny * s.light[1]) / math.sqrt(L2)
                col[m] = c * (sh * (0.75 + 0.25 * np.clip(pz[m] / 60, 0, 1)))[:, None]
                best[m] = t[m]
        for (cx, cy, c, sn, hx, hy, h, cc, hide) in s.tops:
            if hide and primary:
                continue
            with np.errstate(all="ignore"):
                t = (h - O[:, 2]) / D[:, 2]
                dx, dy = O[:, 0] + D[:, 0] * t - cx, O[:, 1] + D[:, 1] * t - cy
            m = (t > 1) & (t < best) & (np.abs(dx * c + dy * sn) < hx) & (np.abs(-dx * sn + dy * c) < hy)
            col[m] = cc
            best[m] = t[m]
        for i, b in enumerate(s.balls):
            oc = O - b["p"].astype(np.float32)
            B = (oc * D).sum(1)
            disc = B * B - (oc * oc).sum(1) + b["R"] ** 2
            t = np.where(disc > 0, -B - np.sqrt(np.maximum(disc, 0)), 1e9)
            m = (t > 1) & (t < best)
            if not m.any():
                continue
            best[m] = t[m]
            ident[m] = i
            col[m] = s.ball_colour(b, O[m] + D[m] * t[m, None], D[m], depth)
        return col, best, ident

    def lit(s, p):
        """Light on the floor: the soft shadow of every ball and the dark spot right under it."""
        v = np.ones(len(p), np.float32)
        for b in s.balls:
            dx, dy = p[:, 0] - b["p"][0], p[:, 1] - b["p"][1]
            d2 = (dx * dx + dy * dy) / b["R"] ** 2
            v *= 1 - s.ao * np.exp(-d2 * 1.1)
            k = b["R"] / s.light[2]
            sx, sy = dx + s.light[0] * k, dy + s.light[1] * k
            u = (sx * s.light[0] + sy * s.light[1]) * s.light[2]
            q = np.sqrt(sx * sx + sy * sy - (sx * s.light[0] + sy * s.light[1]) ** 2 + 0 * u) / b["R"]
            v *= 1 - s.shadow * np.clip((1 + s.soft / 2 - q) / s.soft, 0, 1)
        return v

    def ball_colour(s, b, P, D, depth):
        N = ((P - b["p"]) / b["R"]).astype(np.float32)
        dif = 0.35 + 0.35 * np.clip(N[:, 2], -1, 1) + 0.6 * np.clip(N @ s.light, 0, 1)
        out = (b["col"] * dif[:, None] * b["dif"]).astype(np.float32)
        if depth < 2:
            n2 = N
            if b["wob"] is not None:
                a, f, ph = b["wob"]
                w = np.stack([np.sin(N @ f[i] + ph[i]) for i in range(4)], 1)
                n2 = N + a * np.stack([w[:, 0] * w[:, 1], w[:, 1] + w[:, 2] * 0.5, w[:, 3] * w[:, 0]], 1)
            acc = np.zeros((len(P), 3), np.float32)
            k = 1 if b["rough"] == 0 or depth else 3
            for _ in range(k):
                nn = n2 + s.rng.normal(0, b["rough"] * 0.5, N.shape) if b["rough"] else n2
                nn = nn / np.linalg.norm(nn, axis=1, keepdims=True)
                R = D - 2 * (D * nn).sum(1, keepdims=True) * nn
                R = (R / np.linalg.norm(R, axis=1, keepdims=True)).astype(np.float32)
                acc += s.trace((P + N * 0.3).astype(np.float32), R, depth + 1)[0]
            cos = np.clip(-(D * N).sum(1), 0, 1)
            fr = b["refl"] + (1 - b["refl"]) * (1 - cos) ** 5 * 0.8
            out += acc / k * (fr[:, None] * b["tint"]).astype(np.float32)
        if b["band"] is not None:
            ax, wd, br = b["band"]
            m = np.abs(N @ ax) < wd
            out[m] = br
        return out


def make(rng, assets):
    s = Scene(rng, assets)
    f = 464.5 * rng.uniform(0.93, 1.07)
    cx, cy = 322 + rng.uniform(-8, 8), 246 + rng.uniform(-8, 8)
    ch, pitch, roll = rng.uniform(150, 270), math.radians(rng.uniform(8, 52)), math.radians(rng.normal(0, 2))
    u, v = np.meshgrid((np.arange(W, dtype=np.float32) + 0.5 - cx) / f, (np.arange(H, dtype=np.float32) + 0.5 - cy) / f)
    cr, sr = math.cos(roll), math.sin(roll)
    u, v = u * cr - v * sr, u * sr + v * cr
    cp, sp = math.cos(pitch), math.sin(pitch)
    D = np.stack([u, cp - v * sp, -sp - v * cp], -1).reshape(-1, 3)
    D /= np.linalg.norm(D, axis=1, keepdims=True)
    O = np.zeros_like(D)
    O[:, 2] = ch
    img, _, ident = s.trace(O, D, primary=True)
    img, ident = img.reshape(H, W, 3), ident.reshape(H, W)
    # the arm of the robot, cut out of real pictures: it covers a part of the view, its dome is NOT a ball
    if len(assets["arms"]) and rng.random() < 0.55:
        a, m = assets["arms"][rng.integers(len(assets["arms"]))]
        M = cv2.getRotationMatrix2D((W * 0.8, 60), rng.uniform(-14, 14), rng.uniform(0.8, 1.25))
        M[:, 2] += rng.uniform([-70, -60], [60, 90])
        a = cv2.warpAffine(a, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        m = cv2.warpAffine(m, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        if rng.random() < 0.25:
            a, m = a[:, ::-1], m[:, ::-1]
        img = img * (1 - m[..., None]) + a * m[..., None] * rng.uniform(0.7, 3.5)
        ident = np.where(m > 0.5, -1, ident)
    boxes = []
    for i, b in enumerate(s.balls):
        q = b["p"] - np.array([0, 0, ch])
        X, Y, Z = q[0], -(q[1] * sp + q[2] * cp), q[1] * cp - q[2] * sp
        if Z < b["R"] * 1.3 or b["kind"] == "other":
            continue
        xc, yc = X / Z, Y / Z
        xc, yc = xc * cr + yc * sr, -xc * sr + yc * cr
        x, y, r = cx + f * xc, cy + f * yc, f * b["R"] / math.sqrt(Z * Z - b["R"] ** 2)
        if x < -r or y < -r or x > W + r or y > H + r:
            continue
        vis = float((ident == i).sum()) / (math.pi * r * r)
        boxes.append((x, y, r, SILVER if b["kind"] == "silver" else BLACK, vis))
    return camera_look(rng, img), boxes


def camera_look(rng, img):
    """Brightness, colours, blur and noise of a real little camera."""
    med = float(np.percentile(img, 60)) + 1e-3
    img = img * (rng.uniform(0.12, 0.8) / med) * (1 + (rng.random(3) - 0.5) * 0.35).astype(np.float32)
    if rng.random() < 0.5:                                     # light from one side
        g = np.linspace(rng.uniform(0.5, 1), rng.uniform(0.5, 1), W, dtype=np.float32)[None, :, None]
        img = img * g * np.linspace(rng.uniform(0.6, 1), rng.uniform(0.6, 1), H, dtype=np.float32)[:, None, None]
    img = np.clip(img, 0, 1) ** rng.uniform(0.5, 1.1)
    if rng.random() < 0.6:
        img = cv2.GaussianBlur(img, (0, 0), rng.uniform(0.4, 1.8))
    if rng.random() < 0.2:                                     # the robot is turning
        k = int(rng.integers(3, 15))
        ker = np.zeros((k, k), np.float32)
        cv2.line(ker, (0, int(rng.integers(k // 3, k))), (k - 1, int(rng.integers(0, k))), 1, 1)
        img = cv2.filter2D(img, -1, ker / max(ker.sum(), 1e-3))
    n = rng.uniform(0, 0.03)
    img = img + rng.normal(0, 1, img.shape).astype(np.float32) * n
    img = np.clip(img * 255, 0, 255).astype(np.uint8)
    if rng.random() < 0.7:
        img = cv2.imdecode(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, int(rng.integers(45, 96))])[1], 1)
    return img
