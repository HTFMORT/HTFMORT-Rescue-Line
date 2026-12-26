# HTFMORT speaker box v1 - native Fusion 360 model (sketches, extrudes, user parameters).
#
# HOW TO USE
#   Utilities > Scripts and Add-Ins > green "+" > Script from my computer > pick this folder > Run.
#   Run it inside your robot design: the box appears at its place, under the screen.
#   (Or run it in a new design. A "Part" document can hold only one part, so there the script offers to open a new design.)
#   Afterwards everything is a normal Fusion design: change sizes in Modify > Change Parameters,
#   or edit any sketch / extrude in the timeline (every feature has a name).
#
# AXES (millimetres):  same as the chassis file.  X = across the robot (middle = 9).  Y = towards the BACK.  Z = up.

import math
import traceback

# ----------------------------------------------------------------------------------------------------------------
# 1. PARAMETERS  (name, value or expression, what it is).  They become User Parameters in Fusion.
#    If a parameter already exists in the design, its value there is used.
# ----------------------------------------------------------------------------------------------------------------
PARAMETERS = [
    # --- screw holes (same names and values as in the arm script)
    ('m2_hole',        2.5,   'M2 clearance hole'),
    ('m3_hole',        3.4,   'M3 clearance hole'),
    ('insert_top_d',   4.85,  'M3 heat-set insert: first diameter'),
    ('insert_top_h',   3.2,   'M3 heat-set insert: depth of the first diameter'),
    ('insert_low_d',   4.2,   'M3 heat-set insert: second diameter'),
    ('insert_depth',   7.0,   'M3 heat-set insert: total depth'),
    ('nut_m2',         4.4,   'M2 nut pocket, across flats'),
    # --- where it hangs: the long slot under the screen
    ('deck_z',         138.2,  'underside of the upper deck'),
    ('slot_y',         132.0, 'middle of the slot in the deck'),
    ('bolt_dx',        25.5,  'hanging screws: distance from the middle of the box'),
    ('bolt_seat',      5.0,   'hanging screws: plastic between the screw head and the deck'),
    ('bolt_lane',      7.4,   'hanging screws: width of the lane for the head and the hex key'),
    ('nutbar_z',       144.23, 'top of the panel base, where the nut bar lies'),
    ('nutbar_t',       4.8,   'nut bar thickness (must pass through the 5.4 mm slot on its edge)'),
    # --- box
    ('box_x',          9.0,   'middle of the box (= middle of the robot)'),
    ('box_half',       53.0,  'half width of the box'),
    ('box_bottom',     84.0,  'bottom of the box'),
    ('box_top',        130.0, 'top of the box (the gap up to the deck is for the screen cables)'),
    ('box_front',      122.0, 'side of the box that looks at the Raspberry Pi'),
    ('box_rim',        144.0, 'back edge of the box, where the cover starts'),
    ('box_wall',       2.0,   'wall thickness'),
    ('lid_t',          3.0,   'cover thickness'),
    ('corner_low',     10.0,  '45 degree corners at the bottom'),
    ('corner_top',     6.0,   '45 degree corners at the top'),
    # --- speaker Visaton BF 32
    ('spk_z',          107.0, 'middle of the speaker'),
    ('spk_size',       32.6,  'square flange + play'),
    ('spk_cone',       32.2,  'opening for the moving front'),
    ('spk_hole',       24.5,  'distance between the flange holes'),
    ('spk_room',       3.6,   'room in front of the flange for the moving front'),
    ('grille_t',       1.4,   'thickness of the grille'),
    # --- amplifier MAX98357A
    ('amp_z',          101.7, 'the two mounting holes of the board (screw terminal side, down)'),
    ('amp_hole',       13.0,  'distance between the two mounting holes (slots: 11 to 15 fits)'),
    ('amp_gap',        3.0,   'space behind the board for the solder joints'),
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
SIDES = (('left', -1), ('right', 1))                            # seen from the Raspberry Pi side: right = amplifier side (+X)


def cover_screws(p):
    """name, x, z of the six M3 cover screws"""
    xs = p.box_half - 6.0
    out = []
    for n, s in SIDES:
        out.append(('top ' + n, p.box_x + xs * s, p.box_top - 6.0))
        out.append(('bottom ' + n, p.box_x + (p.box_half - 8.0) * s, p.box_bottom + 8.0))
        out.append(('middle ' + n, p.box_x + p.bolt_dx * s, p.spk_z))
    return out


def outline(p):
    return Octa(p.box_x - p.box_half, p.box_x + p.box_half, p.box_bottom, p.box_top, (p.corner_low, p.corner_low, p.corner_top, p.corner_top))


def amp_x(p):
    """middle of the amplifier bay"""
    return p.box_x + (p.bolt_dx + p.bolt_lane * 0.5 + p.box_half) * 0.5


def speaker_box(k):
    """body: closed chamber behind the speaker + a separate bay for the amplifier.  Prints with the flat front wall on the bed"""
    p = k.p
    k.part('speaker_box')
    c, yf, yr, w = p.box_x, p.box_front, p.box_rim, p.box_wall
    zl, zh = p.box_bottom + w, p.box_top - w
    col = p.bolt_lane * 0.5 + w                                 # half width of the two columns that hide the hanging screws
    k.ext('outside', 'Y', yf, yr, [outline(p)], 'new')
    bays = [Rect(c - p.bolt_dx + col, c + p.bolt_dx - col, zl, zh)]
    for n, s in SIDES:                                          # side bays: the corners stay solid for the cover screws
        xi, xo = c + (p.bolt_dx + col) * s, c + (p.box_half - w) * s
        xt, xb = c + (p.box_half - 10.2) * s, c + (p.box_half - 12.5) * s
        zt, zb = p.box_top - 10.2, p.box_bottom + 12.5
        pts = [(xi, zl), (xi, zh), (xt, zh), (xt, zt + 2), (xt + 2 * s, zt), (xo, zt), (xo, zb), (xb + 2 * s, zb), (xb, zb - 2), (xb, zl)]
        bays.append(Poly(pts))
    k.ext('chamber and amplifier bay', 'Y', yf + w, yr + 1, bays, 'cut')
    # hanging pads: they touch the deck, the space between them stays free for the screen cables
    pads = []
    for n, s in SIDES:
        x, h = c + p.bolt_dx * s, 5
        pads.append(Poly([(x - col - h, p.box_top - 0.5), (x + col + h, p.box_top - 0.5), (x + col + h, p.box_top), (x + col, p.box_top + h),
                          (x + col, p.deck_z), (x - col, p.deck_z), (x - col, p.box_top + h), (x - col - h, p.box_top)]))
    k.ext('hanging pads', 'Y', yf, p.slot_y + 7, pads)
    # the left column only needs to be as deep as the screw lane: behind it the air of the left bay joins the chamber
    xl = c - p.bolt_dx
    k.ext('air passage', 'Y', yr - p.insert_depth, yr + 1, [Rect(xl - col - 0.5, xl + col + 0.5, zl, zh)], 'cut')
    k.ext('post middle left', 'Y', yr - p.insert_depth - 0.5, yr, [Octa(xl - col, xl + col, p.spk_z - 5.7, p.spk_z + 5.7, 2)])
    for n, s in SIDES:
        x, seat = c + p.bolt_dx * s, p.deck_z - p.bolt_seat
        k.ext('screw lane ' + n, 'Y', yf - 1, p.slot_y + 3.5, [Rect(x - p.bolt_lane * 0.5, x + p.bolt_lane * 0.5, p.box_bottom - 1, seat)], 'cut')
        k.ext('hanging screw M3 ' + n, 'Z', seat - 1, p.deck_z + 1, [Circ(x, p.slot_y, p.m3_hole)], 'cut')
    for n, x, z in cover_screws(p):
        insert(k, 'insert ' + n, 'Y', x, z, yr, -1)
    # wires from the speaker to the amplifier
    xr = c + p.bolt_dx
    k.ext('speaker wire hole', 'X', xr - col - 1, xr + col + 1, [Rect(yr - 7, yr - 3.4, p.box_bottom + 7, p.box_bottom + 12)], 'cut')
    # amplifier: two pads with M2 slots, a ledge behind the pin side, a window for the plugs
    xa, za, hx = amp_x(p), p.amp_z, p.amp_hole * 0.5
    top = yf + w + p.amp_gap
    k.ext('amplifier pads', 'Y', yf + w - 0.5, top, [Rect(xa - hx - 3.2, xa - hx + 2.8, za - 3, za + 3), Rect(xa + hx - 2.8, xa + hx + 3.2, za - 3, za + 3),
                                                     Rect(xa - 7, xa + 7, za + 8.5, za + 11)])
    m = p.m2_hole * 0.5
    k.ext('amplifier screw slots M2', 'Y', yf - 1, top + 1, [Rect(xa - hx - m - 1, xa - hx + m + 1, za - m, za + m), Rect(xa + hx - m - 1, xa + hx + m + 1, za - m, za + m)], 'cut')
    n2 = p.nut_m2 * 0.5
    k.ext('amplifier nuts M2', 'Y', yf - 1, yf + 1.9, [Rect(xa - hx - n2 - 1.2, xa - hx + n2 + 1.2, za - n2, za + n2), Rect(xa + hx - n2 - 1.2, xa + hx + n2 + 1.2, za - n2, za + n2)], 'cut')
    k.ext('window for the plugs', 'Y', yf - 1, yf + w + 0.5, [Rect(xa - 9.6, xa + 9.6, za + 11.9, za + 17.4)], 'cut')
    k.ext('zip tie slots', 'Y', yf - 1, yf + w + 0.5, [Rect(xa - 8, xa - 6, za - 11.8, za - 8.2), Rect(xa - 3, xa - 1, za - 11.8, za - 8.2)], 'cut')


def slats(p):
    """grille: V shaped slots at 45 degrees, cut off by the round opening"""
    t, pitch, r = 2.2 * math.sqrt(2), 3.7 * math.sqrt(2), 14.9
    out = []
    for i in range(-6, 7):
        z0 = -2.6 + i * pitch
        xs = [x / 20.0 for x in range(16, 300) if (x / 20.0) ** 2 + max(abs(z0 + x / 20.0), abs(z0 + t + x / 20.0)) ** 2 <= r * r]
        if not xs or xs[-1] - xs[0] < 2:
            continue
        a, b = xs[0], xs[-1]
        for s in (-1, 1):
            out.append(Poly([(p.box_x + a * s, p.spk_z + (z0 + a)), (p.box_x + b * s, p.spk_z + (z0 + b)),
                             (p.box_x + b * s, p.spk_z + (z0 + t + b)), (p.box_x + a * s, p.spk_z + (z0 + t + a))]))
    return out


def side_slots(p, s):
    """three 45 degree slots on the side of the cover"""
    x = p.box_x + (p.bolt_dx + p.bolt_lane * 0.5 + p.box_half) * 0.5 * s
    t = 2.2 * math.sqrt(2)
    return [Poly([(x - 6 * s, p.spk_z + (z - 6)), (x + 6 * s, p.spk_z + (z + 6)), (x + 6 * s, p.spk_z + (z + t + 6)), (x - 6 * s, p.spk_z + (z + t - 6))])
            for z in (-12.4, -5.0, 2.4)]


def speaker_cover(k):
    """cover with the grille: the speaker is screwed to it.  Prints with the outer face on the bed"""
    p = k.p
    k.part('speaker_cover')
    c, z, yr = p.box_x, p.spk_z, p.box_rim
    yo = yr + p.lid_t
    face = yo - p.grille_t - p.spk_room                         # the front of the speaker flange sits here
    h, f = p.spk_hole * 0.5, p.spk_size * 0.5
    k.ext('plate', 'Y', yr, yo, [outline(p)], 'new')
    k.ext('speaker frame', 'Y', face - 1.2, yr + 0.5, [Octa(c - f - 2.2, c + f + 2.2, z - f - 2.2, z + f + 2.2, 3)])
    k.ext('seat of the flange', 'Y', face - 2.2, face, [Rect(c - f, c + f, z - f, z + f)], 'cut')
    k.ext('room for the moving front', 'Y', face - 1, yo - p.grille_t, [Circ(c, z, p.spk_cone)], 'cut')
    k.ext('grille', 'Y', yo - p.grille_t - 0.5, yo + 1, slats(p), 'cut')
    spots = [(c - h, z - h), (c + h, z - h), (c + h, z + h), (c - h, z + h)]
    k.ext('speaker screws M2', 'Y', face - 1, yo + 1, [Circ(x, v, p.m2_hole) for x, v in spots], 'cut')
    k.ext('speaker screw heads M2', 'Y', yo - 1, yo + 1, [Circ(x, v, 4.6) for x, v in spots], 'cut')
    six = cover_screws(p)
    k.ext('cover screws M3', 'Y', yr - 1, yo + 1, [Circ(x, v, p.m3_hole) for n, x, v in six], 'cut')
    k.ext('cover screw heads M3', 'Y', yo - 1.4, yo + 1, [Circ(x, v, 6.2) for n, x, v in six], 'cut')
    k.ext('air slots for the amplifier', 'Y', yr - 1, yo + 1, side_slots(p, 1), 'cut')
    k.ext('matching slots, not through', 'Y', yo - 0.8, yo + 1, side_slots(p, -1), 'cut')


def nut_bar(k):
    """lies on the panel base, across the slot: the two hanging screws go into its inserts.  Its middle leaves the slot free for the cables"""
    p = k.p
    k.part('nut_bar')
    c, d, y, z0 = p.box_x, p.bolt_dx, p.slot_y, p.nutbar_z
    z1 = z0 + p.nutbar_t
    a, b, m = y - 6.4, y + 6.2, y - 3.0
    k.ext('bar', 'Z', z0, z1, [Poly([(c - d - 6.5, a), (c + d + 6.5, a), (c + d + 6.5, b), (c + d - 6.5, b), (c + d - 6.5, m + 3), (c + d - 9.5, m),
                                     (c - d + 9.5, m), (c - d + 6.5, m + 3), (c - d + 6.5, b), (c - d - 6.5, b)])], 'new')
    two = [c - d, c + d]
    k.ext('inserts top', 'Z', z1 - p.insert_top_h, z1 + 1, [Circ(x, y, p.insert_top_d) for x in two], 'cut')
    k.ext('inserts low', 'Z', z0 - 1, z1, [Circ(x, y, p.insert_low_d) for x in two], 'cut')


def amp_washers(k):
    p = k.p
    y = p.box_front + p.box_wall + p.amp_gap + 1.6
    for n, s in SIDES:
        x = amp_x(p) + p.amp_hole * 0.5 * s
        k.part('amp_washer_' + n)
        k.ext('washer', 'Y', y, y + 1, [Octa(x - 2.6, x + 2.6, p.amp_z - 2.6, p.amp_z + 2.6, 1.4)], 'new')
        k.ext('hole', 'Y', y - 1, y + 2, [Circ(x, p.amp_z, 2.3)], 'cut')


def hardware(k):
    """the bought parts, only to look at (sizes from the drawings)"""
    p = k.p
    c, z = p.box_x, p.spk_z
    face = p.box_rim + p.lid_t - p.grille_t - p.spk_room
    k.part('REF_speaker_BF32')
    k.ext('flange', 'Y', face - 2, face, [Rect(c - 16, c + 16, z - 16, z + 16)], 'new')
    k.ext('moving front', 'Y', face - 0.5, face + 2, [Circ(c, z, 30)])
    k.ext('basket and magnet', 'Y', face - 13, face - 1.5, [Circ(c, z, 30)])
    h = p.spk_hole * 0.5
    k.ext('holes', 'Y', face - 3, face + 1, [Circ(c - h, z - h, 2), Circ(c + h, z - h, 2), Circ(c + h, z + h, 2), Circ(c - h, z + h, 2)], 'cut')
    k.part('REF_amplifier_MAX98357A')
    xa, za, y = amp_x(p), p.amp_z, p.box_front + p.box_wall + p.amp_gap
    k.ext('board', 'Y', y, y + 1.6, [Rect(xa - 9, xa + 9, za - 2.4, za + 17.4)], 'new')
    k.ext('holes', 'Y', y - 1, y + 3, [Circ(xa - p.amp_hole * 0.5, za, 3), Circ(xa + p.amp_hole * 0.5, za, 3)], 'cut')
    k.ext('screw terminal', 'Y', y + 1.5, y + 11.9, [Rect(xa - 3.5, xa + 3.5, za - 2.4, za + 4.6)])
    k.ext('pin strip', 'Y', y - 2.5, y + 0.1, [Rect(xa - 8.9, xa + 8.9, za + 13.3, za + 15.9)])
    k.ext('pins', 'Y', y - 8.5, y - 2, [Rect(xa - 7.9, xa + 7.9, za + 14.3, za + 14.9)])
    k.part('REF_plugs')
    k.ext('dupont plugs', 'Y', y - 16.5, y - 2.5, [Rect(xa - 8.9, xa + 8.9, za + 13.3, za + 15.9)], 'new')


def build_all(k):
    speaker_box(k)
    speaker_cover(k)
    nut_bar(k)
    amp_washers(k)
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


# volume of each printed part in the tested model (mm3), used for the check at the end
VOLUMES = {'speaker_box': 35323, 'speaker_cover': 12952, 'nut_bar': 2073, 'amp_washer_left': 19, 'amp_washer_right': 19}

TITLE = 'HTFMORT speaker box v1'
TOTAL = 55                                                      # number of features, for the progress bar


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
            if ui.messageBox(why + '\n\nBuild the speaker box in a new design instead?', TITLE,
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
        top.component.name = 'HTFMORT_speaker_v1'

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
        msg = 'Done: box, cover, nut bar and 2 small washers to print + the bought parts for reference (REF_...).\n\nChange sizes in Modify > Change Parameters.'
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
