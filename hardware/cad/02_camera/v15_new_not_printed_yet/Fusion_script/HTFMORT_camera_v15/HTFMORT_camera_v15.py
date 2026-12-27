# HTFMORT camera support v15 - native Fusion 360 model (sketches, extrudes, user parameters).
#
# HOW TO USE
#   Utilities > Scripts and Add-Ins > green "+" > Script from my computer > pick this folder > Run.
#   Run it inside your robot design: the support appears at its place on the upper deck.
#   (Or run it in a new design. A "Part" document can hold only one part, so there the script offers to open a new design.)
#   Afterwards everything is a normal Fusion design: change sizes in Modify > Change Parameters,
#   or edit any sketch / extrude in the timeline (every feature has a name).
#
# AXES (millimetres)
#   cam_frame: same as the chassis file.  X = across the robot (middle = 9).  Y = towards the BACK.  Z = up.
#   cam_tray:  built lying on its back.   X = the same.  Y = from the tilt axis away from the camera.  Z = towards the back of the camera.
#              Its zero point is the tilt axis.  The finished tray is placed on the frame, tilted by TILT degrees.

import math
import traceback

TILT = 50.0                                                     # only for the picture: how far the camera looks down

# ----------------------------------------------------------------------------------------------------------------
# 1. PARAMETERS  (name, value or expression, what it is).  They become User Parameters in Fusion.
#    If a parameter already exists in the design, its value there is used.
# ----------------------------------------------------------------------------------------------------------------
PARAMETERS = [
    # --- screw holes (same names and values as in the arm script)
    ('m2_hole',        2.5,   'M2 clearance hole'),
    ('m3_hole',        3.4,   'M3 clearance hole'),
    ('m4_hole',        4.5,   'M4 clearance hole'),
    ('insert_top_d',   4.85,  'M3 heat-set insert: first diameter'),
    ('insert_top_h',   3.2,   'M3 heat-set insert: depth of the first diameter'),
    ('insert_low_d',   4.2,   'M3 heat-set insert: second diameter'),
    ('insert_depth',   7.0,   'M3 heat-set insert: total depth'),
    ('nut_m2',         4.4,   'M2 nut pocket, across flats'),
    ('nut_m3',         5.8,   'M3 nut slot, across flats'),
    ('nut_m3_h',       2.8,   'M3 nut slot, height'),
    ('nut_floor',      3.0,   'plastic between the deck and the nut'),
    ('nut_m4',         7.3,   'M4 nut pocket, across flats'),
    # --- tilt axis (same place as before) and deck
    ('tilt_y',         -94.89, 'tilt axis, Y in the chassis'),
    ('tilt_z',         178.85, 'tilt axis, height in the chassis'),
    ('deck_top',       140.23, 'top of the upper deck'),
    ('axis_hole',      4.15,  'tray: hole for the M4 tilt screw (tight on purpose)'),
    ('sleeve_d',       6.75,  'hinge sleeve: outside diameter, the tray turns on it'),
    ('sleeve_hole',    7.2,   'frame: hole the hinge sleeve turns in'),
    ('sleeve_play',    0.25,  'hinge sleeve: how much longer than the cheek is thick, so the screw never brakes'),
    # --- camera OAK-D Lite
    ('cam_mid',        66.5,  'middle of the camera, X'),
    ('cam_w',          91.0,  'camera width'),
    ('cam_top',        41.07, 'tilt axis to the top edge of the camera'),
    ('cam_low',        13.07, 'tilt axis to the bottom edge of the camera'),
    ('cam_back',       7.2,   'tilt axis to the back of the camera'),
    ('cam_d',          17.45, 'camera depth'),
    ('cam_play',       0.4,   'play around the camera'),
    ('cam_m4_y',       31.5,  'tilt axis to the two M4 threads of the camera'),
    ('cam_m4_dx',      37.5,  'M4 threads: distance from the middle'),
    ('usb_x',          50.95, 'middle of the USB plug, X'),
    ('usb_w',          15.0,  'opening for the USB plug'),
    # --- tray
    ('tray_back',      4.5,   'thickness of the back (M4 x 8 or M4 x 10 fit)'),
    ('tray_rim',       2.8,   'thickness of the rim around the camera'),
    ('tray_lip',       0.6,   'the rim stands this far in front of the glass'),
    # --- left side: hinge and end stop
    ('left_x',         26.5,  'left cheek, outer face'),
    ('left_t',         5.5,   'left cheek, thickness'),
    ('brake_gap',      0.2,   'gap between cheek and tray'),
    ('ear_t',          8.0,   'left ear of the tray, thickness'),
    ('brake_r',        18.0,  'tilt axis to the brake screw'),
    # --- right side: servo ES08MA
    ('servo_x',        76.9,  'the face of the servo where the shaft comes out'),
    ('right_t',        5.4,   'right cheek, thickness'),
    ('servo_l',        23.0,  'servo body length'),
    ('servo_w',        11.5,  'servo body width'),
    ('servo_off',      5.75,  'shaft to the near end of the servo body'),
    ('servo_play',     0.35,  'play around the servo body'),
    ('servo_s1',       8.05,  'shaft to the near ear screw'),
    ('servo_s2',       19.55, 'shaft to the far ear screw'),
    ('horn_x',         70.5,  'floor of the horn pocket, X'),
    ('horn_r1',        3.3,   'horn arm: half width at the shaft + play'),
    ('horn_r2',        2.35,  'horn arm: half width at the tip + play'),
    ('horn_tip',       15.8,  'shaft to the end of the horn pocket'),
    # --- frame
    ('front_y',        -111.9, 'front face of the frame'),
    ('rear_y',         -63.5, 'rear face of the frame'),
    ('wall_t',         4.0,   'front and rear wall'),
    ('foot_h',         10.0,  'height of the feet'),
]


# ----------------------------------------------------------------------------------------------------------------
# 2. Small helper: a number that remembers its formula, so the sketches stay linked to the parameters
# ----------------------------------------------------------------------------------------------------------------
class E:
    def __init__(self, val, txt=None):
        self.val = float(val)
        self.txt = txt if txt is not None else '%s mm' % repr(round(self.val, 4))
        self.linked = txt is not None
        self.minus = None

    def _bin(self, o, op, swap=False):
        o = o if isinstance(o, E) else E(o)
        a, b = (o, self) if swap else (self, o)
        v = a.val + b.val if op == '+' else a.val - b.val
        if not (a.linked or b.linked):
            return E(v)
        if abs(b.val) < 1e-9 and not b.linked:
            return a
        if op == '+' and not a.linked:                         # number first: put the formula first
            a, b = b, a
            if abs(b.val) < 1e-9:
                return a
        if not b.linked and b.val < 0:                         # no "+ -5 mm" in the formulas
            b, op = E(-b.val), ('-' if op == '+' else '+')
        return E(v, '(%s %s %s)' % (a.txt, op, b.txt))

    def __add__(self, o): return self._bin(o, '+')
    def __radd__(self, o): return self._bin(o, '+', True)
    def __sub__(self, o): return self._bin(o, '-')
    def __rsub__(self, o): return self._bin(o, '-', True)

    def __neg__(self):
        if not self.linked:
            return E(-self.val)
        if self.minus is not None:                             # -(-x) = x
            return self.minus
        r = E(-self.val, '(0 mm - %s)' % self.txt)
        r.minus = self
        return r

    def __mul__(self, f):
        if not self.linked:
            return E(self.val * f)
        if f < 0:
            return -(self * -f)
        return self if f == 1 else E(self.val * f, '(%s * %s)' % (self.txt, repr(round(f, 6))))

    __rmul__ = __mul__
    def __truediv__(self, f): return self * (1.0 / f)


def e(v):
    return v if isinstance(v, E) else E(v)


# 2D shapes for one sketch.  Coordinates: extrude along Y -> (x, z);  along X -> (y, z);  along Z -> (x, y)
def Poly(pts): return ('poly', [(e(u), e(v)) for u, v in pts])
def Rect(u0, u1, v0, v1): return Poly([(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
def Circ(u, v, d): return ('circ', (e(u), e(v)), e(d))


def Octa(u0, u1, v0, v1, c):
    """rectangle with 45 degree corners: c = one size, or (u0v0, u1v0, u1v1, u0v1)"""
    a, b, d, f = c if isinstance(c, tuple) else (c, c, c, c)
    p = []
    p += [(u0 + a, v0)] if a else [(u0, v0)]
    p += [(u1 - b, v0), (u1, v0 + b)] if b else [(u1, v0)]
    p += [(u1, v1 - d), (u1 - d, v1)] if d else [(u1, v1)]
    p += [(u0 + f, v1), (u0, v1 - f)] if f else [(u0, v1)]
    p += [(u0, v0 + a)] if a else []
    return Poly(p)


def insert(k, name, axis, u, v, surface, into):
    """M3 heat-set insert hole. surface = where it starts, into = +1 / -1 direction into the part"""
    p, s = k.p, e(surface)
    if into > 0:
        k.ext(name + ' top', axis, s, s + p.insert_top_h, [Circ(u, v, p.insert_top_d)], 'cut')
        k.ext(name + ' low', axis, s, s + p.insert_depth, [Circ(u, v, p.insert_low_d)], 'cut')
    else:
        k.ext(name + ' top', axis, s - p.insert_top_h, s, [Circ(u, v, p.insert_top_d)], 'cut')
        k.ext(name + ' low', axis, s - p.insert_depth, s, [Circ(u, v, p.insert_low_d)], 'cut')


# ----------------------------------------------------------------------------------------------------------------
# 3. THE PARTS
# ----------------------------------------------------------------------------------------------------------------
SERVO_DEG = 35.0                                                # the long side of the servo points back and up by this angle


def turn(u, v, deg):
    """point (u, v) turned by deg degrees around the tilt axis.  u and v may be parameters"""
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return e(u) * c - e(v) * s, e(u) * s + e(v) * c


def Hex(af, u, v, deg=0.0):
    """nut pocket"""
    r = e(af) * 0.57735
    return Poly([(e(u) + r * math.cos(math.radians(deg + 60 * i)), e(v) + r * math.sin(math.radians(deg + 60 * i))) for i in range(6)])


def Arc(r, half, a0, a1, n=9):
    """slot around the zero point: radius r, half width half, from a0 to a1 degrees"""
    r, half = e(r), e(half)
    out = []
    at = lambda q, a: (q * math.cos(math.radians(a)), q * math.sin(math.radians(a)))
    out += [at(r + half, a0 + (a1 - a0) * i / n) for i in range(n + 1)]
    m = at(r, a1)
    out += [(m[0] + half * math.cos(math.radians(a1 + b)), m[1] + half * math.sin(math.radians(a1 + b))) for b in (45, 90, 135)]
    out += [at(r - half, a1 - (a1 - a0) * i / n) for i in range(n + 1)]
    m = at(r, a0)
    out += [(m[0] + half * math.cos(math.radians(a0 + b)), m[1] + half * math.sin(math.radians(a0 + b))) for b in (225, 270, 315)]
    return out


BRAKE_Z = 2.3                                                   # brake screw: a little behind the tilt axis, in the middle of the ear
BRAKE_A = math.degrees(math.asin(BRAKE_Z / 18.0))


def nut_slot(k, name, u, v, d, side):
    """M3 screw from below, nut pushed in from the side: the screw pulls the nut down onto the floor of its slot"""
    p = k.p
    w, r, s, o = p.nut_m3 * 0.5, p.nut_m3 * 0.57735, p.m3_hole * 0.5, 1.0
    f = d + p.nut_floor
    n = f + p.nut_m3_h
    if side == 'left':
        slot = [(u + r, v), (u + r * 0.5, v + w), (p.left_x - o, v + w), (p.left_x - o, v - w), (u + r * 0.5, v - w)]
        step = Rect(u - s, u + s, v - w, v + w)
    else:
        b = p.rear_y + 7 + o
        slot = [(u, v - r), (u + w, v - r * 0.5), (u + w, b), (u - w, b), (u - w, v - r * 0.5)]
        step = Rect(u - w, u + w, v - s, v + s)
    k.ext(name + ' screw M3', 'Z', d - 1, n, [Circ(u, v, p.m3_hole)], 'cut')
    k.ext(name + ' nut slot', 'Z', f, n, [Poly(slot)], 'cut')
    # room for the end of the screw, in two steps so that the roof of the slot prints without supports
    k.ext(name + ' step', 'Z', n - 0.1, n + 0.2, [step], 'cut')
    k.ext(name + ' screw end', 'Z', n, d + 8.4, [Rect(u - s, u + s, v - s, v + s)], 'cut')


def frame(k):
    """one piece: two cheeks, front and rear wall, feet on the deck holes.  Prints as it stands, no supports"""
    p = k.p
    k.part('cam_frame')
    y, z, d = p.tilt_y, p.tilt_z, p.deck_top
    at = lambda pts: Poly([(y + u, v if v is d else z + v) for u, v in pts])
    f, r = p.front_y - y, p.rear_y - y                          # front and rear face, seen from the tilt axis
    xl, xr = p.left_x, p.servo_x + 0.1
    k.ext('left cheek', 'X', xl, xl + p.left_t, [at([(f, d), (f, -21), (-9, -6), (-8.4, 2.5), (-4, 8.2), (4, 8.2), (10, 5), (24.5, 3), (r, -4), (r, d)])], 'new')
    # right cheek: a frame around the turned servo window, standing on a wide base
    q = lambda l, w: turn(l, w, SERVO_DEG)
    top = p.servo_w * 0.5 + p.servo_play + 2.7
    far = p.servo_s2 + 4.6
    k.ext('front wall', 'Y', p.front_y, p.front_y + p.wall_t,
          [Poly([(xl, d), (xr + p.right_t, d), (xr + p.right_t, z - 21), (xr - 1, z - 21), (xr - 6, z - 26), (xl + p.left_t + 6, z - 26), (xl + p.left_t + 1, z - 21), (xl, z - 21)])])
    k.ext('right cheek', 'X', xr, xr + p.right_t, [at([(f, d), (f, -21), (-10.4, -7.5), (-8.4, 1.5), q(1.2, top), q(far, top), q(far, -9.5), (r, -5), (r, d)])])
    # rear wall: high at the cheeks, low in the middle for the USB cable
    a, b = p.usb_x - p.usb_w * 0.5, p.usb_x + p.usb_w * 0.5
    low = d + p.foot_h
    k.ext('rear wall', 'Y', p.rear_y - p.wall_t, p.rear_y,
          [Poly([(xl, d), (xr + p.right_t, d), (xr + p.right_t, z - 10), (xr - 1, z - 10), (b + 5, z - 20), (b, z - 20), (b, low), (a, low), (a, z - 20), (a - 4, z - 20), (xl + p.left_t + 1, z - 10), (xl, z - 10)])])
    k.ext('left foot', 'Z', d, d + p.foot_h, [Octa(xl, xl + 9.4, p.front_y, y + 9, (0, 0, 4, 0))])
    k.ext('rear foot', 'Z', d, d + p.foot_h, [Octa(47.3, 80.4, p.rear_y - p.wall_t, p.rear_y + 7, (0, 0, 4, 4))])
    for n, u, v in (('left front', 30.67, -102.27), ('left rear', 30.67, -92.27), ('rear 1', 52.8, -61.72), ('rear 2', 66.37, -61.72), ('rear 3', 74.37, -61.72)):
        nut_slot(k, 'deck ' + n, u, v, d, 'left' if 'left' in n else 'back')
    m = (p.left_x + p.left_t + xr) * 0.5
    k.ext('cable gate in front', 'Y', p.front_y - 1, p.front_y + p.wall_t + 1, [Poly([(m - 11, d - 1), (m + 11, d - 1), (m + 11, d + 4), (m + 5, d + 10), (m - 5, d + 10), (m - 11, d + 4)])], 'cut')
    # left: hinge sleeve and curved slot (stays empty, or a screw with a spring)
    k.ext('hole for the hinge sleeve', 'X', xl - 1, xl + p.left_t + 1, [Circ(y, z, p.sleeve_hole)], 'cut')
    slot = Arc(p.brake_r, p.m3_hole * 0.5 + 0.1, 25 - 90 + BRAKE_A, 75 - 90 + BRAKE_A)
    k.ext('slot for a soft brake', 'X', xl - 1, xl + p.left_t + 1, [Poly([(y + u, z + v) for u, v in slot])], 'cut')
    # right: window for the servo, key slot for its horn, ear screws M2 with nuts on the inside
    h, o = p.servo_w * 0.5 + p.servo_play, p.servo_play
    n0, n1 = -(p.servo_off + o), p.servo_l - p.servo_off + o
    put = lambda pts: Poly([(y + u, z + v) for u, v in pts])
    k.ext('servo window', 'X', xr - 1, xr + p.right_t + 1, [put([q(n0, -h), q(n1, -h), q(n1, h), q(n0, h)])], 'cut')
    # the window stays open at the top: a bar there would have to start in the air
    k.ext('servo window open at the top', 'X', xr - 1, xr + p.right_t + 1, [put([q(n0 - 0.1, h - 0.1), q(n1, h - 0.1), q(n1, h + 9), q(n0 - 0.1, h + 9)])], 'cut')
    k.ext('no thin tip beside the window', 'X', xr - 1, xr + p.right_t + 1, [put([q(n0 - 9, 3.6), q(n0 + 0.1, 3.6), q(n0 + 0.1, h + 9), q(n0 - 9, h + 9)])], 'cut')
    g = lambda l, w: turn(l, w, TILT - 90)
    k.ext('key slot for the horn', 'X', xr - 1, xr + p.right_t + 1, [put([g(0, -4.4), g(p.horn_tip - 1.5, -4.4), g(p.horn_tip + 1, -2), g(p.horn_tip + 1, 2), g(p.horn_tip - 1.5, 4.4), g(0, 4.4)])], 'cut')
    ears = [q(-p.servo_s1, 0), q(p.servo_s2, 0)]
    k.ext('servo screws M2', 'X', xr - 1, xr + p.right_t + 1, [Circ(y + u, z + v, p.m2_hole) for u, v in ears], 'cut')
    k.ext('servo nuts M2', 'X', xr - 1, xr + 2, [Hex(p.nut_m2, y + u, z + v, SERVO_DEG) for u, v in ears], 'cut')
    k.ext('zip tie slots for the USB cable', 'Y', p.rear_y - p.wall_t - 1, p.rear_y + 1, [Rect(a - 3.6, a - 1.8, z - 25.5, z - 21.8), Rect(b + 1.8, b + 3.6, z - 25.5, z - 21.8)], 'cut')


def tray(k):
    """one piece: back, rim around the camera, two ears on the tilt axis.  Prints lying on its back, no supports"""
    p = k.p
    k.part('cam_tray', True)
    c, w, o, t = p.cam_mid, p.cam_w * 0.5, p.cam_play, p.tray_rim
    zb = p.cam_back + p.tray_back                               # outside of the back = print bed
    zf = p.cam_back - p.cam_d - p.tray_lip                      # front edge of the rim
    y0, y1 = -(p.cam_top + o), -(p.cam_low - o)                 # inside of the rim, top and bottom of the camera
    out = p.tray_rim
    k.ext('body', 'Z', zf, zb, [Octa(c - w - o - out, c + w + o + out, y0 - out, y1 + out, (5, 1.5, 1.5, 5))], 'new')
    k.ext('room for the camera', 'Z', zf - 1, p.cam_back, [Octa(c - w - o, c + w + o, y0, y1, 1.8)], 'cut')
    # ears
    xe = p.left_x + p.left_t + p.brake_gap
    ye = y1 + 0.5
    k.ext('left ear', 'X', xe, xe + p.ear_t, [Poly([(ye, -8), (3, -8), (9, -4.5), (20, -4.5), (24, -0.5), (24, zb), (ye, zb)])])
    xh = 73.0
    k.ext('right ear', 'X', 62.0, xh, [Poly([(ye, -8), (13, -8), (19.5, -3.5), (19.5, zb), (ye, zb)])])
    k.ext('block for the clamp screws', 'X', xh - 0.5, p.servo_x - 0.9, [Rect(2.2, 19.5, 4.6, zb)])
    k.ext('room for the gear bump of the servo', 'X', p.servo_x - 2.2, 80, [Circ(0, 0, 18.8)], 'cut')
    # camera screws, windows for air
    k.ext('camera screws M4', 'Z', p.cam_back - 1, zb + 1, [Circ(c - p.cam_m4_dx, -p.cam_m4_y, p.m4_hole), Circ(c + p.cam_m4_dx, -p.cam_m4_y, p.m4_hole)], 'cut')
    k.ext('air windows', 'Z', p.cam_back - 1, zb + 1, [Octa(c - 28, c - 3, y0 + 5, y1 - 9, 4), Octa(c + 3, c + 28, y0 + 5, y1 - 9, 4)], 'cut')
    a, b = p.usb_x - p.usb_w * 0.5, p.usb_x + p.usb_w * 0.5
    k.ext('room for the servo ears', 'Z', zf - 1, zb + 1, [Rect(p.servo_x - 0.3, p.servo_x + 8, y1 + out - 1.3, y1 + out + 1)], 'cut')
    k.ext('opening for the USB plug', 'Y', y1 - 0.5, y1 + out + 1, [Poly([(a, zf - 1), (b, zf - 1), (b, 0.5), (b - 1.5, 2), (a + 1.5, 2), (a, 0.5)])], 'cut')
    # left ear: tilt screw with captive nut, brake screw
    k.ext('tilt screw M4', 'X', xe - 1, xe + p.ear_t + 1, [Circ(0, 0, p.axis_hole)], 'cut')
    k.ext('tilt nut M4', 'X', xe + p.ear_t - 3.4, xe + p.ear_t + 1, [Hex(p.nut_m4, 0, 0, 30)], 'cut')
    by = p.brake_r * math.cos(math.radians(BRAKE_A))
    insert(k, 'brake screw', 'X', by, p.brake_r * math.sin(math.radians(BRAKE_A)), xe, 1)
    # right ear: pocket for the servo horn, two screws from the back clamp it
    k.ext('room for the horn hub', 'X', xh - 1.1, 80, [Circ(0, 0, 11.6)], 'cut')
    k.ext('horn hub', 'X', p.horn_x, 80, [Circ(0, 0, 8.6)], 'cut')
    r1, r2, tip = p.horn_r1, p.horn_r2, p.horn_tip
    k.ext('horn pocket', 'X', p.horn_x, 80, [Poly([(0, -r1), (13.5, -r2), (tip - 1, -r2), (tip, -r2 + 1), (tip, r2 - 1), (tip - 1, r2), (13.5, r2), (0, r1)])], 'cut')
    for n, v in (('inner', 6.5), ('outer', 13.4)):
        k.ext('clamp screw ' + n, 'Z', 0.5, zb + 1, [Circ(71.75, v, p.m3_hole)], 'cut')
        insert(k, 'clamp insert ' + n, 'Z', 71.75, v, zb, -1)


def sleeve(k):
    """hinge sleeve: the M4 screw presses it onto the tray, the frame turns freely around it.  Prints standing on its flange"""
    p = k.p
    k.part('hinge_sleeve', True)
    b = p.left_x + p.left_t + p.brake_gap                       # touches the ear of the tray
    a = p.left_x - p.sleeve_play                                # inside of the flange
    k.ext('sleeve', 'X', a - 0.5, b, [Circ(0, 0, p.sleeve_d)], 'new')
    k.ext('flange', 'X', a - 1.6, a, [Circ(0, 0, 11.6)])
    k.ext('screw M4', 'X', a - 3, b + 1, [Circ(0, 0, 4.3)], 'cut')


def hardware(k):
    """the bought parts, only to look at"""
    p = k.p
    y, z = p.tilt_y, p.tilt_z
    q = lambda l, w: turn(l, w, SERVO_DEG)
    put = lambda pts: Poly([(y + u, z + v) for u, v in pts])
    k.part('REF_camera_servo')
    h, x = p.servo_w * 0.5, p.servo_x
    n0, n1 = -p.servo_off, p.servo_l - p.servo_off
    k.ext('body', 'X', x, x + 24, [put([q(n0, -h), q(n1, -h), q(n1, h), q(n0, h)])], 'new')
    k.ext('ears', 'X', x + 5.5, x + 7.3, [put([q(n0 - 4.6, -h), q(n1 + 4.6, -h), q(n1 + 4.6, h), q(n0 - 4.6, h)])])
    k.ext('shaft bump', 'X', x - 1.5, x + 0.5, [Circ(y, z, 11.8)])
    k.ext('gear bump', 'X', x - 1.5, x + 0.5, [Circ(y + q(6.3, 0)[0], z + q(6.3, 0)[1], 5)])
    k.part('REF_servo_horn', True)
    k.ext('hub', 'X', x - 4, x - 1.5, [Circ(0, 0, 6)], 'new')
    k.ext('arm', 'X', x - 6, x - 4, [Poly([(-3, -2), (0, -3), (13.5, -2), (15.5, -1), (15.5, 1), (13.5, 2), (0, 3), (-3, 2)])])
    k.part('REF_camera', True)
    c, w = p.cam_mid, p.cam_w * 0.5
    k.ext('camera', 'Z', p.cam_back - p.cam_d, p.cam_back, [Octa(c - w, c + w, -p.cam_top, -p.cam_low, 2.9)], 'new')
    k.ext('USB plug', 'Y', -p.cam_low - 0.5, 10, [Rect(p.usb_x - 6.2, p.usb_x + 6.2, -8, -1)])
    k.ext('USB cable', 'Y', 9.5, 35, [Rect(p.usb_x - 3.5, p.usb_x + 3.5, -8, -1)])


def build_all(k):
    frame(k)
    tray(k)
    sleeve(k)
    hardware(k)


# ----------------------------------------------------------------------------------------------------------------
# 4. FUSION: turns every ext() above into a named sketch + feature
# ----------------------------------------------------------------------------------------------------------------
class Params:
    pass


def make_params(design, core):
    """creates the user parameters (or reads them, if they exist) and returns them as linked numbers"""
    p = Params()
    up = design.userParameters
    for name, value, note in PARAMETERS:
        par = up.itemByName(name)
        if not par:
            txt = value if isinstance(value, str) else '%s mm' % value
            par = up.add(name, core.ValueInput.createByString(txt), 'mm', note)
        setattr(p, name, E(par.value * 10.0, name))
    return p


class FusionKernel:
    AX = {'X': 0, 'Y': 1, 'Z': 2}
    UV = {'X': (1, 2), 'Y': (0, 2), 'Z': (0, 1)}

    def __init__(self, app, design, parent, core, fusion, progress=None):
        self.app, self.design, self.parent, self.core, self.fu = app, design, parent, core, fusion
        self.p = make_params(design, core)
        self.comp, self.occ, self.progress = None, None, progress
        self.occs, self.notes, self.count, self.groups, self.t0 = [], [], 0, [], None
        self.flip = {}
        self.calibrate()

    def calibrate(self):
        """makes a small test block on each plane to be sure which way this Fusion version extrudes, then deletes it"""
        occ = self.parent.occurrences.addNewComponent(self.core.Matrix3D.create())
        self.comp = occ.component
        for axis in 'XYZ':
            want = {self.UV[axis][0]: (1.0, 2.0), self.UV[axis][1]: (3.0, 5.0), self.AX[axis]: (7.0, 8.0)}
            for flip in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
                self.flip[axis] = flip
                f = self.make_ext('test', axis, E(70), E(80), [Rect(10, 20, 30, 50)], 'new')
                bb = f.bodies.item(0).boundingBox
                lo, hi = (bb.minPoint.x, bb.minPoint.y, bb.minPoint.z), (bb.maxPoint.x, bb.maxPoint.y, bb.maxPoint.z)
                ok = all(abs(lo[i] - a) < 1e-3 and abs(hi[i] - b) < 1e-3 for i, (a, b) in want.items())
                f.deleteMe()
                if ok:
                    break
            else:
                raise RuntimeError('Could not find the extrude direction on the %s plane' % axis)
        try:
            occ.deleteMe()
        except Exception:
            occ.isLightBulbOn = False

    # -- parts
    def part(self, name, turned=False):
        self.close_group()
        if self.occ:
            self.occ.isLightBulbOn = False                    # hide finished parts, so new features can't touch them
        place = self.core.Matrix3D.create()
        if turned:                                              # tray, horn and camera: tilted, on the tilt axis
            place.setToRotation(math.radians(TILT - 90), self.core.Vector3D.create(1, 0, 0), self.core.Point3D.create(0, 0, 0))
            place.translation = self.core.Vector3D.create(0, self.p.tilt_y.val / 10.0, self.p.tilt_z.val / 10.0)
        self.occ = self.parent.occurrences.addNewComponent(place)
        self.comp = self.occ.component
        self.comp.name = name
        self.occs.append(self.occ)
        self.t0 = self.design.timeline.count
        self.part_name = name
        self.first = True

    def close_group(self):
        if self.t0 is not None and self.design.timeline.count - 1 > self.t0:
            self.groups.append((self.part_name, self.t0, self.design.timeline.count - 1))
        self.t0 = None

    def check(self):
        """compares the finished parts with the tested model (only when all parameters have their original value)"""
        vals = {}
        for name, value, note in PARAMETERS:
            vals[name] = eval(value.replace(' mm', ''), {}, vals) if isinstance(value, str) else value
        if any(abs(vals[n] - getattr(self.p, n).val) > 1e-6 for n in vals):
            return None
        bad = []
        for o in self.occs:
            c = o.component
            want = VOLUMES.get(c.name)
            if want is None:
                continue
            got = sum(c.bRepBodies.item(i).volume for i in range(c.bRepBodies.count)) * 1000.0
            if c.bRepBodies.count != 1 or abs(got - want) > 0.004 * want:
                bad.append('%s: %d bodies, %.0f mm3 (should be 1 body, %.0f mm3)' % (c.name, c.bRepBodies.count, got, want))
        return bad

    def finish(self):
        self.close_group()
        for o in self.occs:
            o.isLightBulbOn = True
            if o.component.name.startswith('REF_'):
                try:
                    o.component.opacity = 0.5
                except Exception:
                    pass
        for name, a, b in reversed(self.groups):              # last first: grouping changes the later positions
            try:
                self.design.timeline.timelineGroups.add(a, b).name = name
            except Exception:
                pass

    # -- helpers
    def plane(self, axis):
        c = self.comp
        return {'X': c.yZConstructionPlane, 'Y': c.xZConstructionPlane, 'Z': c.xYConstructionPlane}[axis]

    def p3(self, axis, u, v, w=0.0):
        """model point in cm"""
        q = [0.0, 0.0, 0.0]
        q[self.UV[axis][0]], q[self.UV[axis][1]], q[self.AX[axis]] = u / 10.0, v / 10.0, w / 10.0
        return self.core.Point3D.create(*q)

    def axes(self, sk, axis, w=0.0):
        """how the sketch's own x, y lie in the model: for each model direction u, v -> (sketch direction, sign), and the side the sketch faces"""
        o = sk.modelToSketchSpace(self.p3(axis, 0, 0, w))
        out = []
        for d in ((10, 0), (0, 10)):
            t = sk.modelToSketchSpace(self.p3(axis, d[0], d[1], w))
            dx, dy = t.x - o.x, t.y - o.y
            out.append(('x', 1 if dx > 0 else -1) if abs(dx) > abs(dy) else ('y', 1 if dy > 0 else -1))
        n = sk.modelToSketchSpace(self.p3(axis, 0, 0, w + 10))
        return out, (1 if n.z - o.z > 0 else -1)

    def vi(self, x, sign=1):
        return self.core.ValueInput.createByString((x if sign > 0 else -x).txt)

    def lock(self, sk, pt, d, value):
        """ties a sketch point to the origin in sketch direction d ('x' or 'y') with a dimension that carries the formula"""
        val = value.val / 10.0
        get = lambda: getattr(pt.geometry, d)
        try:
            g = pt.geometry
            if abs(g.x) < 1e-6 and abs(g.y) < 1e-6:            # exactly on the origin
                if d == 'x':
                    sk.geometricConstraints.addCoincident(pt, sk.originPoint)
                return
            if abs(val) < 1e-6:
                gc = sk.geometricConstraints
                gc.addVerticalPoints(sk.originPoint, pt) if d == 'x' else gc.addHorizontalPoints(sk.originPoint, pt)
                return
            ori = self.fu.DimensionOrientations
            tp = self.core.Point3D.create(g.x / 2, g.y + 0.4, 0) if d == 'x' else self.core.Point3D.create(g.x + 0.4, g.y / 2, 0)
            dim = sk.sketchDimensions.addDistanceDimension(sk.originPoint, pt, ori.HorizontalDimensionOrientation if d == 'x' else ori.VerticalDimensionOrientation, tp)
            txt = value.txt if value.val > 0 else (-value).txt
            dim.parameter.expression = txt
            if abs(get() - val) > 1e-4:                        # Fusion took the other direction
                dim.parameter.expression = '-(%s)' % txt
                if abs(get() - val) > 1e-4:
                    dim.deleteMe()
                    self.notes.append('%s: a dimension was left out' % sk.name)
        except Exception as ex:
            self.notes.append('%s: %s' % (sk.name, str(ex).split('\n')[0][:80]))

    def draw(self, sk, axis, shapes):
        (du, dv), face = self.axes(sk, axis)
        m = lambda u, v: sk.modelToSketchSpace(self.p3(axis, u.val, v.val))
        sg = lambda val, s: val if s > 0 else -val
        curves = sk.sketchCurves
        for sh in shapes:
            if sh[0] == 'circ':
                (u, v), d = sh[1], sh[2]
                c = curves.sketchCircles.addByCenterRadius(m(u, v), d.val / 20.0)
                self.lock(sk, c.centerSketchPoint, du[0], sg(u, du[1]))
                self.lock(sk, c.centerSketchPoint, dv[0], sg(v, dv[1]))
                try:
                    g = c.centerSketchPoint.geometry
                    dim = sk.sketchDimensions.addDiameterDimension(c, self.core.Point3D.create(g.x + d.val / 15.0, g.y + d.val / 15.0, 0))
                    dim.parameter.expression = d.txt
                except Exception as ex:
                    self.notes.append('%s: %s' % (sk.name, str(ex).split('\n')[0][:80]))
                continue
            pts = sh[1]
            n = len(pts)
            lines = curves.sketchLines
            first = lines.addByTwoPoints(m(*pts[0]), m(*pts[1]))
            sp, ln = [first.startSketchPoint, first.endSketchPoint], [first]
            for i in range(2, n):
                l = lines.addByTwoPoints(sp[-1], m(*pts[i]))
                ln.append(l)
                sp.append(l.endSketchPoint)
            ln.append(lines.addByTwoPoints(sp[-1], sp[0]))
            # horizontal / vertical constraints, then one dimension per free coordinate
            tie = {'x': list(range(n)), 'y': list(range(n))}
            def find(t, i):
                while t[i] != i:
                    i = t[i]
                return i
            for i in range(n):
                j = (i + 1) % n
                a, b = sp[i].geometry, sp[j].geometry
                try:
                    if abs(a.y - b.y) < 1e-6:
                        sk.geometricConstraints.addHorizontal(ln[i])
                        tie['y'][find(tie['y'], j)] = find(tie['y'], i)
                    elif abs(a.x - b.x) < 1e-6:
                        sk.geometricConstraints.addVertical(ln[i])
                        tie['x'][find(tie['x'], j)] = find(tie['x'], i)
                except Exception:
                    pass
            for (d, s), pick in ((du, 0), (dv, 1)):
                done = set()
                for i in range(n):
                    r = find(tie[d], i)
                    if r not in done:
                        done.add(r)
                        self.lock(sk, sp[i], d, sg(pts[i][pick], s))
        return face

    def feature_name(self, f, name):
        try:
            f.name = name
        except Exception:
            pass
        if self.first:                                         # name the body like the part (useful when exporting)
            self.first = False
            try:
                self.comp.bRepBodies.item(0).name = self.part_name
            except Exception:
                pass
        self.count += 1
        if self.progress:
            self.progress(self.part_name, name, self.count)

    def op(self, op):
        o = self.fu.FeatureOperations
        return {'new': o.NewBodyFeatureOperation, 'join': o.JoinFeatureOperation, 'cut': o.CutFeatureOperation}[op]

    # -- features
    def ext(self, name, axis, a, b, shapes, op='join'):
        f = self.make_ext(name, axis, e(a), e(b), shapes, op)
        self.feature_name(f, name)

    def make_ext(self, name, axis, a, b, shapes, op):
        sk = self.comp.sketches.add(self.plane(axis))
        sk.name = name
        face = self.draw(sk, axis, shapes)
        prof = self.core.ObjectCollection.create()
        for i in range(sk.profiles.count):
            prof.add(sk.profiles.item(i))
        fs = self.comp.features.extrudeFeatures
        inp = fs.createInput(prof, self.op(op))
        start, face = face * self.flip[axis][0], face * self.flip[axis][1]
        inp.startExtent = self.fu.OffsetStartDefinition.create(self.vi(a, start))
        side = self.fu.ExtentDirections
        inp.setOneSideExtent(self.fu.DistanceExtentDefinition.create(self.vi(b - a)),
                             side.PositiveExtentDirection if face > 0 else side.NegativeExtentDirection)
        if op == 'cut':
            inp.participantBodies = [self.comp.bRepBodies.item(i) for i in range(self.comp.bRepBodies.count)]
        f = fs.add(inp)
        sk.isVisible = False
        return f


# volume of each printed part in the tested model (mm3), used for the check at the end
VOLUMES = {'cam_frame': 26558, 'cam_tray': 33760, 'hinge_sleeve': 272}

TITLE = 'HTFMORT camera support v15'
TOTAL = 71                                                      # number of features, for the progress bar


def run(context):
    import adsk.core
    import adsk.fusion
    core, fusion = adsk.core, adsk.fusion
    app = core.Application.get()
    ui = app.userInterface
    bar = None
    try:
        design = fusion.Design.cast(app.activeProduct)
        why = ''
        if not design:
            why = 'No design is open.'
        elif design.designType != fusion.DesignTypes.ParametricDesignType:
            why = 'This design does not capture its history.'
        else:
            try:                                               # "Part" documents (the new default) can't hold several parts
                design.rootComponent.occurrences.addNewComponent(core.Matrix3D.create()).deleteMe()
            except Exception:
                why = 'This is a "Part" document, which can hold only one part.'
        if why:
            if ui.messageBox(why + '\n\nBuild the camera support in a new design instead?', TITLE,
                             core.MessageBoxButtonTypes.YesNoButtonType) != core.DialogResults.DialogYes:
                return
            app.documents.add(core.DocumentTypes.FusionDesignDocumentType)
            design = fusion.Design.cast(app.activeProduct)
            design.designType = fusion.DesignTypes.ParametricDesignType
        # hide the rest of the design while building, so no new feature can touch it
        root = design.rootComponent
        hidden = []
        for group in (root.occurrences, root.bRepBodies):
            for i in range(group.count):
                it = group.item(i)
                if it.isLightBulbOn:
                    hidden.append(it)
                    it.isLightBulbOn = False
        top = root.occurrences.addNewComponent(core.Matrix3D.create())
        top.component.name = 'HTFMORT_camera_v15'

        bar = ui.createProgressDialog()
        bar.isCancelButtonShown = False
        bar.show(TITLE, 'starting...', 0, TOTAL, 0)

        def progress(part, name, n):
            bar.message = '%s: %s' % (part, name)
            bar.progressValue = min(n, TOTAL)
            adsk.doEvents()

        k = FusionKernel(app, design, top.component, core, fusion, progress)
        build_all(k)
        k.finish()
        bad = k.check()
        for it in hidden:
            it.isLightBulbOn = True
        bar.hide()
        bar = None
        app.activeViewport.fit()
        msg = 'Done: frame, tray and hinge sleeve to print + the bought parts for reference (REF_...).\n\nChange sizes in Modify > Change Parameters.'
        if bad:
            msg += '\n\nCHECK THESE, they differ from the tested model (send me a photo of this window):\n' + '\n'.join(bad)
        elif bad is not None:
            msg += '\n\nAll printed parts match the tested model.'
        if k.notes:
            msg += '\n\n%d sketch dimensions could not be added (the shape is still right):\n%s' % (len(k.notes), '\n'.join(k.notes[:8]))
        ui.messageBox(msg, TITLE)
    except Exception:
        if bar:
            bar.hide()
        ui.messageBox('The script stopped:\n%s' % traceback.format_exc())
