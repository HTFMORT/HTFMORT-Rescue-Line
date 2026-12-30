"""The robot dances with its tracks, arm and claws, on the beat of the song that is heard (page: Music > Dance).

It moves only while ALL of this is true (looked at 50 times a second, "why_not"):
  - the robot was armed by hand, and Tracks or Arm + claws was pressed on the page after that. This program never sends ARM.
  - that page is still open and answers (it calls twice a second), the STM32 sends its data
  - the same song goes on; no run, no ball collecting; the battery is not empty; nobody lifts or tips the robot
Anything else switches the dance off, and it stays off until the button is pressed again. It is never saved as "on".
Below that lies the STM32: the tracks stop by themselves 0.4 s after the last command (dead-man), STOP cuts motor and servo power.

The moves are planned for the whole song from its beats (beats.py), so every move STARTS on the beat; "early" sends it a little
before, because motors and gears need that time. Track moves come in pairs that add up to zero, the gyro takes out what is left.
Between two opposite moves the tracks always stand still for a moment, so gears and motor driver don't get a hard reversal.
The arm only goes from the taught carry pose a few degrees UP (away from the pick pose and the floor) and back, the claws stay
between "a bit open" and "half open": they never press against each other. The piston is too slow for a beat (15 mm/s)."""
import asyncio
import logging
import math
import random
import time

log = logging.getLogger("htfmort")
FWD = [8, 16, 26, 38, 50]                  # % for the tracks at every level (the firmware makes 45 .. 70 % at the motor out of it)
TURN = [30, 36, 44, 52, 60]                # the tracks need more to turn on the spot
LIFT = [4, 6, 8, 11, 14]                   # degrees the shoulder goes up
SNAP = [.12, .18, .24, .32, .40]           # how far the claws open and close, part of the way from closed to open
CLAW_LO = .12                              # never closer to "closed" than this
EARLY = {"tracks": .10, "arm": .14}        # s a command goes out before the beat; the slider on the page moves both
SLOW, FAST = 40.0, 110.0                   # degrees a second of the shoulder: to and from the dance, while it dances
CLAW_FAST = 230.0
RAMP, STILL = 400.0, .07                  # the firmware ramps 400 % a second; so long the tracks stand before they go the other way
VB_GENTLE, VB_STOP = 11.1, 10.7            # battery (V)
SRV_AVG, SRV_PEAK, SRV_MV = 1800, 4500, 5000      # servo supply: average mA that makes it gentler, peak and voltage that end the arm's dance
DEFAULTS = {"wild": 1, "shift": 0}


def _wrap(a):
    return (a + 180) % 360 - 180


def plan(d, wild, tracks, arm):
    """The whole song: ([(start, end, left, right, kind, latest end)], [(arrives, takes, part 0..1)] for the shoulder, the same for claw L and claw R)"""
    b, meta = [float(x) for x in d["beats"]], d["meta"]
    en, lv = d["energy"], max(1, min(5, wild)) - 1
    F, T, S, H, C = FWD[lv], TURN[lv], [], [], ([], [])
    step = 1
    while len(b) > 9 and (b[8] - b[0]) / 8 * step < .34:                    # very fast songs: every second beat
        step *= 2
    b, en = b[int(meta["one"]) % step::step], en[int(meta["one"]) % step::step]
    one = int(meta["one"]) // step % 4
    last, spin_at, busy_to, side, round_ = "", 0, 0, 1, 1
    for n, i in enumerate(range(one, len(b) - 4, 4)):                       # one bar
        t, gap = b[i:i + 5], (b[i + 4] - b[i]) / 4
        e, r = float(en[i]), random.Random(int(meta.get("seed", 0)) * 1009 + n)
        if not .2 < gap < 2:
            continue
        both = tracks and arm
        arm_on = arm and (not both or n % 4 == 3)                           # with the tracks: now and then
        solo = both and n % 8 == 7                                          # ... and then the shoulder, while the tracks stand still
        if tracks and not solo:
            side = -side
            p = min(.5 * gap, .26)
            spin_bars = max(2, min(4, math.ceil(4.8 / (4 * gap))))          # the real robot turns about 85 degrees a second
            if n < busy_to:                                                 # still turning
                kind = "unspin"
            elif lv >= 1 and e >= 55 and n - spin_at >= (8 if lv < 3 else 6) and i + 4 * spin_bars < len(b) and not (both and n % 8 + spin_bars > 7):
                kind = "spin"
            elif e < 22:
                kind = "twist"
            else:
                L = ["rock", "twist", "sway", "rock"] + (["stutter"] if gap >= .44 else []) + (["shimmy"] if gap >= .52 else [])
                kind = last if n % 2 and last in L else r.choice([k for k in L if k != last])
            f = lambda t0, len_, s, v=F: S.append((t0, t0 + len_, s * v, s * v, kind))
            w = lambda t0, len_, s, v=T: S.append((t0, t0 + len_, s * v, -s * v, kind))
            if kind == "spin":                                              # once around in 2 bars at most, the gyro ends it
                round_ = -round_                                            # one this way, the next one the other way
                S.append((t[0], b[i + 4 * spin_bars] - .5 * gap, round_ * T, -round_ * T, "spin"))
                spin_at, busy_to = n, n + spin_bars
            elif kind == "rock":
                for k in range(4):
                    f(t[k], p, side * (1, -1, 1, -1)[k])
            elif kind == "sway":
                for k in range(4):
                    f(t[k], p, side * (1, -1, -1, 1)[k])
            elif kind == "twist":
                for k in range(4):
                    w(t[k], p, side * (1, -1, -1, 1)[k])
            elif kind == "stutter":                                         # ta-ta, ta-ta: two short ones, two back
                for k in range(4):
                    for h in (0, gap / 2):
                        f(t[k] + h, min(.27 * gap, .14), side * (1, -1, 1, -1)[k], min(F, 20))
            elif kind == "shimmy":
                for k in range(4):
                    for h in (0, 1):
                        w(t[k] + h * gap / 2, min(.27 * gap, .15), side * (1, -1)[h], min(T, 36))
            last = kind
        if arm_on:
            m = min(.8 * gap, .34)
            if solo or not both and n % 8 != 7:                             # one bar of 8 the shoulder rests
                deep = .6 + .4 * min(1, e / 70)
                if solo:                                                    # inside the bar, the tracks stand
                    H += [(t[1], m, deep), (t[2], m, 0), (t[3], m, deep), (t[4], m, 0)] if gap > .42 else [(t[1], m, deep), (t[3], m, 0)]
                elif gap > .42 and e > 45 and n % 4 != 2:
                    H += [(t[0], m, deep), (t[1], m, 0), (t[2], m, deep), (t[3], m, 0)]
                else:
                    H += [(t[0], m, deep), (t[2], m, 0)]
            m, kind = min(.45 * gap, .2), r.randrange(3) if gap >= .46 else r.randrange(2)
            for k in range(4):
                a = (k + n) % 2
                if kind == 0:                                               # both: snap on the beat, open between
                    for q in C:
                        q += [(t[k] - gap / 2, m, 1), (t[k], m, 0)]
                elif kind == 1:                                             # left, right
                    C[a].append((t[k], m, 1))
                    C[1 - a].append((t[k], m, 0))
                else:                                                       # stutter: open, snap-snap
                    for q in C:
                        q += [(t[k], m, k % 2), (t[k] + gap / 2, m, 1 - k % 2)]
    if arm:
        H.append((b[-1], .5, 0))
    out = []
    for k, q in enumerate(S):                                               # nothing goes the other way before the tracks have stopped and stood a moment
        z = S[k + 1] if k + 1 < len(S) else None
        late = z[0] - max(abs(q[2]), abs(q[3])) / RAMP - STILL if z and (z[2] * q[2] < 0 or z[3] * q[3] < 0) else z[0] if z else q[1] + 1
        out.append((q[0], min(q[1], late), *q[2:], late))
    return out, H, C


def curve(L, t, i):
    """Where the part 0..1 is at the time t. i: [index of the last use], so it doesn't search from the start."""
    k = i[0]
    if k and (k > len(L) or t < L[k - 1][0] - L[k - 1][1]):
        k = 0
    while k < len(L) and t >= L[k][0]:
        k += 1
    i[0] = k
    v = L[k - 1][2] if k else 0.0
    if k < len(L):
        at, takes, to = L[k]
        if t > at - takes:
            v += (to - v) * (.5 - .5 * math.cos(math.pi * (t - at + takes) / takes))
    return v


class Dance:
    def __init__(self, panel):
        self.p = panel
        self.tracks = self.arm = False
        self.msg = ""
        self.task = None
        self.alive = 0.0
        self.key = None
        self.sent, self.n_same, self.t_drive = (0, 0), 3, 0.0
        self.srv_down = 0
        self.pos = {}                      # shoulder, claw_l, claw_r: where they are told to be (degrees)
        self.pl = None                     # what the plan was made for, and the plan
        self.hold = 0.0

    @property
    def cfg(self):
        c = self.p.cfg.setdefault("dance", {})
        for k, v in DEFAULTS.items():
            c.setdefault(k, v)
        return c

    def on(self):
        return self.tracks or self.arm

    def info(self):
        return {"type": "dance", "tracks": self.tracks, "arm": self.arm, "msg": self.msg, "level": self.level if self.on() else None, **{k: self.cfg[k] for k in DEFAULTS}}

    def push(self):
        self.p.push(self.info())

    # ------------------------------------------------------------------ may it?
    def why_not(self, tracks, arm):
        p, tel = self.p, self.p.last_tel or {}
        if time.time() - p.last_tel_time > .8:
            return "no data from the STM32"
        rl = tel.get("rl") or [0, 0]
        if (tracks and not rl[0]) or (arm and not rl[1]):
            return "the robot is not armed"
        if p.liner.active():
            return "a run is on"
        if p.collector.active():
            return "it is collecting a ball"
        if tel.get("pty"):
            return "the party on the robot is on: stop it first"
        vb = (tel.get("vb") or 0) / 1000
        if 6 < vb < VB_STOP:
            return f"the battery is almost empty ({vb:.1f} V)"
        im = tel.get("imu") or {}
        if im.get("ok") and max(abs(im.get("pit", 0)), abs(im.get("rol", 0))) > 200:
            return "the robot is tilted: put it flat on the floor"
        if tracks and not tel.get("yb"):
            return "the motor driver does not answer"
        if arm:
            return self._arm_problem(tel)
        return None

    def _arm_problem(self, tel):
        g = self._geo()
        if isinstance(g, str):
            return g
        if (tel.get("sg") or {}).get("st"):
            return "the servo protection has relaxed the servos: see Workshop > Servos"
        s = tel.get("srv") or {}
        if s.get("ok") and tel.get("rl")[1] and s.get("mv", 6000) < SRV_MV:
            return f"the servo supply is too low ({s['mv'] / 1000:.1f} V)"
        return None

    def _geo(self):
        """Channels and limits from the taught poses, or a text: what is missing."""
        P, out = self.p.cfg.get("poses", {}), {}
        for n in ("shoulder_carry", "shoulder_pick", "claw_open", "claw_closed"):
            if not P.get(n, {}).get("taught"):
                return "teach the arm poses first (Workshop > Servos)"
        get = lambda n, s: float(P[n]["servos"][s])
        lim = {s["id"]: s for s in self.p.cfg["servos"]}
        try:
            up = 1 if get("shoulder_carry", "shoulder") > get("shoulder_pick", "shoulder") else -1
            base = get("shoulder_carry", "shoulder")
            if abs(base - get("shoulder_pick", "shoulder")) < 20:
                return "carry and pick are almost the same pose: teach them again"
            lo, hi = lim["shoulder"]["min"], lim["shoulder"]["max"]
            sh = ((self.p.last_tel or {}).get("sg") or {}).get("sh")
            if sh and sh[2]:                                                # measured limits, kept in the STM32
                lo, hi = max(lo, sh[0]), min(hi, sh[1])
                if not lo <= base <= hi:
                    return "the Carry pose is outside the limits of the shoulder: teach it again"
            lo, hi = lo + 10, hi - 10
            room = (hi - base) if up > 0 else (base - lo)
            out["shoulder"] = (int(lim["shoulder"]["ch"]), base, up * max(0.0, min(room, LIFT[self.level - 1] if self.on() else LIFT[0])))
            for c in ("claw_l", "claw_r"):
                a, b = get("claw_closed", c), get("claw_open", c)
                if abs(b - a) < 15:
                    return "claws open and closed are almost the same pose: teach them again"
                out[c] = (int(lim[c]["ch"]), a, b)
        except (KeyError, TypeError, ValueError):
            return "teach the arm poses first (Workshop > Servos)"
        return out

    # ------------------------------------------------------------------ buttons
    async def set(self, tracks, arm):
        """Both buttons of the page. (ok, text)"""
        tracks, arm = bool(tracks), bool(arm)
        if not (tracks or arm):
            self.off("")
            return True, ""
        h = self._heard()
        if not h:
            return False, "play a song first"
        if not h[2]:
            return False, "I don't know the beats of this song yet, try again in a moment"
        why = self.why_not(tracks, arm)
        if why:
            return False, why
        if arm and not self.arm:
            sv, g = self.p.last_tel.get("sv") or [], self._geo()
            now = {k: sv[g[k][0]] if g[k][0] < len(sv) else -1 for k in g}
            if min(now.values()) < 0:                                       # without a pulse nobody knows where the arm is: the first command would be a jump
                return False, "first bring the arm to Carry and the claws to Open (Workshop > Servos)"
            shut = [abs(now[c] - g[c][1]) < .3 * abs(g[c][2] - g[c][1]) for c in ("claw_l", "claw_r")]
            if self.p.collector.state == "done" and any(shut):
                return False, "the claws may still hold a ball: open them first"
            self.pos = {k: float(v) for k, v in now.items()}
            self.told = {}
            self.t_arm, self.ready, self.amps = time.monotonic(), False, 0.0
        if tracks and not self.tracks:
            self.yaw0, self.turned = None, 0.0
        if arm < self.arm:
            self._calm()
        fresh = not self.on()
        self.tracks, self.arm, self.msg = tracks, arm, ""
        if not tracks:
            self._drive(0, 0, True)
        if fresh:
            self.key, self.alive, self.hold, self.srv_down, self.peaks = h[1], time.monotonic(), 0.0, 0, 0
            asyncio.ensure_future(self.p.link.request("TELEM 100", retries=0))
            if not self.task or self.task.done():
                self.task = asyncio.ensure_future(self._run())
            log.info("dance: on (tracks %s, arm %s, level %s)", tracks, arm, self.cfg["wild"])
        self.push()
        return True, ""

    def tune(self, q):
        try:
            if "wild" in q:
                self.cfg["wild"] = max(1, min(5, int(q["wild"])))
            if "shift" in q:
                self.cfg["shift"] = max(-300, min(300, int(q["shift"])))
        except (TypeError, ValueError):
            return False, "bad value"
        self.push()
        return True, ""

    def off(self, why, quiet=False):
        """Ends the dance now. quiet: somebody else drives from here on (a run, the pad, STOP): send nothing more after the 0."""
        if not self.on():
            return
        arm = self.arm
        self.tracks = self.arm = False
        self.msg = why
        self._drive(0, 0, True)
        if arm and not quiet:
            self._calm()
        if not self.p.liner.active():
            asyncio.ensure_future(self.p.link.request("TELEM 200", retries=0))
        log.info("dance: off %s", why)
        self.push()

    def before(self, start):
        """Wraps the start of a run or of collecting: the dance is over before it begins."""
        async def go(*a, **k):
            if self.on():
                arm = self.arm
                self.off("a run or collecting starts")
                if arm:
                    await asyncio.sleep(.4)                                 # the arm is back at Carry
            return await start(*a, **k)
        return go

    # ------------------------------------------------------------------ the moves
    @property
    def level(self):
        w = int(self.cfg["wild"])
        vb = ((self.p.last_tel or {}).get("vb") or 0) / 1000
        return max(1, min(w, 1 if 6 < vb < VB_GENTLE else 5) - (self.srv_down if self.arm else 0))

    def _heard(self):
        h = self.p.audio.heard() if self.p.audio else None
        return None if h and h[1] == "test" else h           # the sync test is no song: nothing moves to it

    def _drive(self, l, r, again=False):
        l, r = int(l), int(r)
        now = time.monotonic()
        if (l, r) != self.sent or again:
            self.sent, self.n_same, self.t_drive = (l, r), 0, now
        elif now - self.t_drive >= .08 and ((l or r) or self.n_same < 3):   # moving: again and again (dead-man). Standing: three times, one could get lost
            self.n_same += 1
            self.t_drive = now
        else:
            return
        self.p.link.fire(f"DRIVE {l} {r}")

    def _calm(self):
        """The arm goes back to Carry, slowly, if nobody else needs it."""
        g = self._geo()
        if isinstance(g, str) or not self.pos:
            return
        pos, self.pos = self.pos, {}
        end = {"shoulder": g["shoulder"][1], **{c: g[c][1] + CLAW_LO * (g[c][2] - g[c][1]) for c in ("claw_l", "claw_r")}}

        async def go():
            for _ in range(60):
                rl = (self.p.last_tel or {}).get("rl") or [0, 0]
                if self.arm or not rl[1] or self.p.collector.active():
                    return
                for k in pos:
                    q = SLOW * .05
                    pos[k] += max(-q, min(q, end[k] - pos[k]))
                    self.p.link.fire(f"SERVO {g[k][0]} {pos[k]:.1f}")
                if all(abs(end[k] - pos[k]) < .1 for k in pos):
                    return
                await asyncio.sleep(.05)
        asyncio.ensure_future(go())

    async def _run(self):
        n = 0
        while self.on():
            t0 = time.monotonic()
            try:
                self._tick(t0, n)
            except Exception as e:
                log.exception("dance")
                self.off(f"error: {e}")
            n += 1
            await asyncio.sleep(max(.004, .02 - (time.monotonic() - t0)))

    def _tick(self, now, n):
        why = self.why_not(self.tracks, self.arm)
        if why:
            self.off(why, quiet=True)
            return
        if now - self.alive > 2.5:
            self.off("the page is gone")
            return
        h = self._heard()
        if h and h[1] != self.key:
            self.off("the song is over")
            return
        if not h or not h[2]:
            self.hold = self.hold or now
            self._drive(0, 0)
            if now - self.hold > .5:
                self.off("the music stopped")
            return
        self.hold = 0.0
        lv = self.level
        q = (h[1], lv, self.tracks, self.arm)
        if not self.pl or self.pl[0] != q:
            self.pl = (q, *plan(h[2], lv, self.tracks, self.arm))
            self.ix = [[0], [0], [0]]
            self.at, self.spun = 0, None
            self.push()
        t = h[3] + self.cfg["shift"] / -1000                                # + = later
        if self.tracks:
            self._tracks(t + EARLY["tracks"])
        if self.arm:
            self._arm(t + EARLY["arm"], now, n)

    def _yaw(self):
        """Degrees turned since the dance began, + = right. None without a gyro."""
        im = self.p.last_tel.get("imu") or {}
        if not im.get("ok"):
            return None
        y = im.get("yaw", 0) / 10 * ((self.p.cfg.get("imu") or {}).get("yaw_sign") or 1)
        if self.yaw0 is not None:
            self.turned += _wrap(y - self.yaw0)
        self.yaw0 = y
        return self.turned

    def _tracks(self, t):
        S, yaw = self.pl[1], self._yaw()
        if self.at > len(S) or self.at and t < S[self.at - 1][0]:           # the song jumped back
            self.at = 0
        while self.at < len(S) and t >= S[self.at][0]:
            self.at += 1
            self.spun = None
        k = self.at - 1
        l = r = 0
        if k >= 0:
            a, b, l, r, kind, late = S[k]
            if kind == "spin":
                if self.spun is None:
                    self.spun = (yaw or 0.0, time.monotonic(), False) if t - a < .15 else (0, 0, True)           # joined in the middle: not any more
                y0, t0, done = self.spun
                turned, dt = abs((yaw or 0.0) - y0), time.monotonic() - t0
                rate = turned / max(.3, dt)
                if done or t >= b or yaw is None or turned + rate * .25 >= 350:
                    self.spun = (y0, t0, True)
                    l = r = 0
            else:
                d = b - a
                if l * r < 0 and yaw is not None:                           # a turn: shorter or longer, so that it comes back to where it looked
                    e = _wrap(yaw) * (1 if l > 0 else -1)
                    d *= max(.5, min(1.3, 1 - e / 50))
                if t >= min(a + d, late):
                    l = r = 0
        self._drive(l, r)

    def _arm(self, t, now, n):
        g = self._geo()
        tel = self.p.last_tel
        s = tel.get("srv") or {}
        if n % 10 == 0 and s.get("ok"):                                     # 5 times a second: what do the servos draw
            ma = s.get("ma", 0)
            self.amps += (ma - self.amps) * .03
            peak = min(SRV_PEAK, (tel.get("sg") or {}).get("lim", SRV_PEAK))      # end the dance gently before the servo protection drops the arm
            self.peaks = self.peaks + 1 if ma > peak else 0
            if self.peaks >= 3:
                self.arm, tr = False, self.tracks
                self._calm()
                self.msg = f"the arm stopped: the servos draw {ma / 1000:.1f} A"
                self.push()
                if not tr:
                    self.off(self.msg, quiet=True)
                return
            if self.amps > SRV_AVG and self.srv_down < 4:
                self.srv_down += 1
                self.amps *= .8
        ch, base, lift = g["shoulder"]
        lv = self.level
        want = {"shoulder": base + lift * (curve(self.pl[2], t, self.ix[0]) if self.ready else 0.0)}
        for i, c in enumerate(("claw_l", "claw_r") if n % 2 == 0 or not self.ready else ()):          # the claws 25 times a second are enough
            _, a, b = g[c]
            v = CLAW_LO + SNAP[lv - 1] * (curve(self.pl[3][i], t, self.ix[1 + i]) if self.ready else 0.0)
            want[c] = a + (b - a) * v
        for k, w in want.items():
            v = SLOW * .02 if not self.ready else FAST * .02 if k == "shoulder" else CLAW_FAST * .04
            self.pos[k] += max(-v, min(v, w - self.pos[k]))
            if abs(self.pos[k] - self.told.get(k, -99)) >= .4 or n % 50 == 0:
                self.told[k] = self.pos[k]
                self.p.link.fire(f"SERVO {g[k][0]} {self.pos[k]:.1f}")
        if not self.ready:                                                  # first slowly to Carry, then it dances
            self.ready = all(abs(want[k] - self.pos[k]) < .5 for k in want)
