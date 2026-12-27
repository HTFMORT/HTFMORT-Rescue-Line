# HTFMORT robot arm v15 - native Fusion 360 model (sketches, extrudes, user parameters).
#
# HOW TO USE
#   Utilities > Scripts and Add-Ins > green "+" > Script from my computer > pick this folder > Run.
#   Run it in a new design, or inside your robot design: there it asks if it should put the arm at its place on the robot.
#   (A "Part" document can hold only one part, so there the script offers to open a new design.)
#   Afterwards everything is a normal Fusion design: change sizes in Modify > Change Parameters,
#   or edit any sketch / extrude in the timeline (every feature has a name).
#
# AXES (millimetres):  0,0,0 = shoulder servo shaft.  X = along the arm, towards the claw.  Y = across.  Z = up.
#   Seen from above with the arm pointing forward, +Y is the piston side and -Y is the 40 kg servo side.

import math
import traceback

# ----------------------------------------------------------------------------------------------------------------
# 1. PARAMETERS  (name, value or expression, what it is).  They become User Parameters in Fusion.
#    If a parameter already exists in the design, its value there is used.
# ----------------------------------------------------------------------------------------------------------------
PARAMETERS = [
    # --- screw holes
    ('m2_hole',        2.5,   'M2 clearance hole'),
    ('m3_hole',        3.4,   'M3 clearance hole'),
    ('m4_hole',        4.4,   'M4 clearance hole'),
    ('m2_head',        5.2,   'recess for an M2 screw head'),
    ('m3_head',        6.4,   'recess for an M3 screw head'),
    ('insert_top_d',   4.85,  'M3 heat-set insert: first diameter'),
    ('insert_top_h',   3.2,   'M3 heat-set insert: depth of the first diameter'),
    ('insert_low_d',   4.2,   'M3 heat-set insert: second diameter'),
    ('insert_depth',   7.0,   'M3 heat-set insert: total depth'),
    ('nut_m2',         4.4,   'M2 nut pocket, across flats'),
    ('nut_m2_h',       1.8,   'M2 nut pocket depth'),
    ('nut_m4',         7.2,   'M4 nut pocket, across flats'),
    ('nut_m4_h',       3.4,   'M4 nut pocket depth'),
    # --- clearances (per side)
    ('slide_gap',      0.35,  'slide rail in its guide'),
    ('servo_gap',      0.35,  'claw servo in its window'),
    ('horn_gap',       0.3,   'servo horns in their pockets'),
    # --- piston IP60WR and its U brackets
    ('piston_y',       15.8,  'piston axis, sideways from the shoulder origin (= centre of the claw)'),
    ('eye_rear_x',     7.9,   'rear piston hole, from the shoulder shaft'),
    ('piston_len',     107.5, 'piston hole to hole, retracted'),
    ('bracket_h',      9.0,   'U bracket: side hole to the base'),
    ('bracket_w',      11.4,  'U bracket: outside width'),
    ('eye_front_x',    'eye_rear_x + piston_len', 'front piston hole, retracted'),
    ('yoke_x',         'eye_front_x + bracket_h', 'face the front bracket sits on'),
    # --- 40 kg servo and its metal arm (horn)
    ('horn_top',       6.0,   '40 kg horn: height of its top face'),
    ('horn_hub',       15.0,  '40 kg horn: hub diameter'),
    ('horn_arm',       8.1,   '40 kg horn: arm width'),
    ('horn_tip',       24.0,  '40 kg horn: centre of the round tip'),
    ('ear_dx',         49.5,  '40 kg servo: hole spacing, long way'),
    ('ear_dz',         10.0,  '40 kg servo: hole spacing, short way'),
    # --- claw servos ES08MA II
    ('claw_x',         152.0, 'claw servo shafts, from the shoulder shaft'),
    ('claw_dy',        10.0,  'claw servo shafts, sideways from the centre'),
    ('es_len',         23.0,  'ES08MA body length'),
    ('es_wid',         11.5,  'ES08MA body width'),
    ('es_shaft',       5.75,  'ES08MA shaft to the front end of the body'),
    ('es_ears',        27.6,  'ES08MA ear hole spacing'),
    ('es_drop',        5.2,   'ES08MA: top of the ears, below the arm centre line'),
    ('claw_horn_top',  8.0,   'ES08MA horn: top of the hub, above the arm centre line'),
    ('claw_roof',      1.4,   'plastic between the claw centre screw and the horn'),
    # --- printed parts
    ('spine_in',       3.0,   'spine: inner face (prints flat on the bed)'),
    ('spine_out',      8.0,   'spine: outer face, rear half'),
    ('spine_front',    104.0, 'spine: front end'),
    ('half_h',         18.5,  'spine and cover: half height'),
    ('pad_out',        10.0,  'spine: outer face of the shoulder pad'),
    ('cover_in',       'piston_y + 7.8 mm', 'cover: inner face'),
    ('cover_t',        3.8,   'cover thickness'),
    ('rail_w',         5.0,   'slide rail: width'),
    ('rail_h',         7.0,   'slide rail: height'),
    ('rail_z',         21.0,  'slide rail: bottom'),
    ('rail_y',         5.0,   'slide rail: inner side'),
    ('plate_t',        3.5,   'claw servo plate thickness'),
    ('claw_r',         28.0,  'claw: inner radius'),
    ('claw_wall',      3.0,   'claw: wall'),
    ('claw_split',     0.3,   'claw: half of the gap between the two shells'),
    ('claw_cut',       21.5,  'claw: centre to the open front'),
    ('claw_ball_x',    197.0, 'claw: centre, from the shoulder shaft'),
    ('claw_ball_z',    6.5,   'claw: centre, above the arm centre line'),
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


def Hex(af, u, v):
    """nut pocket: two flats vertical, a corner on top (prints without support)"""
    af, u, v = e(af), e(u), e(v)
    r, q, h = af * 0.57735, af * 0.288675, af * 0.5
    return Poly([(u, v + r), (u - h, v + q), (u - h, v - q), (u, v - r), (u + h, v - q), (u + h, v + q)])


def ArmPocket(u0, w0, u1, w1, tip, upright):
    """outline of a servo horn arm: from u0 (half width w0) to u1 (half width w1), then a round-ish end around tip"""
    u0, w0, u1, w1, tip = e(u0), e(w0), e(u1), e(w1), e(tip)
    a = [(u0, w0), (u1, w1), (tip + w1 * 0.4142, w1), (tip + w1, w1 * 0.4142)]
    out = [(u, -w) for u, w in a] + [(u, w) for u, w in reversed(a)]
    return [(w, u) for u, w in out] if upright else out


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
POSTS = [('front low', 47, -13.9), ('rear low', 18, -13.9), ('front top', 47, 13.9), ('rear top', 18, 13.9)]
REAR_POST = ('shoulder', -11, -12)


def arm_base(k):
    """fixed base: the 40 kg servo goes in from the BACK, so its cable never passes through the plate"""
    p = k.p
    k.part('arm_base')
    zb, zf, yb, yf = -23.97, -19.97, -11.3, -5.8
    k.ext('foot', 'Z', zb, zf, [Poly([(-61, -38.2), (-61, -5.15), (-55, 0.85), (-46, 0.85), (-45.15, 1.7), (21.15, 1.7),
                                      (28, -5.15), (28, -38.2), (22, -44.2), (-55, -44.2)])], 'new')
    k.ext('servo plate', 'Y', yb, yf, [Poly([(-46, zf - 0.5), (28, zf - 0.5), (28, 22.03), (16, 34.03), (-34, 34.03), (-46, 22.03)])])
    for n, x in (('rear', -46), ('front', 24)):
        k.ext('gusset ' + n, 'X', x, x + 4, [Poly([(yb + 0.5, zf - 0.5), (yb - 20.9, zf - 0.5), (yb - 20.9, zf), (yb, 22.03), (yb + 0.5, 22.03)])])
        k.ext('gusset window ' + n, 'X', x - 0.5, x + 4.5, [Poly([(yb - 15.73, -16.77), (yb - 3.2, 8.42), (yb - 3.2, -16.77)])], 'cut')
    k.ext('servo window', 'Y', yb - 1, yf + 1, [Rect(-30.1, 10.5, -10.2, 10.2)], 'cut')
    k.ext('slots for the servo ear ribs', 'Y', yb - 1, yb + 2.6, [Rect(-37.2, 17.6, -1.1, 1.1)], 'cut')
    xm = -9.85
    for n, sx, sz in (('rear low', -1, -1), ('rear top', -1, 1), ('front low', 1, -1), ('front top', 1, 1)):
        x, z = xm + p.ear_dx * 0.5 * sx, p.ear_dz * 0.5 * sz
        k.ext('servo screw M4 ' + n, 'Y', yb - 1, yf + 1, [Circ(x, z, p.m4_hole)], 'cut')
        k.ext('servo nut M4 ' + n, 'Y', yf - p.nut_m4_h, yf + 1, [Hex(p.nut_m4, x, z)], 'cut')
    for i, (x, y) in enumerate([(-58.0, -18.05), (-55.0, -31.65), (-32.7, -1.15), (-22.7, -1.15), (-7.0, -5.15)], 1):
        k.ext('deck screw M3 %d' % i, 'Z', zb - 1, zf + 1, [Circ(x, y, p.m3_hole)], 'cut')
        top = zf + 1 if i < 5 else -9.5
        k.ext('deck screw head %d' % i, 'Z', zf - 1.5, top, [Circ(x, y, 6.2)], 'cut')
    k.ext('head recess open side 1', 'Z', zf - 1.5, zf + 1, [Rect(-63, -58, -21.15, -14.95)], 'cut')
    k.ext('head recess open side 3', 'Z', zf - 1.5, zf + 1, [Rect(-35.8, -29.6, -1.15, 3)], 'cut')
    k.ext('head recess open side 4', 'Z', zf - 1.5, zf + 1, [Rect(-25.8, -19.6, -1.15, 3)], 'cut')
    k.ext('hex key groove', 'Z', 0, 40, [Circ(-7.0, -5.15, 4)], 'cut')
    # zip ties hold the servo plugs flat on the back of the plate, above the servo
    for n, x in (('rear', -30.0), ('middle', -16.0), ('front', 10.0)):
        k.ext('zip tie slots ' + n, 'Y', yb - 1, yf + 1, [Rect(x - 1.6, x + 1.6, 14.6, 16.6), Rect(x - 1.6, x + 1.6, 26.6, 28.6)], 'cut')


def arm_spine(k):
    p = k.p
    F, YO, H = p.spine_in, p.spine_out, p.half_h
    k.part('arm_1_spine')
    k.ext('plate rear', 'Y', F, YO, [Octa(e(-16), e(56.5), -H, H, (6.5, 0, 0, 4))], 'new')
    k.ext('plate front', 'Y', F, YO - 1, [Octa(e(56), p.spine_front, -H, H, (0, 6.5, 6.5, 0))])
    k.ext('shoulder pad', 'Y', F, p.pad_out, [Octa(e(-12.5), e(12.4), e(-12.5), H, 5)])
    k.ext('horn tab', 'Y', F, p.pad_out - 1, [Octa(e(-9.5), e(9.5), e(10), p.horn_tip + 9.5, (0, 0, 4.5, 4.5))])
    # rear bracket: its base sits on this shelf, legs up
    xr, yp, zs = p.eye_rear_x, p.piston_y, -p.bracket_h
    k.ext('rear bracket shelf', 'Y', YO - 0.5, yp + 6.2, [Rect(xr - 5.4, xr + 4.5, zs - 7.9, zs)])
    k.ext('rear bracket shelf web', 'Y', YO - 0.5, yp + 6.2, [Rect(xr + 4.1, 17, zs - 7.9, zs - 1.9)])
    # posts that carry the cover
    for n, x, z in POSTS + [REAR_POST]:
        k.ext('post ' + n, 'Y', YO - 0.5, p.cover_in, [Circ(x, z, 7)])
    # more plastic around the heat-set inserts, on the sides where the piston leaves room
    for n, x0, x1, z0, z1 in (('front low', 42.4, 51.6, -18.5, -10.8), ('rear low', 14.5, 22.6, -18.5, -10.8),
                              ('front top', 42.4, 51.6, 10.8, 18.5), ('rear top', 14.5, 22.6, 10.8, 18.5), ('shoulder', -15.6, -6.4, -17, -7.4)):
        k.ext('post block ' + n, 'Y', YO - 0.5, p.cover_in, [Octa(e(x0), e(x1), e(z0), e(z1), (4.3, 1.6, 1.6, 1.6) if n == 'shoulder' else 1.6)])
    # guide for the slide rail
    g, ry, rz = p.slide_gap, p.rail_y, p.rail_z
    k.ext('rail guide', 'Y', F, ry + p.rail_w + g + 1.8, [Octa(e(62), e(102), e(17), rz + p.rail_h + g + 2.1, (0, 0, 3, 3))])
    k.ext('rail guide tunnel', 'X', 61, 103, [Rect(ry - g, ry + p.rail_w + g, rz - g, rz + p.rail_h + g)], 'cut')
    k.ext('window', 'Y', F - 1, YO + 1, [Octa(e(62), e(98), e(-11.5), e(11.5), 2.5)], 'cut')
    # --- shoulder: the 40 kg servo's metal horn drops into this pocket
    c, hr, aw = p.horn_gap, p.horn_hub * 0.5, p.horn_arm * 0.5
    k.ext('horn pocket hub', 'Y', F - 1, p.horn_top, [Circ(0, 0, p.horn_hub + c * 2)], 'cut')
    k.ext('horn pocket arm', 'Y', F - 1, p.horn_top, [Poly(ArmPocket(0, hr + c, 14.5, aw + c, p.horn_tip, True))], 'cut')
    k.ext('channel for the horn clamp screw key', 'Y', F - 1, F + 1.6, [Rect(-17, 34, 2.4, 7.4)], 'cut')
    k.ext('CENTRE SCREW M3 (spine + horn + servo)', 'Y', F, 12, [Circ(0, 0, p.m3_hole)], 'cut')
    k.ext('centre screw head', 'Y', p.pad_out - 1.4, 12, [Circ(0, 0, p.m3_head)], 'cut')
    m = p.m3_hole * 0.5
    k.ext('slot for the horn arm screw M3', 'Y', F, 12, [Octa(-m, m, 11.5 - m, p.horn_tip + 0.4 + m, 1)], 'cut')
    k.ext('flat seat for the horn arm screw', 'Y', p.horn_top + 2, 12, [Octa(e(-3.3), e(3.3), e(16.3), p.horn_tip + 3.4, 1.4)], 'cut')
    k.ext('space for the piston cable gland', 'Z', 4.5, 13.5, [Rect(10.6, 13, 8.4, 12)], 'cut')
    # --- rear bracket holes
    k.ext('REAR BRACKET side nut M4', 'Y', p.pad_out - 3.1, 12, [Hex(p.nut_m4, xr, 0)], 'cut')
    insert(k, 'rear bracket base insert', 'Z', xr, yp, zs, -1)
    for n, x, z in POSTS + [REAR_POST]:
        insert(k, 'cover insert ' + n, 'Y', x, z, p.cover_in, -1)
    # --- zip-tie slots for the cables
    for n, z in (('top', 14.6), ('bottom', -14.6)):
        k.ext('zip tie slots ' + n, 'Y', F - 1, 12, [Rect(28.6, 30.6, z - 2.25, z + 2.25), Rect(34.4, 36.4, z - 2.25, z + 2.25)], 'cut')
    k.ext('zip tie slots shoulder', 'Y', F - 1, 12, [Rect(-14, -9.6, 8.3, 10.3), Rect(-14, -9.6, 13.3, 15.3)], 'cut')


def arm_cover(k):
    p = k.p
    H, a, b = p.half_h, p.cover_in, p.cover_in + p.cover_t
    k.part('arm_2_cover')
    k.ext('plate', 'Y', a, b, [Poly([(-16, -13), (-10.5, -H), (56, -H), (60, -H + 4), (60, H - 4), (56, H), (17, H), (17 - 10.5, H - 10.5), (-12, H - 10.5), (-16, H - 14.5)])], 'new')
    k.ext('boss on the rear bracket', 'Y', p.piston_y + p.bracket_w * 0.5 + 0.2, a + 0.5, [Circ(p.eye_rear_x, 0, 9.6)])
    for n, x, z in POSTS + [REAR_POST]:
        k.ext('screw M3 ' + n, 'Y', a - 1, b + 1, [Circ(x, z, p.m3_hole)], 'cut')
    k.ext('REAR BRACKET side bolt M4', 'Y', a - 4, b + 1, [Circ(p.eye_rear_x, 0, p.m4_hole)], 'cut')
    k.ext('driver hole for the shoulder centre screw', 'Y', a - 4, b + 1, [Circ(0, 0, 7.2)], 'cut')


def arm_carriage(k):
    """moves with the piston; claw servos go in from BELOW (ears under the plate), so their cables never pass through a hole"""
    p = k.p
    y, xb, zb = p.piston_y, p.yoke_x, -p.es_drop
    zt = zb + p.plate_t
    y0, y1 = y - 11.2, y + 9                       # outside faces of the yoke
    w = p.bracket_w * 0.5 + 0.3                    # half of the inside width
    x0, x1 = p.claw_x + p.es_shaft - p.es_len, p.claw_x + p.es_shaft
    xf = x1 + 6.75
    k.part('arm_3_carriage')
    k.ext('claw servo plate', 'Z', zb, zt, [Poly([(xb, y - 14), (xb + 4.5, y - 19.1), (xf - 3.5, y - 19.1), (xf, y - 15.6), (xf, y + 15.6),
                                                 (xf - 3.5, y + 19.1), (xb + 4.5, y + 19.1), (xb, y + 14)])], 'new')
    for n, a, b in (('left', y - 19.1, y - 16.6), ('right', y + 16.6, y + 19.1)):
        k.ext('stiffening rail ' + n, 'Y', a, b, [Poly([(xb + 4.5, zt - 1), (xf - 3.5, zt - 1), (xf - 3.5, zt), (xf - 7.7, zt + 4.2), (xb + 8.7, zt + 4.2), (xb + 4.5, zt)])])
    k.ext('yoke web', 'X', xb, xb + 5.2, [Rect(y0, y1, zb, 6.5)])
    k.ext('yoke boss', 'X', xb + 5, xb + 9.6, [Rect(y - 4, y + 4, zb, 6.5)])
    xc = p.eye_front_x - 6
    for n, a, b in (('inner', y0, y - w), ('outer', y + w, y1)):
        k.ext('yoke cheek ' + n, 'Y', a, b, [Poly([(xc, zb), (xb + 1, zb), (xb + 1, 6.5), (xc + 3.6, 6.5), (xc, 2.9)])])
    ry = p.rail_y + p.rail_w
    zt2 = p.rail_z + p.rail_h
    k.ext('post for the slide rail', 'X', xb, xb + 8.4, [Poly([(ry, 6), (ry + 8.6, 6), (ry + 8.6, zt2 - 1), (ry + 7.6, zt2), (ry, zt2)])])
    # --- front bracket holes
    insert(k, 'front bracket base insert', 'X', y, 0, xb, 1)
    xe = p.eye_front_x
    k.ext('FRONT BRACKET side bolt M4', 'Y', y0 - 1, y1 + 1, [Circ(xe, 0, p.m4_hole + 0.4)], 'cut')
    k.ext('FRONT BRACKET side nut M4', 'Y', y0 - 1, y0 + p.nut_m4_h, [Hex(p.nut_m4 + 0.4, xe, 0)], 'cut')
    for n, z in (('low', zt2 - 13.2), ('top', zt2 - 4.2)):
        insert(k, 'slide rail insert ' + n, 'Y', xb + 4.2, z, ry, 1)
    # --- claw servos
    g, d = p.servo_gap, (p.es_ears - p.es_len) * 0.5
    for n, s in (('left', -1), ('right', 1)):
        yc = y + p.claw_dy * s
        hw = p.es_wid * 0.5 + g
        k.ext('claw servo window ' + n, 'Z', zb - 1, zt + 5, [Rect(x0 - g, x1 + g, yc - hw, yc + hw)], 'cut')
        for q, x in (('rear', x0 - d), ('front', x1 + d)):
            k.ext('claw servo screw M2 %s %s' % (n, q), 'Z', zb - 1, zt + 1, [Circ(x, yc, p.m2_hole)], 'cut')
            k.ext('claw servo nut M2 %s %s' % (n, q), 'Z', zt - p.nut_m2_h, zt + 1, [Hex(p.nut_m2, x, yc)], 'cut')
    for n, a, b in (('left', y - 16.6, y - 13.2), ('right', y + 13.2, y + 16.6)):
        k.ext('zip tie slot ' + n, 'Z', zb - 1, zt + 1, [Rect(xb + 6, xb + 9.2, a, a + 1.8) if n == 'left' else Rect(xb + 6, xb + 9.2, b - 1.8, b)], 'cut')
    k.ext('cable hole (3-pin plug fits)', 'Z', zb - 1, zt + 1, [Rect(x0 + 1.25, x0 + 10.75, y - 1.95, y + 1.95)], 'cut')


def arm_rail(k):
    p = k.p
    xb, a, b = p.yoke_x, p.rail_y, p.rail_y + p.rail_w
    z0, z1 = p.rail_z, p.rail_z + p.rail_h
    k.part('arm_3b_slide_rail')
    k.ext('rail', 'Y', a, b, [Poly([(14, z0 + 1), (15, z0), (xb - 11, z0), (xb, z0 - 11), (xb + 8.4, z0 - 11), (xb + 8.4, z1), (15, z1), (14, z1 - 1)])], 'new')
    for n, z in (('low', z1 - 13.2), ('top', z1 - 4.2)):
        k.ext('screw M3 ' + n, 'Y', a - 1, b + 1, [Circ(xb + 4.2, z, p.m3_hole)], 'cut')
        k.ext('screw head ' + n, 'Y', a - 1, a + 2, [Circ(xb + 4.2, z, p.m3_head)], 'cut')


def arm_shell(k, s):
    """claw half. s = -1 left, +1 right"""
    p = k.p
    y, x = p.piston_y, p.claw_x
    yc = y + p.claw_dy * s
    cx, cz, R = p.claw_ball_x, p.claw_ball_z, p.claw_r + p.claw_wall
    z0, z1 = 4.5, 13.0
    zr = p.claw_horn_top + 0.1
    k.part('arm_4_shell_left' if s < 0 else 'arm_5_shell_right')
    k.ball('outer ball', (cx, y, cz), R, 'new')
    k.ext('neck', 'Z', z0, z1, [Poly([(x, yc - 6.5 * s), (cx - R + 8, yc - 6.5 * s), (cx - R + 8, yc + 9.5 * s), (cx - R + 4, yc + 9.5 * s), (x + 11.5, yc + 6.5 * s), (x, yc + 6.5 * s)])])
    k.ext('hub', 'Z', z0, z1, [Circ(x, yc, 18)])
    k.ball('inner ball', (cx, y, cz), p.claw_r, 'cut')
    if s < 0:
        k.ext('split', 'Y', y - p.claw_split, y + 60, [Rect(cx - 60, cx + 60, -60, 70)], 'cut')
    else:
        k.ext('split', 'Y', y - 60, y + p.claw_split, [Rect(cx - 60, cx + 60, -60, 70)], 'cut')
    q = 0.707107
    px, pz = cx + p.claw_cut * q, cz - p.claw_cut * q
    k.ext('open front', 'Y', y - 60, y + 60, [Poly([(px - 50, pz - 50), (px + 50, pz + 50), (px + 90, pz + 10), (px - 10, pz - 90)])], 'cut')
    # --- horn pocket (single-arm ES08MA horn) and the screws
    c = p.horn_gap
    k.ext('horn pocket hub', 'Z', z0 - 1, zr, [Circ(x, yc, c * 2 + 5.9)], 'cut')
    k.ext('horn pocket arm', 'Z', z0 - 1, zr, [Poly([(x + u, yc + v) for u, v in ArmPocket(0, c + 2.9, 13.6, c + 2, 13.6, False)])], 'cut')
    k.ext('CENTRE SCREW M2 (claw + horn + servo)', 'Z', z0 - 1, z1 + 1, [Circ(x, yc, 2.4)], 'cut')
    k.ext('centre screw head', 'Z', zr + p.claw_roof, z1 + 1, [Circ(x, yc, p.m2_head)], 'cut')
    for n, d in (('near', 7.5), ('far', 13.5)):
        k.ext('horn arm screw M2 ' + n, 'Z', z0 - 1, z1 + 1, [Circ(x + d, yc, p.m2_hole)], 'cut')
        k.ext('horn arm nut M2 ' + n, 'Z', z1 - 2.4, z1 + 1, [Hex(p.nut_m2, x + d, yc)], 'cut')


def hardware(k):
    """simple copies of the bought parts, only to check the fit (don't print)"""
    p = k.p
    xr, xe, y = p.eye_rear_x, p.eye_front_x, p.piston_y
    k.part('REF_shoulder_servo_40kg')
    k.ext('case', 'Y', -41.9, -1.7, [Rect(-29.8, 10.2, -10, 10)], 'new')
    k.ext('ears', 'Y', -14.2, -11.4, [Rect(-37.05, 17.45, -10, 10)])
    k.ext('shaft boss', 'Y', -2, 0.1, [Circ(0, 0, 10)])
    k.ext('shaft', 'Y', 0, 5.2, [Circ(0, 0, 5.8)])
    k.ext('cable', 'Y', -35.5, -31, [Rect(10, 24, -3.8, 3.8)])
    k.part('REF_shoulder_horn')
    k.ext('hub', 'Y', 0.2, p.horn_top, [Circ(0, 0, p.horn_hub)], 'new')
    k.ext('arm', 'Y', 2.1, p.horn_top, [Poly(ArmPocket(1.7, 7.3, 12.4, p.horn_arm * 0.5, p.horn_tip, True))])
    k.ext('spline hole', 'Y', 0, 5.2, [Circ(0, 0, 5.9)], 'cut')
    k.ext('screw holes', 'Y', 0, 8, [Circ(0, 0, 3.2), Circ(0, 20, 3), Circ(0, 24, 3)], 'cut')
    k.part('REF_piston_IP60WR')
    k.ext('housing', 'X', xr + 5, xr + 46.7, [Rect(y - 7.5, y + 7.5, -9.95, 9.95)], 'new')
    k.ext('rear eye', 'X', xr - 4.9, xr + 5.2, [Rect(y - 3.95, y + 3.95, -4.95, 4.95)])
    k.ext('tube', 'X', xr + 46.5, xe - 6, [Rect(y - 6.75, y + 6.75, -9, 9)])
    k.ext('front eye', 'X', xe - 6.1, xe + 5.1, [Rect(y - 3.05, y + 3.05, -4.5, 4.5)])
    k.ext('cable gland', 'X', xr + 3.8, xr + 5.2, [Rect(y - 6, y - 2, 4.9, 9)])
    k.ext('eye holes', 'Y', y - 6, y + 6, [Circ(xr, 0, 4.2), Circ(xe, 0, 4.2)], 'cut')
    bw = p.bracket_w * 0.5
    k.part('REF_bracket_rear')
    k.ext('base', 'Z', -p.bracket_h, -p.bracket_h + 1.2, [Rect(xr - 4, xr + 4, y - bw, y + bw)], 'new')
    for n, a, b in (('inner', y - bw, y - bw + 1.2), ('outer', y + bw - 1.2, y + bw)):
        k.ext('leg ' + n, 'Y', a, b, [Rect(xr - 4, xr + 4, -p.bracket_h, 4)])
    k.ext('side holes', 'Y', y - 8, y + 8, [Circ(xr, 0, 4.2)], 'cut')
    k.ext('base hole', 'Z', -p.bracket_h - 1, -p.bracket_h + 2, [Circ(xr, y, 4.2)], 'cut')
    k.part('REF_bracket_front')
    xb = p.yoke_x
    k.ext('base', 'X', xb - 1.2, xb, [Rect(y - bw, y + bw, -4, 4)], 'new')
    for n, a, b in (('inner', y - bw, y - bw + 1.2), ('outer', y + bw - 1.2, y + bw)):
        k.ext('leg ' + n, 'Y', a, b, [Rect(xe - 4, xb, -4, 4)])
    k.ext('side holes', 'Y', y - 8, y + 8, [Circ(xe, 0, 4.2)], 'cut')
    k.ext('base hole', 'X', xb - 2, xb + 1, [Circ(y, 0, 4.2)], 'cut')
    x0, x1, zt = p.claw_x + p.es_shaft - p.es_len, p.claw_x + p.es_shaft, -p.es_drop
    for n, s in (('left', -1), ('right', 1)):
        yc, hw = y + p.claw_dy * s, p.es_wid * 0.5
        k.part('REF_claw_servo_' + n)
        k.ext('body', 'Z', -22, -2.35, [Rect(x0, x1, yc - hw, yc + hw)], 'new')
        k.ext('ears', 'Z', zt - 1.8, zt, [Rect(x0 - 4.6, x1 + 4.6, yc - hw, yc + hw)])
        k.ext('gear head', 'Z', -2.5, 2, [Circ(p.claw_x, yc, 11.2)])
        k.ext('shaft', 'Z', 1.9, 5.7, [Circ(p.claw_x, yc, 3.9)])
        k.ext('cable', 'Z', -19.6, -18.3, [Rect(x1 - 0.1, x1 + 6, yc - 1.9, yc + 1.9)])
        d = (p.es_ears - p.es_len) * 0.5
        k.ext('ear holes', 'Z', -9, -4, [Circ(x0 - d, yc, 2.1), Circ(x1 + d, yc, 2.1)], 'cut')
        k.part('REF_claw_horn_' + n)
        zt2 = p.claw_horn_top
        k.ext('hub', 'Z', zt2 - 4, zt2, [Circ(p.claw_x, yc, 5.9)], 'new')
        k.ext('arm', 'Z', zt2 - 2.6, zt2 - 0.65, [Poly([(p.claw_x + u, yc + v) for u, v in ArmPocket(0, 2.9, 13.5, 2, 13.5, False)])])
        k.ext('spline hole', 'Z', zt2 - 5, zt2 - 2.25, [Circ(p.claw_x, yc, 3.95)], 'cut')
        k.ext('screw holes', 'Z', zt2 - 5, zt2 + 1, [Circ(p.claw_x, yc, 2)], 'cut')


def build_all(k):
    arm_base(k)
    arm_spine(k)
    arm_cover(k)
    arm_carriage(k)
    arm_rail(k)
    arm_shell(k, -1)
    arm_shell(k, 1)
    hardware(k)


# ----------------------------------------------------------------------------------------------------------------
# 4. FUSION: turns every ext() / ball() above into a named sketch + feature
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
    def part(self, name):
        self.close_group()
        if self.occ:
            self.occ.isLightBulbOn = False                    # hide finished parts, so new features can't touch them
        self.occ = self.parent.occurrences.addNewComponent(self.core.Matrix3D.create())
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

    def ball(self, name, centre, r, op='join'):
        cx, cy, cz = [e(c) for c in centre]
        r = e(r)
        planes = self.comp.constructionPlanes
        pl = None
        for sign in (1, -1):                                   # plane y = cy, whichever way Fusion counts it
            pi = planes.createInput()
            pi.setByOffset(self.comp.xZConstructionPlane, self.vi(cy, sign))
            pl = planes.add(pi)
            if abs(pl.geometry.origin.y - cy.val / 10.0) < 1e-5:
                break
            pl.deleteMe()
        pl.name = name + ' plane'
        pl.isLightBulbOn = False
        sk = self.comp.sketches.add(pl)
        sk.name = name
        m = lambda u, v: sk.modelToSketchSpace(self.p3('Y', u, v, cy.val))
        (du, dv), face = self.axes(sk, 'Y', cy.val)
        c = sk.sketchCurves.sketchCircles.addByCenterRadius(m(cx.val, cz.val), r.val / 10.0)
        l = sk.sketchCurves.sketchLines.addByTwoPoints(m(cx.val - r.val, cz.val), m(cx.val + r.val, cz.val))
        self.lock(sk, c.centerSketchPoint, du[0], cx if du[1] > 0 else -cx)
        self.lock(sk, c.centerSketchPoint, dv[0], cz if dv[1] > 0 else -cz)
        for fn in (lambda: sk.geometricConstraints.addCoincident(l.startSketchPoint, c),
                   lambda: sk.geometricConstraints.addCoincident(l.endSketchPoint, c),
                   lambda: sk.geometricConstraints.addCoincident(c.centerSketchPoint, l),
                   lambda: sk.geometricConstraints.addHorizontal(l) if du[0] == 'x' else sk.geometricConstraints.addVertical(l)):
            try:
                fn()
            except Exception:
                pass
        try:
            g = c.centerSketchPoint.geometry
            sk.sketchDimensions.addDiameterDimension(c, self.core.Point3D.create(g.x + r.val / 7.0, g.y + r.val / 7.0, 0)).parameter.expression = (r * 2.0).txt
        except Exception as ex:
            self.notes.append('%s: %s' % (sk.name, str(ex).split('\n')[0][:80]))
        fs = self.comp.features.revolveFeatures
        inp = fs.createInput(sk.profiles.item(0), l, self.op(op))
        inp.setAngleExtent(False, self.core.ValueInput.createByString('360 deg'))
        if op == 'cut':
            inp.participantBodies = [self.comp.bRepBodies.item(i) for i in range(self.comp.bRepBodies.count)]
        f = fs.add(inp)
        sk.isVisible = False
        self.feature_name(f, name)


# volume of each printed part in the tested model (mm3), used for the check at the end
VOLUMES = {'arm_base': 33277, 'arm_1_spine': 26169, 'arm_2_cover': 9152, 'arm_3_carriage': 6976,
           'arm_3b_slide_rail': 4734, 'arm_4_shell_left': 16688, 'arm_5_shell_right': 16688}

# where the arm sits on the robot (chassis file coordinates): shoulder shaft, arm pointing to the front (-Y of the chassis)
ROBOT_POS = (-16.85, -125.0, 176.2)


TITLE = 'HTFMORT arm v15'
TOTAL = 192                                                     # number of features, for the progress bar


def run(context):
    import adsk.core
    import adsk.fusion
    core, fusion = adsk.core, adsk.fusion
    app = core.Application.get()
    ui = app.userInterface
    bar = None
    try:
        design = fusion.Design.cast(app.activeProduct)
        ans = core.DialogResults.DialogNo
        why = place = ''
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
            if ui.messageBox(why + '\n\nBuild the arm in a new design instead?', TITLE,
                             core.MessageBoxButtonTypes.YesNoButtonType) != core.DialogResults.DialogYes:
                return
            app.documents.add(core.DocumentTypes.FusionDesignDocumentType)
            design = fusion.Design.cast(app.activeProduct)
            design.designType = fusion.DesignTypes.ParametricDesignType
        elif design.rootComponent.occurrences.count or design.rootComponent.bRepBodies.count:
            ans = ui.messageBox('Put the arm at its place on the robot (chassis coordinates)?\n\n'
                                'Yes = this is the robot design\nNo = shoulder shaft at the origin',
                                TITLE, core.MessageBoxButtonTypes.YesNoButtonType)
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
        top.component.name = 'HTFMORT_arm_v15'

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

        if ans == core.DialogResults.DialogYes:
            m = core.Matrix3D.create()
            m.setWithCoordinateSystem(core.Point3D.create(*[c / 10.0 for c in ROBOT_POS]),
                                      core.Vector3D.create(0, -1, 0), core.Vector3D.create(1, 0, 0), core.Vector3D.create(0, 0, 1))
            try:
                top.isGroundToParent = False                   # newer versions lock new components in place
            except Exception:
                pass
            moved = False
            for prop in ('transform2', 'transform'):
                try:
                    setattr(top, prop, m)
                    t = getattr(top, prop).translation
                    moved = abs(t.x * 10 - ROBOT_POS[0]) + abs(t.y * 10 - ROBOT_POS[1]) + abs(t.z * 10 - ROBOT_POS[2]) < 0.01
                    if moved:
                        break
                except Exception:
                    pass
            if not moved:
                place = '\n\nThe arm could not be moved to its place. Do it by hand: Move, turn it -90 deg around Z, then X %s, Y %s, Z %s mm.' % ROBOT_POS
            if design.snapshots.hasPendingSnapshot:
                design.snapshots.add()
        for it in hidden:
            it.isLightBulbOn = True
        bar.hide()
        bar = None
        app.activeViewport.fit()
        msg = 'Done: 7 parts to print + the bought parts for reference (REF_...).\n\nChange sizes in Modify > Change Parameters.'
        msg += place
        if bad:
            msg += '\n\nCHECK THESE, they differ from the tested model (send me a photo of this window):\n' + '\n'.join(bad)
        elif bad is not None:
            msg += '\n\nAll 7 parts match the tested model.'
        if k.notes:
            msg += '\n\n%d sketch dimensions could not be added (the shape is still right):\n%s' % (len(k.notes), '\n'.join(k.notes[:8]))
        ui.messageBox(msg, TITLE)
    except Exception:
        if bar:
            bar.hide()
        ui.messageBox('The script stopped:\n%s' % traceback.format_exc())
