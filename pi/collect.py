"""
Lock on a detected sphere, drive to it and pick it up.

Modes
  aim       turn on the spot to keep the ball lined up with the arm (never ends)
  approach  drive until the ball sits on the taught pickup spot, then stop
  collect   approach + run the grab sequence (claw, shoulder, piston)

How the approach works (visual servoing, no map needed):
  The pickup spot is taught once: put a ball where the claw grabs it and press
  "Teach pickup spot". The page stores where that ball appears in the image
  (u, v) and how far it is (dist_mm). While approaching, the robot turns until
  the ball's u matches and drives until its distance matches.
  Turning is always done in short pulses followed by a fresh look (the tracks
  have a 40 % minimum output, so a slow continuous turn is not possible and a
  fast one smears the ball across the image). The pulse length learns itself:
  after every pulse it measures how far the ball really moved and adjusts.
  A pulse that doesn't move the robot at all (carpet, stuck track) gets longer,
  and once it is at pulse_max_ms it gets 10 % more power instead.
  Far away it drives forward continuously with small steering corrections;
  close to the spot it creeps in pulses too.

Safety: any manual drive/piston command from the page, STOP, or the last page
closing aborts the run. Motors also stop by themselves 0.4 s after the last
command (firmware dead-man).
"""
import asyncio
import csv
import logging
import os
import time

log = logging.getLogger("collect")

DEFAULTS = {
    "pickup": None,            # taught: {"u", "v", "dist_mm", "diam_mm"}
    "max_fwd": 45,             # % command limits while approaching
    "max_turn": 30,
    "turn_gain": 150,          # % per unit of image-width error
    "fwd_gain": 0.15,          # % per mm of distance error
    "turn_first": 0.12,        # if the ball is more than this off (image width share), turn before driving
    "tol_side_mm": 12,         # done when the ball is within this many mm sideways ...
    "tol_mm": 20,              # ... and this many mm in distance of the taught spot
    "tol_u": 0.02,             # smallest sideways tolerance as image share
    "near_mm": 150,            # closer than this to the spot: pulse mode
    "far_coast_s": 0.35,       # far away: keep driving this long when the ball drops out for a moment
    "blind_mm": 90,            # ball vanishes (arm shadow) when last seen at most this far short of the spot ...
    "blind_u": 0.06,           # ... and this well centred: creep the rest blind and grab
    "pulse_turn_pct": 40,      # power of a turn pulse (command %, the firmware makes 40 -> 64 % real)
    "pulse_fwd_pct": 30,       # power of a creep pulse
    "pulse_pct_max": 80,       # pulses that don't move the robot get +10 % up to this
    "pulse_pct_min": 30,       # pulses that overshoot (or swing the ball out of view) get -10 % down to this
    "weak_u": 0.03,            # a longest pulse that moves the ball less than this (image share) gets +10 %
    "pulse_min_ms": 60,        # first (probe) pulse; it gets longer until the robot really moves
    "pulse_max_ms": 300,
    "settle_ms": 250,          # wait after a pulse before measuring again
    "stable_n": 3,             # this many good measurements in a row = arrived
    "lost_s": 1.5,             # stop if the ball is not seen for this long
    "timeout_s": 45,
    "v_mm": 1000,              # used when the distance is unknown: v error x this = "mm"
    "sequence": [
        {"pose": "claw_open"},
        {"pose": "shoulder_pick"},
        {"piston": 100, "ms": 2000},
        {"pose": "claw_closed"},
        {"wait": 400},
        {"piston": -100, "ms": 3800},
        {"pose": "shoulder_carry"},
    ],
}


class Failed(Exception):
    pass


class Collector:
    def __init__(self, panel):
        self.p = panel
        self.state = "idle"
        self.msg = ""
        self.mode = None
        self.locked = None
        self.task = None
        self.last_xy = None
        self.err = None            # (eu, ez) for the page
        self.learned = {}          # pulse power and speed learned in earlier runs (kept until restart)
        self.trace = []            # what one run saw and did, saved to logs/collect_*.csv
        self.trace_t0 = 0.0

    # ---- info for page + overlay
    def info(self):
        c = self.p.cfg.get("collect", {})
        return {"state": self.state, "msg": self.msg, "mode": self.mode, "locked": self.locked,
                "pickup": c.get("pickup"), "err": self.err}

    def active(self):
        return self.task is not None and not self.task.done()

    # ---- control
    async def start(self, track_id, mode):
        if self.active():
            await self.abort("new lock")
        c = self.p.cfg["collect"]
        tel = self.p.last_tel or {}
        rl = tel.get("rl", [0, 0])
        if not rl[0]:
            return False, "motor relay is off: press ARM first"
        why = self._motor_problem()
        if why:
            return False, why
        if mode in ("approach", "collect") and not c.get("pickup"):
            return False, "teach the pickup spot first (Rescue > Arm)"
        if mode == "collect":
            if not rl[1]:
                return False, "servo relay is off: press ARM first"
            missing = self.untaught_poses()
            if missing:
                return False, "teach these poses first: " + ", ".join(missing)
        targets, _ = self.p.vision.targets()
        t = next((x for x in targets if x["id"] == track_id), None)
        if t is None:
            return False, f"target #{track_id} not visible"
        self.locked, self.mode = track_id, mode
        self.last_xy = (t["x"], t["y"], t["r"], t["dist"], t["color"])
        self.state, self.msg, self.err = "starting", "", None
        self.task = asyncio.ensure_future(self._run())
        return True, ""

    async def grab_only(self):
        if self.active():
            return False, "busy"
        tel = self.p.last_tel or {}
        if not (tel.get("rl", [0, 0])[0] and tel.get("rl", [0, 0])[1]):
            return False, "press ARM first"
        missing = self.untaught_poses()
        if missing:
            return False, "teach these poses first: " + ", ".join(missing)
        self.mode, self.locked = "grab test", None
        self.state, self.msg = "grab", ""
        self.task = asyncio.ensure_future(self._grab_task())
        return True, ""

    async def abort(self, why="aborted"):
        was = self.active()
        if was:
            self.task.cancel()
            try:
                await self.task
            except (asyncio.CancelledError, Exception):
                pass
        if was or self.locked is not None:
            await self._req("DRIVE 0 0")
            await self._req("PISTON 0")
            self.state, self.msg = "idle", why
            log.info("collect: %s", why)
        self.locked, self.mode, self.err = None, None, None

    def untaught_poses(self):
        poses = self.p.cfg.get("poses", {})
        need = []
        for step in self.p.cfg["collect"].get("sequence", []):
            name = step.get("pose")
            if name and not poses.get(name, {}).get("taught") and name not in need:
                need.append(name)
        return need

    # ---- helpers
    async def _req(self, cmd):
        ok, data = await self.p.link.request(cmd, retries=1)
        return ok

    def _motor_problem(self):
        """Why the tracks can't move right now (None = looks fine), from the STM32 telemetry."""
        if time.time() - getattr(self.p, "last_tel_time", 0) > 1.5:
            return "no data from the STM32 (is it running and connected to the Pi?)"
        tel = self.p.last_tel or {}
        if not tel.get("rl", [0, 0])[0]:
            return "motor relay is off: press ARM first"
        if not tel.get("yb"):
            return "the Yahboom motor driver does not answer on I2C: check its I2C cable"
        mot = tel.get("mot") or {}
        if mot.get("ok") and mot.get("mv", 0) < 9000:
            return (f"no battery power on the motor rail ({mot.get('mv', 0) / 1000:.1f} V): "
                    "is the battery connected and switched on?")
        return None

    def _track_out(self):
        """Biggest output % of the two track motors in the last telemetry."""
        out = (self.p.last_tel or {}).get("out") or [0, 0, 0, 0]
        ch = (getattr(self.p, "info", None) or {}).get("ch") or {}
        idx = [ch.get("left", 1) - 1, ch.get("right", 2) - 1]
        return max(abs(out[i]) for i in idx if 0 <= i < len(out))

    def _tr(self, event, **kw):
        if len(self.trace) < 20000:
            row = {"t": round(time.time() - self.trace_t0, 3), "event": event, "msg": self.msg}
            row.update(kw)
            self.trace.append(row)

    def _save_trace(self):
        """One CSV per run in pi/logs/ (newest 30 kept), to see afterwards what happened."""
        if not self.trace:
            return
        try:
            d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
            os.makedirs(d, exist_ok=True)
            name = os.path.join(d, time.strftime("collect_%Y%m%d_%H%M%S.csv"))
            cols = ["t", "event", "id", "miss", "x", "y", "dist", "eu", "ez", "l", "r",
                    "turn_pct", "fwd_pct", "k_turn", "k_fwd", "msg"]
            with open(name, "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
                w.writeheader()
                w.writerows(self.trace)
            old = sorted(x for x in os.listdir(d) if x.startswith("collect_") and x.endswith(".csv"))
            for x in old[:-30]:
                os.remove(os.path.join(d, x))
            log.info("collect: trace saved to %s", name)
        except Exception as e:
            log.warning("collect: could not save the trace: %s", e)

    async def _drive(self, l, r):
        m = max(1.0, abs(l) / 100, abs(r) / 100)
        l, r = round(l / m), round(r / m)
        self._tr("drive", l=l, r=r)
        ok, _ = await self.p.link.request(f"DRIVE {l} {r}", retries=0)
        return ok

    async def _hold(self, cmd, ms):
        end = time.time() + ms / 1000
        while time.time() < end:
            await self.p.link.request(cmd, retries=0)
            await asyncio.sleep(0.1)

    async def pose(self, name, wait=True):
        pose = self.p.cfg.get("poses", {}).get(name)
        if not pose:
            raise Failed(f"no pose '{name}'")
        tel = self.p.last_tel or {}
        sv = tel.get("sv", [-1] * 16)
        travel = 0.0
        for sid, deg in pose.get("servos", {}).items():
            ch = self.p.servo_ch(sid)
            if ch is None:
                raise Failed(f"pose '{name}': no servo with id '{sid}' in config")
            cur = sv[ch] if ch < len(sv) else -1
            travel = max(travel, 0.8 if cur is None or cur < 0 else abs(deg - cur) / 240)
            if not await self._req(f"SERVO {ch} {int(deg)}"):
                if ((self.p.last_tel or {}).get("sg") or {}).get("st"):
                    raise Failed("the servo protection has relaxed the servos: see Workshop > Servos")
                raise Failed(f"servo {sid} (CH{ch}) did not answer")
        if wait:
            await asyncio.sleep(travel + 0.15)

    async def _wait_fresh(self, after):
        end = time.time() + 1.5
        while time.time() < end:
            s = self.p.vision.snapshot()
            if s and s["t"] > after:
                return
            await asyncio.sleep(0.02)

    async def _look(self, pred=None):
        """The ball as it is now, after a pulse. The tracker smooths positions and keeps a
        lost ball for 2 frames at its old place, and a ball that jumped far gets a new id
        that needs `confirm` frames. So wait a few new frames and accept only a fresh
        sighting (miss == 0). None = not in view."""
        frames, last, t = 0, None, None
        end = time.time() + 1.0
        while time.time() < end:
            s = self.p.vision.snapshot()
            if s and s["t"] != last:
                last = s["t"]
                frames += 1
                if frames >= 3:
                    t = self._target(pred)
                    if t is not None and t["miss"] == 0:
                        return t
                    if frames >= 7:
                        return None
            await asyncio.sleep(0.02)
        return t if t is not None and t["miss"] == 0 else None

    async def _settle(self):
        c = self.p.cfg["collect"]
        stop_t = time.time()
        await asyncio.sleep(c["settle_ms"] / 1000)
        await self._wait_fresh(stop_t + c["settle_ms"] / 1000)

    async def _pulse(self, l, r, ms):
        # also records what the motors really did, so a pulse that doesn't move
        # the robot can be explained (no answer / no output / no current / stuck)
        seen = {"sent": 0, "answered": 0, "out": 0, "ma": 0}
        t_start = time.time()
        end = t_start + ms / 1000

        def sample():
            if getattr(self.p, "last_tel_time", 0) > t_start:
                seen["out"] = max(seen["out"], self._track_out())
                seen["ma"] = max(seen["ma"], ((self.p.last_tel or {}).get("mot") or {}).get("ma", 0))

        while True:
            seen["sent"] += 1
            if await self._drive(l, r):
                seen["answered"] += 1
            sample()
            left = end - time.time()
            if left <= 0:
                break
            await asyncio.sleep(min(0.1, left))
        sample()
        await self._drive(0, 0)
        await asyncio.sleep(0.05)
        sample()
        self.last_pulse = seen
        await self._settle()

    def _no_turn_reason(self, pct):
        """Called when the longest, strongest turn pulse didn't move the ball in the image."""
        why = self._motor_problem()
        if why:
            return why
        s = getattr(self, "last_pulse", None) or {}
        if s.get("sent") and not s.get("answered"):
            return "the STM32 did not answer the DRIVE commands"
        if s.get("out", 0) < 5:
            return "the motors got no output from the firmware during the turn (out stayed at 0 %)"
        ma = s.get("ma", 0)
        if ma < 300:
            return (f"motors driven at {s['out']} % but almost no current ({ma} mA): "
                    "check the motor cables on the Yahboom and the motor power")
        return (f"motors at {s['out']} % and {ma} mA but the ball did not move in the image: "
                "tracks blocked, or the ball is being pushed along by the robot")

    def _target(self, pred=None):
        """The locked ball. If its track is gone, take another track only if it is surely the
        same ball: seen in this frame, close to where the ball should be, the same size and
        distance, and (once the vision has a picture of it) the same colours. A wrong ball is
        worse than none: with none, the turn code turns back to look for it."""
        targets, size = self.p.vision.targets()
        t = next((x for x in targets if x["id"] == self.locked and x["miss"] <= 2), None)
        if t is None and self.last_xy:
            lx, ly, lr, ld, lc = self.last_xy
            if pred:
                lx, ly = pred
            W, H = size or (640, 480)
            similar = getattr(self.p.vision, "similar", None)
            best, best_score = None, None
            for x in targets:
                if x["miss"] != 0 or not 0.7 < x["r"] / max(lr, 1) < 1.4 or not self._same_colour(lc, x["color"]):
                    continue
                if ld and x["dist"] and not 0.7 < x["dist"] / ld < 1.4:
                    continue
                dpx = (((x["x"] - lx) * W) ** 2 + ((x["y"] - ly) * H) ** 2) ** 0.5
                if dpx > max(2.5 * lr, 50):
                    continue
                look = similar(x["x"], x["y"], x["r"]) if similar else None
                if look is not None and look < 0.7:
                    continue                            # right place, wrong look (a carpet circle)
                score = (look if look is not None else 0.5) - dpx / (10 * max(lr, 1))
                if best_score is None or score > best_score:
                    best, best_score = x, score
            if best:
                log.info("collect: re-acquired #%s -> #%d", self.locked, best["id"])
                self._tr("reacquire", id=best["id"], x=round(best["x"], 3), y=round(best["y"], 3))
                self.locked = best["id"]
                t = best
        if t:
            self.last_xy = (t["x"], t["y"], t["r"], t["dist"], t["color"])
        return t

    @staticmethod
    def _same_colour(a, b):
        light = {"silver", "grey"}
        return a == b or "?" in (a, b) or (a in light and b in light)

    def _errors(self, t, c):
        pk = c.get("pickup") or {"u": 0.5}
        eu = t["x"] - pk["u"]
        ez = None
        if pk.get("dist_mm") is not None and t["dist"] is not None:
            ez = t["dist"] - pk["dist_mm"]
        elif pk.get("v") is not None:
            ez = (pk["v"] - t["y"]) * c["v_mm"]
        return eu, ez

    # ---- main loop
    async def _run(self):
        c = self.p.cfg["collect"]
        try:
            if self.p.cfg.get("poses", {}).get("cam_collect", {}).get("taught"):
                await self.pose("cam_collect")
            if self.mode == "collect" and self.p.cfg.get("poses", {}).get("shoulder_carry", {}).get("taught"):
                await self.pose("shoulder_carry", wait=False)     # arm up and out of the camera view
            self.state = "aim" if self.mode == "aim" else "approach"
            t0 = time.time()
            self.trace, self.trace_t0 = [], t0
            last_far = None            # (time, (l, r)) of the last continuous drive with the ball seen
            last_seen = None           # last real sighting near the spot: {"t", "eu", "ez"} for the blind finish
            far_prev = None            # (time, ez) of the last far-drive sighting at creep power
            far_speed = None           # mm/s measured while driving at creep power (blind finish needs it)
            blind = False
            lost_since = None
            stable = 0
            L = self.learned
            turn_pct = L.get("turn_pct", c["pulse_turn_pct"])
            fwd_pct = L.get("fwd_pct", c["pulse_fwd_pct"])
            k_turn = L.get("k_turn")   # u per ms at turn_pct, learned from a pulse that moved
            k_fwd = L.get("k_fwd")     # mm per ms at fwd_pct
            probe_turn = probe_fwd = c["pulse_min_ms"]
            pred = None
            while True:
                now = time.time()
                if self.mode != "aim" and now - t0 > c["timeout_s"]:
                    raise Failed("timeout")
                t = self._target(pred)
                pred = None
                if t is None:
                    lost_since = lost_since or now
                    self._tr("lost")
                    if last_far and now - last_far[0] < c.get("far_coast_s", 0.35):
                        # driving far away and the ball dropped out for a moment (blur, a missed
                        # frame): keep going instead of stop-and-go
                        self.msg = "ball hidden for a moment, still driving"
                        await self._drive(*last_far[1])
                        await asyncio.sleep(0.1)
                        continue
                    last_far = None
                    ls = last_seen
                    if (self.mode != "aim" and ls and now - ls["t"] < 4.0 and abs(ls["eu"]) <= c.get("blind_u", 0.06)
                            and -c["tol_mm"] <= ls["ez"] <= c.get("blind_mm", 90)):
                        # it was almost on the spot and disappeared: under the arm's shadow / too close
                        # for the camera. Do the last bit from memory and grab.
                        await self._drive(0, 0)
                        self.msg = f"ball hidden near the claw ({ls['ez']:.0f} mm short): finishing blind"
                        log.info("collect: %s", self.msg)
                        self._tr("blind", eu=round(ls["eu"], 3), ez=round(ls["ez"]))
                        if abs(ls["eu"]) > ls["tol_u"] and k_turn:
                            ms = max(c["pulse_min_ms"], min(c["pulse_max_ms"], 0.7 * abs(ls["eu"]) / k_turn))
                            sgn = 1 if ls["eu"] > 0 else -1
                            await self._pulse(turn_pct * sgn, -turn_pct * sgn, ms)
                        if ls["ez"] > c["tol_mm"] / 2:
                            # mm per ms: learned from creep pulses, else from the drive at creep power
                            # (a short pulse also spends time speeding up: count 80 % of that speed)
                            k = k_fwd or (0.8 * far_speed / 1000 if far_speed else None)
                            ms = (0.9 * ls["ez"] / k) if k else 2 * c["pulse_min_ms"]
                            ms = max(c["pulse_min_ms"], min(2 * c["pulse_max_ms"], ms))
                            await self._pulse(fwd_pct, fwd_pct, ms)
                        blind = True
                        break
                    await self._drive(0, 0)
                    self.msg = "ball not visible, waiting"
                    if now - lost_since > c["lost_s"]:
                        raise Failed("ball lost")
                    await asyncio.sleep(0.1)
                    continue
                lost_since = None
                eu, ez = self._errors(t, c)
                self._tr("see", id=t["id"], miss=t["miss"], x=round(t["x"], 3), y=round(t["y"], 3),
                         dist=t["dist"] and round(t["dist"]), eu=round(eu, 3),
                         ez=None if ez is None else round(ez), turn_pct=turn_pct, fwd_pct=fwd_pct,
                         k_turn=k_turn and round(k_turn * 1000, 3), k_fwd=k_fwd and round(k_fwd * 1000))
                self.err = {"u": round(eu, 3), "mm": None if ez is None else round(ez),
                            "turn_pct": turn_pct, "fwd_pct": fwd_pct,
                            "turn_u_per_s": None if k_turn is None else round(k_turn * 1000, 3),
                            "fwd_mm_per_s": None if k_fwd is None else round(k_fwd * 1000)}
                L.update(turn_pct=turn_pct, fwd_pct=fwd_pct, k_turn=k_turn, k_fwd=k_fwd)
                if ez is None and self.mode != "aim":
                    raise Failed("no distance to the ball and no taught v")
                # tolerances: what the claw allows, but never finer than the smallest
                # step the robot can make (half of one minimum pulse)
                K = self.p.vision.cam.K
                W = self.p.vision.cam.w
                dist = t["dist"] or (c.get("pickup") or {}).get("dist_mm") or 250
                tol_u = max(c["tol_u"], c["tol_side_mm"] * K[0] / (W * max(dist, 50)))
                if k_turn is not None:
                    tol_u = max(tol_u, 0.55 * k_turn * c["pulse_min_ms"])
                tol_z = c["tol_mm"] if k_fwd is None else max(c["tol_mm"], 0.55 * k_fwd * c["pulse_min_ms"])
                on_u = abs(eu) < tol_u
                on_z = self.mode == "aim" or abs(ez) < tol_z
                if t["miss"] == 0 and ez is not None:
                    last_seen = {"t": now, "eu": eu, "ez": ez, "tol_u": tol_u}
                if on_u and on_z:
                    await self._drive(0, 0)
                    if self.mode == "aim":
                        self.msg = "lined up"
                        await asyncio.sleep(0.1)
                        continue
                    stable += 1
                    self.msg = f"on the spot ({stable}/{c['stable_n']})"
                    if stable >= c["stable_n"]:
                        break
                    await self._settle()
                    continue
                stable = 0
                if not on_u and (self.mode == "aim" or abs(eu) > c["turn_first"] or abs(ez) <= c["near_mm"]):
                    # ---- turn pulse, then look again
                    last_far = None
                    if k_turn is None:      # not learned yet: short probe pulse, longer if it didn't move
                        ms = probe_turn
                    else:
                        ms = max(c["pulse_min_ms"], min(c["pulse_max_ms"], 0.7 * abs(eu) / k_turn))
                    turn = turn_pct * (1 if eu > 0 else -1)
                    self.msg = f"turn pulse {ms:.0f} ms at {turn_pct}%, u error {eu:+.3f}"
                    await self._pulse(turn, -turn, ms)
                    expect = eu if k_turn is None else min(abs(eu), k_turn * ms) * (1 if eu > 0 else -1)
                    pred = (t["x"] - expect, t["y"])
                    t2 = await self._look(pred)
                    pct_min = c.get("pulse_pct_min", 30)
                    if t2 is None:
                        # the pulse swung the ball out of the picture: turn back in small steps
                        # until it is seen again, and use less power from now on
                        new_pct = max(pct_min, turn_pct - 10)
                        log.info("collect: ball left the view after a %d ms turn at %d%%", ms, turn_pct)
                        steps = [max(c["pulse_min_ms"], 0.6 * ms)] + [max(c["pulse_min_ms"], 0.35 * ms)] * 4
                        for i, back_ms in enumerate(steps, 1):
                            self.msg = f"ball left the view, turning back to find it ({i}/{len(steps)})"
                            await self._pulse(-turn, turn, back_ms)
                            t2 = await self._look((t["x"], t["y"]))
                            if t2 is not None:
                                break
                        if t2 is None:
                            raise Failed("ball lost: it left the view during a turn and turning back did not find it")
                        log.info("collect: found again after %d step(s) back", i)
                        if new_pct != turn_pct:
                            turn_pct, k_turn, probe_turn = new_pct, None, c["pulse_min_ms"]
                        elif k_turn is not None:
                            k_turn *= 1.6       # already at the lowest power: shorter pulses
                        L.update(turn_pct=turn_pct, k_turn=k_turn)   # kept even if this run fails
                        lost_since = None
                        pred = (t2["x"], t2["y"])
                        continue
                    pred = (t2["x"], t2["y"])
                    if t2 is not None:
                        eu2, _ = self._errors(t2, c)
                        moved = (eu - eu2) * (1 if eu > 0 else -1)
                        if moved > 1.6 * abs(eu) and ms <= c["pulse_min_ms"] + 1 and turn_pct > pct_min:
                            # even the shortest pulse turns much too far (strong motors, full
                            # battery): less power instead of an even shorter pulse
                            self.msg = f"turn overshoots, power {turn_pct}% -> {max(pct_min, turn_pct - 10)}%"
                            log.info("collect: %s", self.msg)
                            turn_pct, k_turn, probe_turn = max(pct_min, turn_pct - 10), None, c["pulse_min_ms"]
                            L.update(turn_pct=turn_pct, k_turn=None)
                        elif moved > 0.004 and ms >= c["pulse_max_ms"] - 1 and moved < c.get("weak_u", 0.03) \
                                and turn_pct < c["pulse_pct_max"]:
                            # the longest pulse only nudged it (tracks slipping / stuck on the carpet):
                            # more power, instead of ever longer pulses that hardly turn
                            turn_pct = min(c["pulse_pct_max"], turn_pct + 10)
                            k_turn, probe_turn = None, c["pulse_min_ms"]
                            self.msg = f"turn too weak ({moved:.3f} in {ms:.0f} ms), power -> {turn_pct}%"
                            log.info("collect: %s", self.msg)
                        elif moved > 0.004:
                            k = moved / ms
                            k_turn = k if k_turn is None else min(5 * k_turn, max(0.2 * k_turn, 0.5 * k_turn + 0.5 * k))
                        elif ms >= c["pulse_max_ms"] - 1:
                            # longest pulse and still no turn: the tracks are stuck -> more power
                            if turn_pct < c["pulse_pct_max"]:
                                turn_pct = min(c["pulse_pct_max"], turn_pct + 10)
                                k_turn, probe_turn = None, c["pulse_min_ms"]
                            else:
                                why = self._no_turn_reason(turn_pct)
                                for k in ("turn_pct", "k_turn"):   # next run starts from the normal power again
                                    L.pop(k, None)
                                raise Failed(f"no turn at {turn_pct}%: {why}")
                        elif k_turn is not None:
                            k_turn /= 1.6   # hardly moved: longer pulse next time
                        else:
                            probe_turn = min(c["pulse_max_ms"], probe_turn * 1.6)
                    continue
                if abs(ez) > c["near_mm"]:
                    # ---- far: drive continuously, steering a little
                    fwd = max(-c["max_fwd"], min(c["max_fwd"], ez * c["fwd_gain"]))
                    # never below the creep power, which is known to move the robot: lower
                    # commands stall the tracks on carpet and it goes stop-and-go
                    floor = min(fwd_pct, c["max_fwd"])
                    if abs(fwd) < floor:
                        fwd = floor if ez > 0 else -floor
                    steer = max(-c["max_turn"], min(c["max_turn"], eu * c["turn_gain"])) * 0.5
                    if abs(fwd) == floor and t["miss"] == 0:
                        if far_prev and 0.05 < now - far_prev[0] < 1.0:
                            v = (far_prev[1] - ez) / (now - far_prev[0]) * (1 if ez > 0 else -1)
                            if v > 0:
                                far_speed = v if far_speed is None else 0.7 * far_speed + 0.3 * v
                        far_prev = (now, ez)
                    else:
                        far_prev = None
                    self.msg = f"driving, {ez:.0f} mm to go"
                    await self._drive(fwd + steer, fwd - steer)
                    last_far = (now, (fwd + steer, fwd - steer))
                    await asyncio.sleep(0.1)
                    continue
                last_far = None
                # ---- near: creep pulse, then look again
                if k_fwd is None:
                    ms = probe_fwd
                else:
                    ms = max(c["pulse_min_ms"], min(c["pulse_max_ms"], 0.8 * abs(ez) / k_fwd))
                f = fwd_pct * (1 if ez > 0 else -1)
                self.msg = f"creep pulse {ms:.0f} ms at {fwd_pct}%, {ez:.0f} mm"
                await self._pulse(f, f, ms)
                t2 = await self._look()
                if t2 is None and last_seen and k_fwd:
                    # it moved closer by about one step (count 60 %: short pulses often move less
                    # than learned, and stopping short is safer than pushing the ball away)
                    last_seen["ez"] -= 0.6 * k_fwd * ms * (1 if ez > 0 else -1)
                if t2 is not None:
                    pred = (t2["x"], t2["y"])
                    _, ez2 = self._errors(t2, c)
                    if ez2 is not None:
                        moved = (ez - ez2) * (1 if ez > 0 else -1)
                        if moved > 2:
                            k = moved / ms
                            k_fwd = k if k_fwd is None else min(5 * k_fwd, max(0.2 * k_fwd, 0.5 * k_fwd + 0.5 * k))
                        elif ms >= c["pulse_max_ms"] - 1:
                            if fwd_pct < c["pulse_pct_max"]:
                                fwd_pct = min(c["pulse_pct_max"], fwd_pct + 10)
                                k_fwd, probe_fwd = None, c["pulse_min_ms"]
                            else:
                                why = self._no_turn_reason(fwd_pct)
                                for k in ("fwd_pct", "k_fwd"):
                                    L.pop(k, None)
                                raise Failed(f"no movement at {fwd_pct}%: {why}")
                        elif k_fwd is not None:
                            k_fwd /= 1.6
                        else:
                            probe_fwd = min(c["pulse_max_ms"], probe_fwd * 1.6)
            await self._drive(0, 0)
            if self.mode == "approach":
                self.state, self.msg = "done", ("finished blind: ball hidden under the arm" if blind
                                                else "ball is on the pickup spot")
                return
            self.state = "grab"
            await self._sequence()
            self.state, self.msg = "done", "grab sequence finished"
        except asyncio.CancelledError:
            raise
        except Failed as e:
            self.state, self.msg = "failed", str(e)
            log.warning("collect failed: %s", e)
        except Exception as e:
            self.state, self.msg = "failed", f"error: {e}"
            log.exception("collect error")
        finally:
            await self._req("DRIVE 0 0")
            await self._req("PISTON 0")
            self._tr("end", msg=f"{self.state}: {self.msg}")
            self._save_trace()
            if self.state in ("done", "failed"):
                self.locked = None

    async def _grab_task(self):
        try:
            await self._sequence()
            self.state, self.msg = "done", "grab sequence finished"
        except asyncio.CancelledError:
            raise
        except Failed as e:
            self.state, self.msg = "failed", str(e)
        except Exception as e:
            self.state, self.msg = "failed", f"error: {e}"
            log.exception("grab error")
        finally:
            await self._req("PISTON 0")

    async def _sequence(self):
        seq = self.p.cfg["collect"].get("sequence", [])
        for i, step in enumerate(seq, 1):
            pre = f"step {i}/{len(seq)}: "
            if "pose" in step:
                self.msg = pre + step["pose"]
                await self.pose(step["pose"])
            elif "piston" in step:
                pct = int(step["piston"])
                self.msg = pre + ("piston out" if pct > 0 else "piston in")
                await self._hold(f"PISTON {pct}", int(step.get("ms", 1000)))
                await self._req("PISTON 0")
            elif "drive" in step:
                l, r = step["drive"]
                self.msg = pre + f"drive {l} {r}"
                await self._hold(f"DRIVE {int(l)} {int(r)}", int(step.get("ms", 300)))
                await self._req("DRIVE 0 0")
            elif "wait" in step:
                self.msg = pre + f"wait {step['wait']} ms"
                await asyncio.sleep(int(step["wait"]) / 1000)
            else:
                raise Failed(f"step {i}: unknown {step}")
