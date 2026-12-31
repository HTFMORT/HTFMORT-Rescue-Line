"""
Competition run: line following for RoboCup Junior Rescue Line 2027.

Start / stop
  - RUN button on the page (Line tab) or on the robot's screen
  - DIP switch 1: OFF -> ON starts, ON -> OFF stops. This is the rules' single
    start/stop switch: after a lack of progress put the robot on the checkpoint
    and flip it off and on again (each start begins fresh).
  - Any manual DRIVE / STOP / ESTOP from the page, STOP on the screen, or
    button A during a turn also stops it.

What it does (state shown on the page and the screen)
  follow        follows the line (linevision.py finds it in a bird's-eye map). At a
                crossing with no green square it goes straight on; at a corner it
                follows the only way out.
  intersection  green square(s) before a crossing: drives on until the crossing is
                under the robot's turning centre, then turns 90 deg to the square's
                side (TURN command, closed loop on the IMU in the STM32). Squares on
                both sides = dead end: turns 180 deg. Squares after the crossing are
                ignored (no black line beyond them).
  gap           the line ends: drives on straight (IMU heading) up to gap_mm looking
                for it again.
  search        line lost: sweeps left/right, backs up a bit, sweeps again; then gives
                up ("lost": lack of progress, restart with switch 1).
  obstacle      something taller than obst_h_mm in front (depth camera): goes round it
                (out to one side, past it, back to the line) and carries on.
  ramp          nose up / down more than ramp_deg (IMU): more / less speed.
  goal          red strip: stops on it for goal_wait_s seconds, then "finished".
  evac          silver strip = evacuation zone. evac = "try": FIRST VERSION, UNTESTED:
                victims are collected with the ball collector (needs the pickup spot and
                poses taught), brought to the green (silver victims) / red (black victim)
                corner, then it looks for the exit line. "stop": just stops there.

Every run writes pi/logs/line_<date>.csv (what it saw and did, frame by frame) and a
few pictures of the important moments in pi/logs/line_<date>/.
"""
import asyncio
import csv
import logging
import math
import os
import time

import linevision

log = logging.getLogger("line")

DEFAULTS = dict(linevision.DEFAULTS)
DEFAULTS.update({
    # driving: command % like the Drive card (the firmware makes 1..100 % -> 40..100 % real)
    "speed": 40,              # on straight line
    "steer_kp": 1.3,          # real % per degree the target is off
    "steer_kd": 0.06,         # real % per degree/s
    "pivot_deg": 55,          # target more off than this: turn on the spot towards it
    "pivot_pct": 35,          # power for that
    "turn_pct": 60,           # 90 / 180 degree turns (TURN): max power ...
    "turn_min_pct": 30,       # ... and min power
    "track_min": 40,          # = the firmware's TRACK_MIN_PCT
    "speed_mm_s": 300,        # speed at 100 % real output, for distances (learned while running)
    "drag_pct": 35,           # real output % that only just overcomes the drag: slow driving is much slower than in proportion (_mms)
    "latency_s": 0.07,        # a picture shows the floor as it was this long ago
    "coast_s": 0.08,          # after "stop" the robot rolls on about this long
    # intersections
    "cross_offset_mm": 10,    # turn when the crossing's centre is this far past the turning centre
    "marker_frames": 2,       # a square must be seen in this many frames
    "green_ignore_mm": 150,   # after a turn, squares of crossings closer than this to the turn are ignored
    # gaps / lost line
    "gap_mm": 320,
    "gap_speed": 30,
    "lost_back_mm": 100,
    "search_deg": 90,
    # goal
    "goal_stop_mm": 30,       # stop when the red strip is this far in front of the turning centre
    "goal_wait_s": 6.0,
    # obstacle
    "obst_side": "auto",      # auto | left | right
    "obst_out_mm": 200,
    "obst_pass_mm": 380,      # at least; more when the robot's length needs it (_way_round)
    "half_mm": 100,           # half the robot's width
    "obst_back_mm": 400,
    # ramps / seesaw (IMU tilt)
    "tilt_axis": "pit",       # telemetry value: pit or rol
    "tilt_sign": 1,           # +1 if it grows when the nose goes up
    "ramp_deg": 9,
    "ramp_up_speed": 65,
    "ramp_down_speed": 22,
    # evacuation zone
    "evac": "try",            # try | stop | off (silver strip ignored)
    "evac_time_s": 150,
    "evac_enter_mm": 150,
    "release": [{"pose": "shoulder_pick"}, {"pose": "claw_open"}, {"wait": 600}, {"pose": "shoulder_carry"}],
    # run
    "lights": True,           # LED strip white during the run (steady light for the camera)
    "light_rgb": [255, 255, 255],
    "light_bri": 160,
    "telem_ms": 50,
    "dip_start": True,        # DIP switch 1 starts / stops the run
    "move_min": 0,            # least command % a moving track gets (0 = firmware minimum); raised by itself when it gets stuck
    "move_min_top": 45,       # it raises move_min by itself up to here; still stuck: stop and say so (Mohamed, Dec 26, 2026)
    "corners": True,          # sharp corners (no green): drive up to the corner, then turn there with the gyro
    "corner_deg": 55,         # bends sharper than this are corners; gentler ones are steered round
    "bend_deg": 36,           # ... but a clear bend between two straight pieces is turned like a corner from here on (octagon)
    "line_map": False,        # (drove badly on the real robot on Dec 30, the simulator turned too exactly) drive along the line as a map: at every bend up to its point, then turn as much as the line does
    "map_turn_deg": 24,       # ... on the spot from this angle on, less is steered
    "path_mem": True,         # remember the line through the ~19 cm the camera can't see and steer along it there
    "own_way": True,          # line lost: don't take the line it came along, go back to where it left it and look there
    "enc_odo": True,          # way driven from the encoders of the track motors, when they count (else from the motor power)
    "cal_straight": True,     # Calibrate the camera position: refuse a line that isn't straight
    "enc_mm": 0.0859,         # ... mm of track for one count: 17 teeth x 10 mm / (11 pulses x 4 edges x 45:1)
    "enc_lag_s": 0.04,        # ... the numbers are about this old when they arrive
    "enc_half_mm": 105,       # only one encoder counts: the other track from it and the gyro. Turning, each track runs as if
                              # it were this far from the middle (tracks: 78, more because they scrub). Learned in each turn
    "floor_odo": True,        # measure the way it really drives from the camera pictures of the floor
    "near_mm": 170,           # ... aiming at the point of the remembered line this far from the turning centre
    "near_spin_deg": 24,      # ... and turning on the spot when that point is more off than this (was near_pivot_deg 35)
    "cross_learn": True,      # after each green turn, measure where the new line is and correct cross_offset_mm
    "record": True,           # record every run (camera + map) next to its log, see record.py
    "rec_fps": 8,
    "rec_max_mb": 2000,       # all recordings together; then the oldest recording goes (never a log)
    "beeps": True,            # buzzer: green turn = short high, dead end = long low, red strip = low-high
})


class Abort(Exception):
    pass


class Finished(Exception):
    pass


def wrap(a):
    return (a + 180.0) % 360.0 - 180.0


class LineRunner:
    def __init__(self, panel):
        self.p = panel
        self.state = "idle"
        self.msg = ""
        self.note = ""
        self.task = None
        self.mode = None
        self.source = None
        self.t0 = 0.0
        self.travel = 0.0
        self._odo_t = None
        self._real = (0.0, 0.0)
        self._tgt, self._act = [0, 0], [0.0, 0.0]
        self.last_cmd = (0, 0)
        self.yaw_sign = 1
        self.yaw_known = False
        self.line_yaw = None          # IMU heading of the line going into a green crossing
        self.stem_on = False          # following only the straight piece into a green crossing
        self.speed_k = None
        self.volt, self.volt_ms = None, None
        self.turn_fut = None
        self.seq = None
        self.obs = None
        self.target = None
        self.prev_alpha = None
        try:
            import record
            self.recorder = record.Recorder(self)
        except Exception as e:                                # the run never depends on it
            self.recorder = None
            log.warning("no recording: %s", e)
        self.steer_last = None
        self.last_ang = 0.0
        self.counts = {}
        self.trace = []
        self.hist = []
        self.ratios = []
        self.saved_led = None
        self.t_end = 0.0
        self._stopping = False
        self.preview = False
        self.snaps = 0
        self.run_name = None
        self.pose = (0.0, 0.0, 0.0)   # odometry: x, y (mm) and heading (deg, + = right)
        self.poses = []               # the last ones, with their time
        self.fm = linevision.FloorMotion()
        self.raw = self.want = 0.0    # way by the motor power, and what it would be without the extra power below
        self.rawh = []
        self.slip = 1.0               # real way / way by the motor power, from the floor pictures
        self.boost = self.bst = 0.0   # extra power while it drives slower than it should
        self.fm_t = 0.0
        self.enc_ok = False           # the track encoders count (at least one): they measure the way
        self.enc_on = (False, False)  # which ones: left, right
        self.enc_n, self.enc_dead, self.enc_sg = [0, 0], [0.0, 0.0], [1, 1]
        self.enc_f, self.enc_cal = 0.0, [0.0, 0.0, 0.0]       # 0: length of a count not checked yet (_enc_scale)
        self.enc_w, self.enc_bad = [0, 0], [False, False]     # counts on straight pieces; loses counts (loose contact)
        self.enc_k = 1.0              # real way / way by the encoders, from the floor pictures
        self.bend_at = (-1e9, 0)                              # where the last planned bend was turned, and how far
        self.fm_enc = (0, 0.0)        # way by the encoders when the reference picture was taken
        self.enc_q = 1.0              # speed by the encoder / by the motor power, of a track
        self.enc_gy, self.enc_alt = 1.0, 0.0          # one encoder: share of the gyro in the other track's way; what the motor power says more
        self.enc_half = {}            # half track width that fits the turns on the spot: {1: right turns, -1: left turns}
        self._enc_reset()
        self.trail, self.own_seen, self.own_n, self.back_at = [], False, 0, []
        self.wrong = []               # ... and where it drove back along it by mistake
        self.own_at = (0, 0.0)
        self.hold_spin = 0
        self._mem_reset()
        self.spin = 0                 # turning on the spot towards the remembered line: +1 right, -1 left
        self.bite = 0                 # steering with one track stopped: +1 right, -1 left

    # ------------------------------------------------------------------ public
    @property
    def c(self):
        return self.p.cfg["line"]

    def active(self):
        return self.task is not None and not self.task.done()

    def info(self):
        tel = self.p.last_tel or {}
        return {"state": self.state, "msg": self.msg, "note": self.note, "on": self.active(),
                "mode": self.mode, "source": self.source,
                "t": round((time.time() if self.active() else self.t_end) - self.t0, 1) if self.t0 else 0,
                "counts": self.counts, "travel": round(self.travel), "tilt": self._tilt(tel),
                "speed_mm_s": round((self.speed_k or self.c["speed_mm_s"] / 100) * 100),
                "yaw_sign": self.yaw_sign if self.yaw_known else None, "cmd": list(self.last_cmd),
                "preview": self.preview, "see": self._see()}

    def _see(self):
        """What the last picture showed, for the Calibration page. None: the line isn't being looked at."""
        v = self.p.vision
        s = v.snapshot() if v and self.preview and not self.active() else None
        o = (s or {}).get("line")
        if not o or not o.get("ok"):
            return None
        return {"line": bool(o.get("line")), "green": len(o.get("markers") or []), "red": bool(o.get("red")), "silver": bool(o.get("silver"))}

    def hud(self):
        return f"{self.state.upper()}  {self.msg}"

    async def start(self, source="page", mode="line"):
        if self.active():
            return False, "already running"
        if not self.p.vision:
            return False, "no camera"
        if time.time() - self.p.last_tel_time > 1.5:
            return False, "no data from the STM32 (is it running and connected to the Pi?)"
        if self.p.collector.active():
            await self.p.collector.abort("line run started")
        self.mode, self.source = mode, source
        self.state, self.msg, self.note = "starting", "", ""
        self._stopping = False
        self.task = asyncio.ensure_future(self._run(mode))
        return True, ""

    async def stop(self, why="stopped"):
        """Stop the run. A second stop while the first is still cleaning up just waits
        (cancelling twice would cut the clean-up short: lights, telemetry rate...)."""
        if not self.active():
            return False
        first = not self._stopping
        if first:
            self._stopping = True
            self.task.cancel()
        await asyncio.wait({self.task})
        if first:
            self.state, self.msg = "stopped", why
            log.info("line run: %s", why)
        return True

    def on_event(self, d):
        if "turn" in d and self.turn_fut is not None and not self.turn_fut.done():
            self.turn_fut.set_result(d)

    def set_preview(self, on):
        self.preview = bool(on)
        v = self.p.vision
        if v and not self.active():
            v.line.set_cfg(self.c)
            v.mode = "line" if on else "balls"

    # ------------------------------------------------------------------ run
    async def _run(self, mode):
        self.t0 = time.time()
        self.travel = 0.0
        self.hist = []
        self._floor_reset()
        self.slip, self.slip_s, self.boost, self.fm_t = 1.0, 1.0, 0.0, 0.0
        self.enc_dead, self.enc_w, self.enc_bad = [0.0, 0.0], [0, 0], [False, False]
        self._enc_reset()
        self._odo_t = None
        self.pose, self.poses = (0.0, 0.0, 0.0), []            # the heading comes from the IMU at the first _odo()
        self._real = (0.0, 0.0)
        self._tgt, self._act = [0, 0], [0.0, 0.0]
        self.counts = {"markers": 0, "corners": 0, "turns": 0, "gaps": 0, "lost": 0, "obstacles": 0}
        self.trace = []
        self.snaps = 0
        self.run_name = time.strftime("line_%Y%m%d_%H%M%S")
        self.prev_alpha = None
        self._mem_reset()
        self.trail, self.own_seen, self.own_n, self.back_at = [], False, 0, []
        self.wrong, self.hold_spin = [], 0
        self.turn_tr = -1e9                                    # where it last turned on the spot
        self.bend_tr = (-1e9, 0)                               # where it last turned at a 45 deg bend, and which way
        self.seen_ahead = None                                 # heading of a line seen ahead just before a corner turn
        self.spin = 0
        self.bite, self.feats, self.ratios, self.obst_h = 0, [], [], []
        self.mk, self.red, self.sil, self.obst_n = [], [], [], 0
        self.green_seen_tr = -1e9
        self.green_ignore_until = -1e9
        self.corner_ignore_until = -1e9
        self.silver_block_until = -1e9
        self.obst_tr = -1e9
        self.line_yaw, self.stem_on = None, False
        ys = (self.p.cfg.get("imu") or {}).get("yaw_sign")
        if not self.yaw_known and ys in (1, -1):
            self.yaw_sign, self.yaw_known = ys, True       # which way the IMU counts, saved from an earlier turn
        if self.speed_k is None:
            self.speed_k = float(self.c["speed_mm_s"]) / 100
        try:
            await self._prepare()
            if self.recorder:
                self.recorder.start()
            if mode == "evac":
                await self._evac()
            await self._follow()
        except asyncio.CancelledError:
            raise
        except Finished:
            log.info("line run: %s", self.msg)
        except Abort as e:
            self.state, self.msg = "stopped", str(e)
            log.info("line run: %s", e)
        except Exception as e:
            self.state, self.msg = "error", f"error: {e}"
            log.exception("line run failed")
        finally:
            if self.recorder:
                self.recorder.stop()
            await self._cleanup()

    async def _prepare(self):
        c = self.c
        self.state, self.msg = "starting", "arming"
        tel = self.p.last_tel or {}
        if not all(tel.get("rl", [0, 0])):
            await self._req("ARM 1")
        end = time.time() + 4.0
        while time.time() < end:
            tel = self.p.last_tel or {}
            if tel.get("rl", [0, 0])[0] and tel.get("yb"):
                break
            await asyncio.sleep(0.1)
        else:
            raise Abort(self.p.collector._motor_problem() or "the motor driver does not answer")
        await self._req(f"TELEM {int(c['telem_ms'])}")
        if c.get("lights"):
            self.saved_led = dict(tel.get("led") or {})
            r, g, b = (int(x) for x in c.get("light_rgb", [255, 255, 255]))
            await self._req(f"LED {r} {g} {b}")
            await self._req("LEDMODE solid")
            await self._req(f"LEDBRI {int(c.get('light_bri', 160))}")
        poses = self.p.cfg.get("poses", {})
        notes = []
        if poses.get("arm_line", {}).get("taught"):
            self.msg = "arm to its line-following position"
            await self.p.collector.pose("arm_line", wait=True)
        else:
            notes.append("arm pose for line following not saved: arm left as it is")
        if poses.get("cam_line", {}).get("taught"):
            self.msg = "camera tilt"
            await self.p.collector.pose("cam_line", wait=True)
        else:
            notes.append("camera tilt for line following not saved: using it as it is")
        if notes:
            self.note = "; ".join(notes) + " (Line tab, Camera & arm)"
        v = self.p.vision
        v.line.set_cfg(c)
        v.line.reset_track(0)
        v.line.learn_self(6)
        v.mode = "line"
        await asyncio.sleep(0.4)
        self.msg = ""

    async def _cleanup(self):
        try:
            await self.p.link.request("DRIVE 0 0", retries=1)
            if self.turn_fut is not None:
                await self.p.link.request("STOP", retries=1)
            await self.p.link.request("TELEM 200", retries=1)
            if self.saved_led is not None:
                led = self.saved_led
                col = str(led.get("c", "ffffff"))
                try:
                    r, g, b = int(col[0:2], 16), int(col[2:4], 16), int(col[4:6], 16)
                    await self.p.link.request(f"LED {r} {g} {b}", retries=0)
                except ValueError:
                    pass
                await self.p.link.request(f"LEDMODE {led.get('m', 'off')}", retries=0)
                if "b" in led:
                    await self.p.link.request(f"LEDBRI {int(led['b'])}", retries=0)
                self.saved_led = None
        except Exception as e:
            log.warning("line cleanup: %s", e)
        self.t_end = time.time()
        self._real = (0.0, 0.0)
        self._tgt, self._act = [0, 0], [0.0, 0.0]
        self.last_cmd = (0, 0)
        if self.p.vision:
            self.p.vision.mode = "line" if self.preview else "balls"
        self._save_trace()

    # ------------------------------------------------------------------ helpers
    async def _req(self, cmd):
        ok, data = await self.p.link.request(cmd, retries=1)
        return ok, data

    def _tm(self):
        return float(self.c.get("track_min", 40))

    def _shaped(self, cmd):
        """Command % -> real output % (firmware TRACK_MIN shaping)."""
        if abs(cmd) < 0.5:
            return 0.0
        tm = self._tm()
        return math.copysign(tm + abs(cmd) * (100 - tm) / 100, cmd)

    def _cmd(self, real):
        """Real output % -> command %."""
        tm = self._tm()
        a = abs(real)
        if a < tm * 0.5:
            return 0
        if a <= tm + 0.6:
            return int(math.copysign(1, real))
        return int(math.copysign(min(100, round((a - tm) / (1 - tm / 100))), real))

    def _odo(self):
        """Distance driven (mm), from the commands: the firmware ramps each track's
        command at 400 %/s, then shapes it (TRACK_MIN)."""
        now = time.time()
        if self._odo_t is None:
            yaw = self._yaw()                                 # the first pose of a run must already have the real
            if yaw is not None:                               # heading, or the line remembered from it is twisted
                self.pose = self.pose[:2] + (yaw * self.yaw_sign,)
        else:
            dt = min(0.3, now - self._odo_t)
            step = 400.0 * dt
            for i in (0, 1):
                d = self._tgt[i] - self._act[i]
                self._act[i] = self._tgt[i] if abs(d) <= step else self._act[i] + math.copysign(step, d)
            self._real = (self._shaped(self._act[0]), self._shaped(self._act[1]))
            raw = self._encoders(now, dt)
            if raw is None:
                raw = self._v_power() * dt
            self.raw += raw
            k = self.speed_k or 0
            wl, wr = (a - math.copysign(min(abs(a), self.bst), a) if a > 0 else a for a in self._act)
            self.want += k * (self._flow(self._shaped(wl)) + self._flow(self._shaped(wr))) / 2 * dt
            ds = raw * self.slip
            self.travel += ds
            x, y, h = self.pose
            yaw = self._yaw()
            if yaw is not None:
                h = yaw * self.yaw_sign
            a = math.radians(h)
            self.pose = (x + ds * math.sin(a), y + ds * math.cos(a), h)
        self._odo_t = now
        self._trail_add()
        self.poses.append((now,) + self.pose)
        if len(self.poses) > 120:
            del self.poses[:20]
        self.hist.append((now, self.travel))
        self.rawh.append((now, self.raw, self.want, self.enc_alt))
        if len(self.hist) > 120:
            del self.hist[:20], self.rawh[:20]

    # ---- encoders of the track motors
    def _enc_reset(self):
        """Count from the next telemetry on (start of a run, after a turn on the spot)."""
        self.enc, self.enc_seen, self.enc_yaw = None, 0, None
        self.enc_sum = self.enc_pos = self.enc_v = 0.0        # way: counted, reckoned for right now; speed
        self.enc_mod = [0.0, 0.0]                             # way of each track by its motor power
        self.enc_h, self.enc_try = [], [0.0, 0.0, 0.0]
        self.enc_go = False                                   # counting since then? Before that it stands
        self.enc_no = getattr(self, "enc_no", 0) + 1

    def _encoders(self, now, dt):
        """Way of the robot's middle since the last call (mm) from the two track encoders, or None while they don't
        count (cable off, or the Yahboom set to a motor without encoder). Their numbers come 20 times a second and a
        bit late: between them it goes by the motor power, as much faster or slower as the encoders showed. Only one
        of them counts: the other track from this one and the gyro (_enc_other)."""
        tel = self._tel()
        e, ms = tel.get("enc"), tel.get("ms")
        if not self.c.get("enc_odo", True) or not e or ms is None:
            self.enc_ok = False
            return None
        ch = (getattr(self.p, "info", None) or {}).get("ch") or {}
        raw = (int(e[int(ch.get("left", 1)) - 1]), int(e[int(ch.get("right", 2)) - 1]))
        m = [self.speed_k * self._flow(r) * dt for r in self._real]
        for i in (0, 1):
            self.enc_mod[i] += m[i]
            if abs(self._act[i]) >= 0.5:
                self.enc_sg[i] = 1 if self._act[i] > 0 else -1
        ds = sum(m) / 2 * self.enc_q
        if self.enc_ok and not self.enc_go:
            ds = 0.0                                          # still standing: it takes 0.2 to 0.5 s until the tracks roll
        self.enc_pos += ds
        self.enc_h.append((now, self.enc_pos, self.enc_mod[0], self.enc_mod[1], self.want))
        del self.enc_h[:-40]
        if self.enc is None or ms < self.enc[2]:              # (also: the STM32 started again)
            h = self.enc_h[-1]
            self._enc_reset()
            self.enc, self.enc_seen, self.enc_at = raw + (ms,), ms, (now, 0.0, 0.0, 0.0, h[4])
            self.enc_yaw = self._yaw()
        elif ms != self.enc_seen:
            self.enc_seen = ms
            # only the lower 16 bits: both halves of the number are read one after the other and may not fit together
            d = [((a - b + 32768) & 0xFFFF) - 32768 for a, b in zip(raw, self.enc)]
            dt = (ms - self.enc[2]) / 1000
            if any(d) or dt > 0.16:                           # (the STM32 may send faster than it reads them)
                self.enc_go = self.enc_go or max(map(abs, d)) >= 8
                self.enc = raw + (ms,)
                t = now - float(self.c["enc_lag_s"])          # when these numbers were true
                at = next((h for h in reversed(self.enc_h) if h[0] <= t), self.enc_h[0])
                mod, want = [at[2 + i] - self.enc_at[2 + i] for i in (0, 1)], at[4] - self.enc_at[4]
                self.enc_at = at
                y0, self.enc_yaw = self.enc_yaw, self._yaw()
                rot = None if y0 is None or self.enc_yaw is None or not self.yaw_known else wrap(self.enc_yaw - y0) * self.yaw_sign
                k = float(self.c["enc_mm"]) * (self.enc_f or 1.0) * self.enc_k
                if max(map(abs, d)) * k > (700 if self.enc_f else 2800) * dt + 5:      # faster than the motors turn: a bad reading
                    mm = [x * self.enc_q for x in mod]
                else:
                    self._enc_check(d, dt)
                    self._enc_pair(d, k)
                    mm = [x * k * (1 if n > 0 else -1) for x, n in zip(d, self.enc_n)]
                    real = sum(mod) / 2 * self.slip           # (what the floor pictures say about it)
                    if not self.enc_f and any(self.enc_on) and min(self._tgt) > 0 and real > 1 and max(mm) > 0.1 * real:
                        self.enc_cal = [x + y for x, y in zip(self.enc_cal, (mm[0], mm[1], real))]
                    one = [i for i in (0, 1) if self.enc_on[i]]
                    if len(one) == 1:
                        i = one[0]
                        self._enc_ratio(mm[i], mod[i], dt)
                        mm[1 - i] = self._enc_other(i, mm[i], mod[1 - i], rot, dt)
                    else:
                        self._enc_ratio(sum(mm) / 2, sum(mod) / 2, dt)
                way = sum(mm) / 2
                self.enc_sum += way
                self.enc_v += min(1.0, dt / 0.12) * (way / dt - self.enc_v)
                err = self.enc_sum - at[1]
                fix = err if abs(err) > 25 else 0.35 * err    # softly: the remembered line hangs on it
                self.enc_pos += fix
                ds += fix
                self.enc_h = [(h[0], h[1] + fix) + h[2:] for h in self.enc_h]
                self.enc_at = (at[0], at[1] + fix) + at[2:]
                self.enc_try = [x + y for x, y in zip(self.enc_try, (dt, want, way))]
                t, w, d = self.enc_try
                if t >= 0.1:
                    if self.enc_ok and w > 3 and min(self._tgt) >= 0:
                        self._boost(d / w, t, 60)
                    self.enc_try = [0.0, 0.0, 0.0]
                if not self.enc_f and self.enc_cal[2] >= 150:
                    self._enc_scale()
        return ds if self.enc_ok else None

    def _enc_half(self):
        v = list(self.enc_half.values())
        return sum(v) / len(v) if v else float(self.c.get("enc_half_mm", 110))

    def _enc_other(self, i, mm, mod, rot, dt):
        """Way of the track without an encoder (mm). i = the one that counts, it drove mm; the robot turned by rot deg
        (+ = right). Straight on both go equally far, in a right turn the right one less. It never runs against its motor
        or much faster than its power. Turned faster than its motors can (by hand, a bump), it doesn't count as driven."""
        p = mod * self.enc_q
        if rot is None or abs(rot) > (60 + 0.8 * abs(self._real[0] - self._real[1])) * dt + 2:
            return p                                          # no gyro, or something else turns the robot: from the motor power
        w = mm + (2 if i else -2) * self._enc_half() * math.radians(rot)
        top, slack = 1.6 * max(abs(mod), abs(p)), 60 * dt
        w = min(top + slack, max(-slack, w)) if mod >= 0 else max(-top - slack, min(slack, w))
        self.enc_alt += (p - w) / 2
        return w + (1 - self.enc_gy) * (p - w)

    def _enc_turned(self, e0, y0):
        """After a turn on the spot: how far did the track run for the angle? That gives enc_half."""
        tel, y1 = self._tel(), self._yaw()
        e, one = tel.get("enc"), [i for i in (0, 1) if self.enc_on[i]]
        if not self.enc_ok or not one or not e or not e0 or None in (y0, y1) or not self.yaw_known:
            return
        rot = wrap(y1 - y0) * self.yaw_sign
        if not 30 <= abs(rot) <= 150:
            return
        ch = (getattr(self.p, "info", None) or {}).get("ch") or {}
        ch = [int(ch.get("left", 1)) - 1, int(ch.get("right", 2)) - 1]
        n = sum(abs(((int(e[ch[i]]) - int(e0[ch[i]]) + 32768) & 0xFFFF) - 32768) for i in one) / len(one)
        h = n * float(self.c["enc_mm"]) * self.enc_f * self.enc_k / math.radians(abs(rot))
        ok, d = 70 <= h <= 220, 1 if rot > 0 else -1
        if ok:
            self.enc_half[d] = h if d not in self.enc_half else self.enc_half[d] + 0.3 * (h - self.enc_half[d])
        self._tr("enc_half", msg=f"turned {rot:+.0f} deg, the track ran {h * math.radians(abs(rot)):.0f} mm: {h:.0f} mm from the middle"
                 + (f", now {self._enc_half():.0f}" if ok else ", not believed"))

    def _enc_ratio(self, mm, mod, dt):
        """How much faster or slower than its motor power says."""
        if abs(mod) > 1.5:
            self.enc_q += min(1.0, dt / 0.2) * (max(0.0, min(2.5 if self.enc_f else 9.0, mm / mod)) - self.enc_q)

    def _enc_pair(self, d, k):
        """Straight on, both tracks go equally far. One that counts much less than the other has a loose contact: not
        used any more in this run."""
        if not all(self.enc_on) or min(self._tgt) <= 0 or abs(self._real[0] - self._real[1]) > 8:
            return
        w = self.enc_w = [a + abs(b) for a, b in zip(self.enc_w, d)]
        if max(w) * k >= 100:
            self.enc_w = [0, 0]
            if min(w) < 0.6 * max(w):
                i = w.index(min(w))
                self.enc_bad[i] = True
                self._tr("encoders", msg=f"the {'right' if i else 'left'} track encoder counts only {100 * w[i] / w[1 - i]:.0f} % of the other one: loose contact? Not used")
                self._enc_check([0, 0], 0.0)

    def _enc_scale(self):
        """Is a count as long as enc_mm says? Checked once, over the first 15 cm, against the motor power and the floor
        pictures. Those are at most a third off; a board that counts otherwise gives twice or half as much. The
        encoders measure the way only after this."""
        q = max(self.enc_cal[:2]) / self.enc_cal[2]           # (one of them may lose counts)
        self.enc_f = 1.0 if 0.6 <= q <= 1.65 else 2.0 ** max(-3, min(3, round(-math.log2(q))))
        self.enc_q *= self.enc_f
        self._enc_reset()
        self._enc_use()
        self._tr("encoders", msg=f"one count is {float(self.c['enc_mm']) * self.enc_f:.3f} mm ({q * self.enc_f:.2f} x the way by the motor "
                 "power): the encoders measure the way from here on")

    def _enc_use(self):
        ok = any(self.enc_on) and self.enc_f > 0
        if ok != self.enc_ok:
            self.enc_ok = ok
            self.slip = self.slip_s = 1.0
            self._floor_reset()

    def _enc_check(self, d, dt):
        """Which encoders count, and which way? (5 mm are enough to know.) One that stays at 0 while the other one counts
        and its track gets power: a loose cable. Both at 0 with full power for more than a second: then the motor power
        reckons the way as before, or a blind stretch would never end."""
        was = self.enc_on
        for i in (0, 1):
            self.enc_n[i] = max(-1000, min(1000, self.enc_n[i] + d[i] * self.enc_sg[i]))
            r = [abs(x) for x in self._real]
            if d[i]:
                self.enc_dead[i] = 0.0
            elif self._real[0] * self._real[1] > 0 and (r[i] >= 41 if d[1 - i] else min(r) >= 47):
                self.enc_dead[i] += dt
            if self.enc_dead[i] > (0.7 if d[1 - i] else 1.2):
                self.enc_n[i] = 0
        self.enc_on = tuple(abs(n) >= 60 and not b for n, b in zip(self.enc_n, self.enc_bad))
        if self.enc_on != was:
            self._enc_use()
            a, b = self.enc_on
            self._tr("encoders", msg="both track encoders count" if a and b else
                     "no track encoder counts: way driven from the motor power" if not a and not b else
                     f"only the {'left' if a else 'right'} track encoder counts: the other track from it and the gyro")

    def _boost(self, e, dt, gain):
        """e = real speed / wanted speed. Slower than it should: more power, faster: less. Never above the limit
        for "least power that moves it" (_drive)."""
        e = max(0.0, min(1.5, e))
        self.boost = max(0.0, min(30.0, self.boost + (gain * (0.85 - e) if e < 0.85 else gain * (1.1 - e) if e > 1.1 else 0)
                                  * min(0.1, dt)))

    def _floor_reset(self):
        """The next floor picture is the new reference (start of a run, after a turn on the spot)."""
        self.fm.key = None
        self.rawh, self.bst = [], 0.0

    def _floor_motion(self, obs):
        """Correct the way driven with what the floor in the pictures shows. Drives it slower than its power
        says, or not at all (standing after a turn), it gets a little more power until it does."""
        c, y = self.c, self._yaw()
        lv = self.p.vision.line
        f = next((f for f in reversed(getattr(lv, "floors", ())) if f[0] == obs.get("seq")), None)
        if not c.get("floor_odo", True) or f is None or y is None or not self.yaw_known or not self.rawh:
            return
        if self.state not in ("follow", "corner", "intersection", "gap"):
            self.fm.key, self.slip = None, self.slip_s        # past an obstacle or a wall: that isn't floor
            return
        t = obs["t"] - float(c.get("latency_s", 0.07))
        h = next((p[3] for p in reversed(self.poses) if p[0] <= t), None)
        r = next((r for r in reversed(self.rawh) if r[0] <= t), None)
        if h is None or r is None or lv.geo is None:
            return
        now = self._travel_at(obs["t"])
        if self.fm.key is not None:
            t0, h0, raw0, want0, tr0, alt0 = self.fm_ref
            guess, rot = r[1] - raw0, wrap(h - h0)
            d = self.fm.match(lv.geo, f[1], f[2], rot, guess) if abs(rot) < 12 and guess < 90 else None
            far = d is not None and abs(d - guess * self.slip_s) > (14 if self.enc_ok else 5) + 0.35 * abs(guess)
            if d is not None and (far and not self.fm.sure or guess < 1 and abs(rot) > 1):
                d = None                                      # far from what's expected: only when the floor shows it clearly
            if d is not None and far and self.enc_ok:
                g = self.enc_sum - self.fm_enc[1] if self.fm_enc[0] == self.enc_no else None
                if g is None or abs(d - g) <= 14 + 0.35 * abs(g):
                    d = None                                  # only reckoned ahead between two readings: the encoders put that
                    #                                           right themselves (Dec 30, 2026: both did it, 2 to 5 cm too much)
            if d is not None and self.enc_ok and not far:
                # the encoders are right: from the pictures only how many mm a count is, on straight pieces
                self.fm_t = time.time()
                alt = r[3] - alt0                             # only one encoder: which one is right about the other track?
                if self.fm.sure and guess >= 15 and abs(alt) > 3:
                    self.enc_gy = max(0.0, min(1.0, self.enc_gy - 0.08 * max(-1.0, min(1.0, (d - guess) / alt))))
                elif self.fm.sure and guess >= 15 and abs(rot) < 2:       # one picture alone is 20 % off: small steps
                    # (never far: on Dec 30, 2026 it crept from 1.02 to 0.80 in one evening, while the same piece of the
                    # mat still gave the same number of counts. The pictures see too little way under the LED light)
                    self.enc_k = max(0.97, min(1.03, self.enc_k * (1 + max(-0.005, min(0.005, 0.05 * (d / guess - 1))))))
            elif d is not None:
                fix = max(-40.0, min(40.0, tr0 + d - now))
                if self.enc_ok and abs(guess) < 2:
                    self.enc_n = [0, 0]                       # they stand still, but the robot surely moves: they don't count
                    self._enc_check([0, 0], 0.0)
                a = math.radians(self.pose[2])
                self.travel += fix
                self.pose = (self.pose[0] + fix * math.sin(a), self.pose[1] + fix * math.cos(a), self.pose[2])
                self.hist = [(q, tr + fix if q >= t - 0.02 else tr) for q, tr in self.hist]
                self.poses = [(q[0], q[1] + fix * math.sin(a), q[2] + fix * math.cos(a), q[3]) if q[0] >= t - 0.02 else q
                              for q in self.poses]
                self.fm_t = time.time()
                if guess > 5:
                    k = max(0.0, min(1.8, d / guess))
                    if not self.enc_ok:
                        self.slip += 0.35 * (k - self.slip)
                    if k > 0.3 and not self.enc_ok:           # (standing still says nothing about later)
                        self.slip_s += 0.06 * (k - self.slip_s)
                w, dt = r[2] - want0, t - t0
                if w > 5 and dt > 0.05 and min(self._tgt) >= 0 and not self.enc_ok:
                    self._boost(d / w, obs["t"] - self.fm_last, 25)
            self.fm_last = obs["t"]
            if d is not None and abs(d) < 24 and abs(rot) < 6:
                return                                        # the same reference on: small errors don't add up
            if d is None and time.time() - self.fm_t > 1.0:
                self.slip += 0.1 * (self.slip_s - self.slip)  # nothing to see for a while: as it was on average
        self.fm.key = (f[1], f[2])
        self.fm_last = obs["t"]
        self.fm_ref = (t, h, r[1], r[2], self._travel_at(obs["t"]), r[3])
        self.fm_enc = (self.enc_no, self.enc_sum)

    def _travel_at(self, t):
        """Travel (mm) at time t: things seen in a picture are where they were when it was taken."""
        t -= float(self.c.get("latency_s", 0.07))
        for ht, tr in reversed(self.hist):
            if ht <= t:
                return tr
        return self.hist[0][1] if self.hist else self.travel

    # ---- the remembered line
    def _mem_reset(self):
        self.mem, self.mem_on, self.mem_side, self.mem_tr = [], False, 0, 0.0
        self.way, self.way_tr, self.way_ext = [], 0.0, False

    def _mem_on(self, obs):
        """Only where it helps: the aiming point of the camera alone would be farther away than near_mm."""
        return bool(self.c.get("path_mem", True)) and self.yaw_known and self._yaw() is not None and \
            obs["y_near"] + float(self.c["look_mm"]) > float(self.c["near_mm"]) + 20

    def _mem_update(self, obs):
        """Keep the middle of the line, as seen now, in odometry coordinates. The part that has left the
        picture at the bottom stays remembered until the robot has driven along it. False: what is in view
        isn't the line it was on."""
        if not obs.get("entry") or not obs.get("path") or not self._mem_on(obs):
            return True
        if obs.get("leaves") is None and self.mem_side and obs["path"][-1][1] < obs["y_near"] + 45 and \
                self.travel - self.mem_tr < 120:
            return True                                       # its last bit at the bottom: what is remembered is more
        t = obs["t"] - float(self.c.get("latency_s", 0.07))
        px, py, h = next((p[1:] for p in reversed(self.poses) if p[0] <= t), self.poses[0][1:] if self.poses else self.pose)
        ca, sa = math.cos(math.radians(h)), math.sin(math.radians(h))

        def world(x, y):
            return (px + x * ca + y * sa, py - x * sa + y * ca)
        new = [world(x, y) for x, y in obs["path"]]
        old = None
        if self.mem:
            ds = [math.hypot(x - new[0][0], y - new[0][1]) for x, y in self.mem]
            k = min(range(len(ds)), key=ds.__getitem__)
            if ds[k] < 45 and not (self.mem_on and obs.get("solid", 1) < 0.5):
                # keep all that lies behind the first point in view, however little the robot moved since the
                # last picture: dropping the newest one each time tears a hole when it drives slowly
                (x0, y0), (x1, y1) = new[0], new[min(2, len(new) - 1)]
                old = [p for p, d in zip(self.mem[:k + 1], ds)
                       if d > 3 and (d > 45 or (p[0] - x0) * (x1 - x0) + (p[1] - y0) * (y1 - y0) <= 0)]
            elif self.mem_on and self.travel - self.mem_tr < 450:
                # somewhere else than the line that left the picture sideways: goes on from its end, or is
                # it something different (print on the floor, another part of the course)?
                (x0, y0), (x1, y1) = self.mem[max(0, len(self.mem) - 5)], self.mem[-1]
                a = math.degrees(math.atan2(x1 - x0, y1 - y0))
                b = math.degrees(math.atan2(new[0][0] - x1, new[0][1] - y1))
                # (how far beside it, against the side it left on: print beside the track, "Checkpoint")
                beside = ((new[0][0] - x1) * math.cos(math.radians(a)) - (new[0][1] - y1) * math.sin(math.radians(a))) * self.mem_side
                # a line that goes off to the other side than the one it was on: only when it starts right there (the
                # dashed line beside the last corner of the octagon, Dec 30, 2026, 22:31). Only right after a planned bend
                # to the same side: elsewhere it is mostly the line itself (a curve the other way)
                other = self._after_bend(self.mem_side) and obs.get("leaves") == {-1: "right", 1: "left"}.get(self.mem_side)
                if ds[-1] > 130 or beside < (-10 if other else -35) or not -25 <= wrap(b - a) * (self.mem_side or 1) <= (75 if self.mem_side else 25) or obs.get("solid", 1) < 0.5:
                    return False
                old = list(self.mem)
        if old is None:
            # nothing remembered before it: carry the first straight piece in view on down to the robot
            x0, y0 = obs["path"][0]
            b = x0 / max(1.0, y0)                             # (too little of it: straight from the robot to it)
            q = [p for p in obs["path"] if math.hypot(p[0] - x0, p[1] - y0) <= 60]
            if len(q) >= 4 and q[-1][1] - y0 >= 30:
                b2 = (q[-1][0] - x0) / (q[-1][1] - y0)
                # (found again close to a sharp corner, that piece leads away sideways, back where it came
                # from: then straight to the line in view)
                b = b2 if abs(b2) < 0.85 and abs(x0 - b2 * y0) < abs(x0) + 80 else b
            n = max(1, int(y0 / 15))
            old = [world(x0 - b * (y0 - y0 * i / n), y0 * i / n) for i in range(n)]
        self.mem = (old + new)[-160:]
        self.mem_on = obs.get("leaves") is not None           # it goes on outside the picture ...
        self.mem_side = {"left": -1, "right": 1}.get(obs.get("leaves"), 0)       # ... on this side
        self.mem_tr = self.travel
        return True

    # ---- the line as a map: one way of driving for every bend
    @staticmethod
    def _way_simple(P, tol=5.0):
        """The same polyline without the points that don't matter."""
        if len(P) < 3:
            return list(P)
        return [P[i] for i in linevision._dp(linevision.np.array(P, linevision.np.float32), tol)]

    @staticmethod
    def _way_at(W, q, beyond=0.0):
        """Nearest place on polyline W to point q: (mm beside it, arc length, segment, point). The last piece goes on for `beyond` mm."""
        best, s = (1e9, 0.0, 0, q), 0.0
        for i, ((x0, y0), (x1, y1)) in enumerate(zip(W[:-1], W[1:])):
            n = math.hypot(x1 - x0, y1 - y0)
            if n < 1e-6:
                continue
            ux, uy = (x1 - x0) / n, (y1 - y0) / n
            k = max(0.0, min(n + (beyond if i == len(W) - 2 else 0.0), (q[0] - x0) * ux + (q[1] - y0) * uy))
            c = (x0 + k * ux, y0 + k * uy)
            d = math.hypot(q[0] - c[0], q[1] - c[1])
            if d < best[0]:
                best = (d, s + k, i, c)
            s += n
        return best

    def _way_update(self, obs):
        """Take the line in view into the map (self.way: its bend points in odometry coordinates, the first piece is
        the one the robot is on). What has left the picture at the bottom or sideways stays as it was seen last."""
        r = obs.get("route")
        if not self.c.get("line_map", True) or not self.yaw_known or self._yaw() is None:
            return
        if not obs.get("entry"):
            return
        if not r or len(r["pts"]) < 2 or any(b["cont"] is True or b.get("branch") for b in r["bends"]):
            V = self._way_simple([tuple(q) for q in obs.get("path") or []], 6.0)      # a crossing: the way straight on
        else:
            V = [tuple(q) for q in r["pts"]]
            for b in r["bends"]:                              # the exact point where the two pieces meet
                a = (b["x"], b["y"])
                near = [i for i in range(1, len(V) - 1) if math.hypot(V[i][0] - a[0], V[i][1] - a[1]) < 40]
                if near:
                    V[near[0]:near[-1] + 1] = [a]
        if len(V) > 2 and math.hypot(V[-1][0] - V[-2][0], V[-1][1] - V[-2][1]) < 25:
            V.pop()                                           # a hook at the edge of the picture
        if not V:
            return
        N, _ = self._world(obs, V)
        W = self.way[:-1] if self.way_ext else self.way       # only what was really seen
        tr, self.way_tr = self.way_tr, self.travel
        if len(self.way) >= 2:
            (x0, y0), (x1, y1) = self.way[-2:] if not self.way_ext or len(W) < 2 else W[-2:]
            hd = math.atan2(x1 - x0, y1 - y0)                 # the way the map ends
            d, s, i, c = self._way_at(W, N[0]) if len(W) >= 2 else (1e9, 0.0, 0, N[0])
            full = self._way_at(W, W[-1])[1] if len(W) >= 2 else 0.0
            if d > 25 and s > full - 60:
                # the piece in view begins behind the end of the map: in between lies the part right in front of the
                # robot that the camera can't see. Straight there, or with a bend where the two pieces meet
                if len(W) > 2 and self._way_left()[0] > 5:
                    self.way_tr = tr                          # a bend comes first: turn there, then look on (a half square:
                    return False                              # the line behind it lies straight ahead, but isn't next)
                e = W[-1]
                gap = math.hypot(N[0][0] - e[0], N[0][1] - e[1])
                off = wrap(math.degrees(math.atan2(N[0][0] - e[0], N[0][1] - e[1]) - hd))
                X = self._way_meet(e, hd, N)
                if gap < obs["y_near"] + 40 and (abs(off) <= (110 if X or gap < 150 and obs.get("solid", 1) >= 0.9 else 70) or gap < 40) and (gap < 40 or obs.get("solid", 1) >= (0.7 if abs(off) <= 12 else 0.85)):
                    self._way_set(W + ([X] if X else []) + N)
                    return
            elif d <= 25 or (d <= 60 and s > 20):
                keep, a = W[:i + 1] + [c], s
                if i == 0 and len(N) > 1:
                    # the straight piece it is on, seen over a good length now: the part below the picture lies on the
                    # same straight line (its old start may be a few cm wrong, that would turn the whole piece)
                    (u0, v0), (u1, v1) = N[:2]
                    m = math.hypot(u1 - u0, v1 - v0)
                    if m >= 100 and abs(wrap(math.degrees(math.atan2(u1 - u0, v1 - v0) - math.atan2(W[1][0] - W[0][0], W[1][1] - W[0][1])))) < 20:
                        m = math.hypot(W[0][0] - u0, W[0][1] - v0) / m
                        keep = [(u0 - (u1 - u0) * m, v0 - (v1 - v0) * m), N[0]]
                for j in range(i + 1, len(W) - 1):            # a bend point right at the lower edge of the picture was
                    a += math.hypot(W[j][0] - keep[-1][0], W[j][1] - keep[-1][1])      # measured better a moment ago
                    if a - s > 80 or d > 25:
                        a = s
                        break
                    keep.append(W[j])
                else:
                    a = s if len(keep) == i + 2 else a
                M, (d, se, k, _) = N, self._way_at(W, N[-1])
                if d < 40 and full - se > -30 and se > s - 1:
                    # nothing new at its far end: a bend and the piece behind it were measured better when more of them was
                    # in view. The last 6 cm of the new picture don't count then
                    M, r = [N[0]], sum(math.hypot(b[0] - a_[0], b[1] - a_[1]) for a_, b in zip(N[:-1], N[1:])) - 60
                    for q0, q1 in zip(N[:-1], N[1:]):
                        m = math.hypot(q1[0] - q0[0], q1[1] - q0[1])
                        if r <= 0:
                            break
                        M.append(q1 if m <= r else (q0[0] + (q1[0] - q0[0]) * r / m, q0[1] + (q1[1] - q0[1]) * r / m))
                        r -= m
                N = M
                tail, at = [], a
                for q in N:
                    dq, sq = self._way_at(W, q)[:2]
                    if len(keep) == i + 2 or sq > a + 25 or dq > 40:
                        tail.append(q)
                        at = max(at, sq)
                d, se = self._way_at(W, N[-1])[:2]
                if d < 40 and se > s - 1 or not tail:         # the map goes on farther than this picture
                    r = 0.0
                    for q0, q1 in zip(W[:-1], W[1:]):
                        r += math.hypot(q1[0] - q0[0], q1[1] - q0[1])
                        if r > at + 5:
                            tail.append(q1)
                self._way_set(keep + tail)
                return
            if self.travel - tr < 120:
                self.way_tr = tr
                return False                                  # something else beside the line
        x0, y0 = V[0]                                         # nothing before it: carry it on down to the robot
        b = (V[1][0] - x0) / (V[1][1] - y0) if len(V) > 1 and V[1][1] - y0 > 30 else 9
        if abs(b) > 0.85 or abs(x0 - b * y0) > 80:
            b = x0 / max(1.0, y0)
        self._way_set(self._world(obs, [(x0 - b * y0, 0.0)])[0] + N)

    def _way_set(self, P):
        """New map. Pieces shorter than any real one (two pictures that don't quite fit, the cut edge of the line at the
        border of the picture) are taken out: their neighbours are drawn on until they meet."""
        P = self._way_simple(P)
        ang = lambda a, b: math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))
        j = 1
        while len(P) > 3 and j < len(P) - 2:
            a, b, c, d = P[j - 1:j + 3]
            if math.hypot(c[0] - b[0], c[1] - b[1]) >= 40:
                j += 1
                continue
            m = ((b[0] + c[0]) / 2, (b[1] + c[1]) / 2)
            h1, h2 = math.radians(ang(a, b)), math.radians(ang(c, d))
            den = math.sin(h1) * math.cos(h2) - math.cos(h1) * math.sin(h2)
            if abs(den) > 0.34:
                k = ((c[0] - b[0]) * math.cos(h2) - (c[1] - b[1]) * math.sin(h2)) / den
                x = (b[0] + k * math.sin(h1), b[1] + k * math.cos(h1))
                if math.hypot(x[0] - m[0], x[1] - m[1]) < 40:
                    m = x
            P[j:j + 2] = [m]
            j = max(1, j - 1)
        while len(P) > 2 and math.hypot(P[-1][0] - P[-2][0], P[-1][1] - P[-2][1]) < 35:
            P.pop(-2) if abs(wrap(ang(P[-3], P[-2]) - ang(P[-2], P[-1]))) < 20 else P.pop()
        for j in range(len(P) - 2, 0, -1):                    # no hooks backwards
            if abs(wrap(ang(P[j], P[j + 1]) - ang(P[j - 1], P[j]))) > 145:
                del P[j]
        self.way, self.way_ext = self._way_simple(P), False

    def _way_meet(self, e, hd, N):
        """The point where the map, driven on straight from its end e, meets the first piece in view, or None."""
        if len(N) < 2:
            return None
        (u0, v0), (u1, v1) = N[:2]
        m = math.hypot(u1 - u0, v1 - v0)
        if m < 35:
            return None
        ax, ay, bx, by = math.sin(hd), math.cos(hd), (u1 - u0) / m, (v1 - v0) / m
        den = ax * by - ay * bx
        if not 20 <= abs(math.degrees(math.atan2(-den, ax * bx + ay * by))) <= 125:
            return None
        k = ((u0 - e[0]) * by - (v0 - e[1]) * bx) / den       # along the map
        X = (e[0] + k * ax, e[1] + k * ay)
        back = (u0 - X[0]) * bx + (v0 - X[1]) * by            # from there to the piece in view
        here = (self.pose[0] - e[0]) * ax + (self.pose[1] - e[1]) * ay
        return X if k > max(-30.0, here) and -15 < back < 170 else None

    def _way_robot(self):
        """The map as seen from the robot now (x right, y ahead, mm)."""
        px, py, h = self.pose
        ca, sa = math.cos(math.radians(h)), math.sin(math.radians(h))
        return [((x - px) * ca - (y - py) * sa, (x - px) * sa + (y - py) * ca) for x, y in self.way]

    def _way_left(self):
        """How far the map goes on (mm), and whether a bend comes in it."""
        if len(self.way) < 2 or self.travel - self.way_tr > 500:
            return 0.0, False
        P = self._way_robot()
        (x0, y0), (x1, y1) = P[:2]
        n = math.hypot(x1 - x0, y1 - y0) or 1.0
        left = (x1 * (x1 - x0) + y1 * (y1 - y0)) / n + sum(math.hypot(c[0] - b[0], c[1] - b[1]) for b, c in zip(P[1:-1], P[2:]))
        return left, len(P) > 2

    async def _track(self, obs):
        """Drive along the map: along the piece it is on; where that one ends, turn on the spot as much as the line does,
        whatever the angle (octagon, zigzag, half square, corner). False: the map ends here."""
        c = self.c
        lim, off = float(c.get("map_turn_deg", 24)), float(c["cross_offset_mm"])
        while True:
            P = self._way_robot()
            if len(P) < 2:
                return False
            (x0, y0), (x1, y1) = P[:2]
            n = math.hypot(x1 - x0, y1 - y0)
            if n < 1:
                self.way.pop(0)
                continue
            ux, uy = (x1 - x0) / n, (y1 - y0) / n
            left = x1 * ux + y1 * uy                          # to the end of this piece
            here = math.degrees(math.atan2(ux, uy))
            turn = 0.0
            if len(P) > 2:
                k = next((k for k in range(2, len(P)) if math.hypot(P[k][0] - x1, P[k][1] - y1) >= 30), len(P) - 1)
                new = math.degrees(math.atan2(P[k][0] - x1, P[k][1] - y1))
                turn = wrap(new - here)
                if len(P) == 3 and math.hypot(P[2][0] - x1, P[2][1] - y1) < 90 and (75 <= abs(turn) <= 105 or 37 <= abs(turn) <= 53):
                    turn = math.copysign(90.0 if abs(turn) > 60 else 45.0, turn)      # too little of the new piece in view to measure it
                    new = wrap(here + turn)
                    self._way_bent(P, new)
            sharp = abs(turn) >= lim
            brake = self._v() * float(c.get("coast_s", 0.08))
            if left + (off if sharp else -25) - brake > 0:
                break
            if len(P) == 2:
                return False
            self.way.pop(0)
            if sharp and abs(new) >= 8:
                await self._map_turn(new, turn)
                return True
        # a point of this piece (as if it went on straight) a bit ahead: the robot comes onto it and never cuts the bend
        L = 120.0
        s = -(x0 * ux + y0 * uy) + L
        tx, ty = x0 + s * ux, y0 + s * uy
        alpha = math.degrees(math.atan2(tx, max(1.0, ty)))
        self.prev_alpha = alpha
        spd = self._shaped(min(float(c["speed"]), 35)) if len(P) > 2 and left < 150 else self._speed()
        lm = 6.0 if self.spin * alpha > 0 else float(c["near_spin_deg"])
        self.spin, da, last = 0, 0.0, self.steer_last
        if last and last[2] == 2 and 0 < obs["t"] - last[1] < 0.3:
            da = (alpha - last[0]) / (obs["t"] - last[1])
        self.steer_last = (alpha, obs["t"], 2)
        if abs(alpha) > lm:
            self.spin = 1 if alpha > 0 else -1
            p = self._shaped(c["pivot_pct"]) * self.spin
            l, r = p, -p
        else:
            base = spd * max(0.35, 1 - 0.6 * abs(alpha) / c["pivot_deg"])
            u = c["steer_kp"] * alpha + c["steer_kd"] * da
            l, r = self._bitten(base + u, base - u, alpha)
        self.target = (tx, ty)
        await self._drive(l, r)
        self._tr("follow", alpha=round(alpha, 1), tx=round(tx), ty=round(ty), **self._obs_row(obs))
        return True

    def _mem_from_way(self, side):
        self.mem = []
        for (x0, y0), (x1, y1) in zip(self.way[:-1], self.way[1:]):
            m = max(1, int(math.hypot(x1 - x0, y1 - y0) / 12))
            self.mem += [(x0 + (x1 - x0) * i / m, y0 + (y1 - y0) * i / m) for i in range(m)]
        self.mem = self.mem[:160]
        self.mem_on, self.mem_side, self.mem_tr = True, side, self.travel

    def _way_bent(self, P, new):
        """Turn the last piece of the map to this heading (seen from the robot)."""
        n = math.hypot(P[2][0] - P[1][0], P[2][1] - P[1][1])
        h = math.radians(self.pose[2] + new)
        self.way[2] = (self.way[1][0] + n * math.sin(h), self.way[1][1] + n * math.cos(h))

    async def _map_turn(self, deg, bend):
        """Standing on a bend point: turn to the next piece of the map (bend = how much the line turns there)."""
        self.counts["corners"] = self.counts.get("corners", 0) + 1
        self._tr("bend", msg=f"the line turns {'right' if bend > 0 else 'left'} by {abs(bend):.0f} deg here")
        self._snap("corner")
        o = self.obs or {}
        ahead = o.get("line") and o.get("entry") and o.get("solid", 0) >= 0.8 and abs(o["entry_x"]) < 60 and \
            any(e["side"] == "top" for e in o.get("exits") or [])
        seen, way = self._yaw() if ahead and len(self.way) == 2 else None, self.way
        await self._turn(round(deg, 1))
        self.seen_ahead = seen
        side = 1 if bend > 0 else -1
        same = self.bend_tr[1] == side and self.travel - self.bend_tr[0] < 200
        self.bend_tr = (self.travel, side)
        # the camera sees the new piece only from 15 cm on: it goes on straight at least up to there
        (x0, y0), (x1, y1) = way[:2]
        n = math.hypot(x1 - x0, y1 - y0) or 1.0
        ext = len(way) == 2 and n < 170
        if ext:
            way = way + [(x0 + (x1 - x0) * 170 / n, y0 + (y1 - y0) * 170 / n)]
        self.way, self.way_tr, self.way_ext = way, self.travel, ext
        self._mem_from_way(side if same else 0)
        self.p.vision.line.reset_track(0)
        if ext:
            # nothing in view behind the bend: the next one comes already in the part the camera can't see (short pieces
            # of an octagon or a zigzag). Look for it from here, first to the right: it sees less on that side
            h = self.pose[2]
            for a in (0, None, 35, 58, -40, -62):
                if a == 58 and not (obs.get("entry") and obs["entry_x"] > 25 and obs.get("solid", 0) > 0.3):
                    continue                                  # (only when a bit of it shows at the right edge)
                if a == -62 and not (obs.get("entry") and obs["entry_x"] < 0 and obs.get("solid", 0) > 0.3):
                    continue
                if a is None:
                    await self._drive_mm(-55)                 # a piece across just below the picture comes into view then
                    self._mem_reset()
                    self.way, self.way_tr, self.way_ext = way, self.travel, True
                    a = 0
                elif a:
                    await self._turn(round(wrap(h + a - self.pose[2]), 1))
                    self.way, self.way_tr, self.way_ext = way, self.travel, True
                    self.p.vision.line.reset_track(0)
                obs = await self._look(3)
                self._tr("look", msg=f"{a:+d} deg", **self._obs_row(obs))
                if self._goal_check(obs) or self.red or self.sil or obs.get("markers"):
                    break
                if obs.get("entry") and not self._own_way(obs):
                    self._way_update(obs)
                    if not self.way_ext:
                        break
            if self.way_ext and abs(wrap(h - self.pose[2])) > 5:
                await self._turn(round(wrap(h - self.pose[2]), 1))
                self.way, self.way_tr, self.way_ext = way, self.travel, True
            self._mem_from_way(side if same else 0)
            self._tr("look", msg="next piece found" if not self.way_ext else "nothing to see yet behind the bend", **self._obs_row(self.obs))
        if abs(bend) >= 75 and self.c.get("cross_learn", True) and len(way) == 2 + ext:
            await self._learn_turn_point("R" if bend > 0 else "L")

    # ---- the way it came
    def _trail_add(self):
        """Remember the line it has driven along: x, y, heading and travel, every 12 mm, the last 1.5 m. It is the
        remembered line itself where the robot is now, not the robot, which may drive beside it."""
        if self.state not in ("follow", "corner", "intersection") or len(self.mem) < 3 or not self.yaw_known or self.own_n or \
                (self.trail and self.travel - self.trail[-1][3] < 12):
            return
        x, y, h = self.pose
        d = [math.hypot(px - x, py - y) for px, py in self.mem]
        i = min(range(len(d)), key=d.__getitem__)
        if d[i] > 80:
            return                                            # the line is somewhere else
        (x0, y0), (x1, y1) = self.mem[max(0, i - 2)], self.mem[min(len(self.mem) - 1, i + 2)]
        a = math.degrees(math.atan2(x1 - x0, y1 - y0)) if math.hypot(x1 - x0, y1 - y0) > 10 else h
        if abs(wrap(a - h)) > 75:
            return                                            # not driving along it
        self.trail.append(self.mem[i] + (a, self.travel))
        while self.travel - self.trail[0][3] > 1500:
            del self.trail[0]

    def _world(self, obs, pts):
        """Points of a picture (robot mm) in odometry coordinates, and where the robot was then."""
        t = obs["t"] - float(self.c.get("latency_s", 0.07))
        px, py, h = next((p[1:] for p in reversed(self.poses) if p[0] <= t), self.poses[0][1:] if self.poses else self.pose)
        ca, sa = math.cos(math.radians(h)), math.sin(math.radians(h))
        return [(px + x * ca + y * sa, py - x * sa + y * ca) for x, y in pts], (px, py)

    def _own_path(self, obs, pts):
        """Does this piece of line lead back along the way it came? (index in the trail, mm ahead) where it does, else None."""
        P, (px, py) = self._world(obs, [p for p in pts if p[1] < obs["y_near"] + 220])
        n, hit, at = 0, 0, None
        for (x0, y0), (x1, y1) in zip(P[:-2], P[2:]):
            if math.hypot(x1 - x0, y1 - y0) < 8:
                continue
            n += 1
            a = math.degrees(math.atan2(x1 - x0, y1 - y0))
            i = min(range(len(self.trail)), key=lambda i: math.hypot(self.trail[i][0] - x0, self.trail[i][1] - y0))
            q = self.trail[i]
            if math.hypot(q[0] - x0, q[1] - y0) < 40 and abs(wrap(a - q[2])) > 145:
                hit += 1
                at = at or (i, math.hypot(x0 - px, y0 - py))
            elif any(math.hypot(q[0] - x0, q[1] - y0) < 40 and abs(wrap(a - q[2])) < 35 for q in self.wrong):
                hit += 1                                      # it went this way before, and it was the way back
        if n >= 4 and math.hypot(P[-1][0] - P[0][0], P[-1][1] - P[0][1]) >= 60 and hit >= 0.6 * n:
            return at or (len(self.trail) - 1, 0.0)
        return None

    def _own_way(self, obs):
        """Is the line in view the one it came along, and does it lead back? Then another way out of the view is taken,
        when there is one; True when there is none. A crossing of its own way isn't that, and after a dead end the trail
        starts anew: then the way back is the right one."""
        if not self.c.get("own_way", True) or len(self.trail) < 6 or not self.yaw_known:
            return False
        if not obs.get("entry"):
            pts = (obs.get("near") or {}).get("pts")          # a piece somewhere in view: passed as a whole?
            if not pts:
                return False
            P, _ = self._world(obs, pts)
            return sum(any(math.hypot(q[0] - x, q[1] - y) < 35 for q in self.trail) for x, y in P) >= 0.9 * len(P)
        if not obs.get("path"):
            return False
        at = self._own_path(obs, obs["path"])
        if not at:
            return False
        for e in sorted(obs.get("exits") or [], key=lambda e: abs(e["ang"])):
            if e.get("pts") and len(e["pts"]) >= 6 and not self._own_path(obs, e["pts"]):
                p0, p1 = e["pts"][0], e["pts"][min(len(e["pts"]) - 1, 7)]
                obs.update(path=e["pts"], target=(e["tx"], e["ty"]), leaves=e["side"], exits=[e], route=None, stem=None,
                           ang=math.degrees(math.atan2(p1[0] - p0[0], max(1e-3, p1[1] - p0[1]))))
                return False
        self.own_at = at                                      # which point of the trail comes into view first, how far ahead
        return True

    def _trail_cut(self):
        """It turned round somewhere without noticing and came back along the line for a while: the trail ends where it
        turned. The part behind that lies beside older parts of the trail and leads the other way."""
        tr, cut, miss = self.trail, None, 0
        for j in range(len(tr) - 1, 0, -1):
            x, y, h, s = tr[j]
            if any(s - q[3] > 40 and math.hypot(q[0] - x, q[1] - y) < 40 and abs(wrap(q[2] - h)) > 120 for q in tr[:j]):
                cut, miss = j, 0
            else:
                miss += 1
                if miss > 8:
                    break
        if cut is not None:
            self._tr("back", msg=f"it turned round {tr[-1][3] - tr[cut][3]:.0f} mm ago")
            self.wrong = (self.wrong + tr[cut:])[-120:]
            self.trail = tr[:cut]

    async def _back_to_line(self):
        """Go back to the last place where it surely was on the line, face the way it drove there and look again.
        Once for each place."""
        tr = self.trail
        if not self.c.get("own_way", True) or len(tr) < 6 or self._yaw() is None or getattr(self, "obst_tr", -1e9) > tr[-1][3]:
            return False
        ex, ey, eh, es = tr[-1]
        if any(math.hypot(ex - x, ey - y) < 150 for x, y in self.back_at):
            return False
        k = len(tr) - 1                                       # up to 120 mm before it, but not back round a corner
        while k > 0 and es - tr[k - 1][3] <= 120 and abs(wrap(tr[k - 1][2] - eh)) < 40:
            k -= 1
        x, y, h, _ = tr[k]
        if math.hypot(ex - x, ey - y) > 40:
            h = math.degrees(math.atan2(ex - x, ey - y))
        dx, dy = x - self.pose[0], y - self.pose[1]
        dist = math.hypot(dx, dy)
        if dist > 600:
            return False
        self.back_at.append((ex, ey))
        self.state, self.msg = "search", "line lost: back to where I left it"
        self._tr("back", msg=f"{self.msg} ({dist:.0f} mm)")
        await self._stop()
        if dist > 40:
            a = wrap(math.degrees(math.atan2(dx, dy)) - self.pose[2])
            rev = abs(a) > 90                                 # (behind it: backwards, less turning)
            a = wrap(a + 180) if rev else a
            if abs(a) > 5:
                await self._turn(round(a, 1))
            await self._drive_mm(-dist if rev else dist, frames=False)
        a = wrap(h - self.pose[2])
        if abs(a) > 5:
            await self._turn(round(a, 1))
        self.trail = tr[:k + 1]
        self._mem_reset()
        self.own_n, self.own_seen, self.prev_alpha = 0, False, None
        q = next((q for q in reversed(tr) if es - q[3] > 200), tr[0])
        self.last_ang = max(-45.0, min(45.0, wrap(eh - q[2])))     # it bent that way before: look there first
        self.p.vision.line.reset_track(0)
        obs = await self._look(3)
        if not self._found(obs):
            return False
        self.turn_tr, self.bend_tr = -1e9, (-1e9, 0)
        self.state, self.msg = "follow", ""
        self._tr("found", msg="line in view again, second try")
        return True

    def _mem_target(self):
        """(x, y) in robot mm of the point to steer at on the remembered line, and how much of the line is
        left ahead (mm). None when there is nothing remembered."""
        if len(self.mem) < 2 or self.travel - self.mem_tr > 450:
            return None
        px, py, h = self.pose
        ca, sa = math.cos(math.radians(h)), math.sin(math.radians(h))
        P = [((x - px) * ca - (y - py) * sa, (x - px) * sa + (y - py) * ca) for x, y in self.mem]
        R = [math.hypot(*p) for p in P]
        i0 = min(range(len(R)), key=R.__getitem__)
        if i0 > 6:                                            # driven past: forget
            del self.mem[:i0 - 6]
        left = sum(math.hypot(P[i + 1][0] - P[i][0], P[i + 1][1] - P[i][1]) for i in range(i0, len(P) - 1))
        L = float(self.c["near_mm"])
        for i in range(i0, len(P)):
            if R[i] >= L:
                if i > i0 and R[i] > R[i - 1]:
                    k = (L - R[i - 1]) / (R[i] - R[i - 1])
                    return (P[i - 1][0] + k * (P[i][0] - P[i - 1][0]), P[i - 1][1] + k * (P[i][1] - P[i - 1][1])), left
                return P[i], left
        return P[-1], left

    def _v(self):
        """Speed now (mm/s)."""
        return self._v_power() * (self.enc_q if self.enc_ok else 1.0)

    def _v_power(self):
        """Speed now (mm/s), reckoned from the power on the tracks."""
        return self.speed_k * (self._flow(self._real[0]) + self._flow(self._real[1])) / 2

    def _flow(self, p):
        """Power that really drives (%), of a track's real output p. Measured on Dec 26, 2026 from the logs (how
        fast crossings and bends came closer): 46 % drives 66 mm/s, 50 % 118, 59 % about 160. In proportion
        46 % would be 138: it reckoned twice the distance, turned too early and moved the remembered line.
        That was with a battery at 10.8 V; the same % of a fuller one pushes harder."""
        d = float(self.c.get("drag_pct", 35))
        q = abs(p) * self._volt() / 10.8
        return math.copysign(min(q, max(0.0, q - d) * 2.17), p)

    def _volt(self):
        """Motor battery (V), smoothed over a second or so; 10.8 when it isn't known."""
        tel = self._tel()
        v = ((tel.get("mot") or {}).get("mv") or 0) / 1000
        if 9.0 <= v <= 13.0 and tel.get("ms") != self.volt_ms:
            self.volt_ms = tel.get("ms")
            self.volt = v if self.volt is None else self.volt + 0.05 * (v - self.volt)
        return self.volt or 10.8

    def _bitten(self, l, r, err):
        """Least power that moves it lifts both tracks to the same value, and the steering between them is
        gone: the robot drove straight on beside the line. Then steer with one track stopped until it
        points the right way again (err = degrees to turn, + = right)."""
        mm = float(self.c.get("move_min", 0))
        if mm < 1 or l * r <= 0 or min(abs(l), abs(r)) >= self._shaped(mm):
            self.bite = 0
            return l, r
        d = 1 if err > 0 else -1
        if abs(err) < (2.0 if self.bite == d else 6.0):
            self.bite = 0
            return l, r
        self.bite = d
        return (l, 0.0) if (d > 0) == (l > 0) else (0.0, r)

    async def _drive_hold(self, spd, hold):
        """Straight on, keeping the IMU heading `hold`."""
        u, y = self._hold_u(hold), self._yaw()
        err = 0.0 if u == 0 else wrap(hold - y) * self.yaw_sign
        if abs(err) > (8 if self.hold_spin * err > 0 else 35):
            # something turned it round (a bump, a hand): back on the spot, a wide curve would carry it away from the line
            self.hold_spin = 1 if err > 0 else -1
            p = self._shaped(self.c["pivot_pct"]) * self.hold_spin
            await self._drive(p, -p)
            return
        self.hold_spin = 0
        await self._drive(*self._bitten(spd + u, spd - u, err))

    async def _drive(self, l, r):
        mm = float(self.c.get("move_min", 0))
        if mm >= 1:
            # this robot doesn't move below that (weight, battery): a track either stops or gets at least that
            fl = self._shaped(mm)
            l, r = (0.0 if abs(x) < self._tm() * 0.5 else math.copysign(max(abs(x), fl), x) for x in (l, r))
        lc, rc = self._cmd(max(-100, min(100, l))), self._cmd(max(-100, min(100, r)))
        self._odo()
        b = 0.0
        if self.boost >= 1 and lc >= 0 and rc >= 0 and lc + rc > 0:
            b = min(self.boost, max(0.0, float(self.c.get("move_min_top", 45)) - max(lc, rc)))
            lc, rc = (round(x + b) if x > 0 else x for x in (lc, rc))
        self.bst = b
        self._tgt = [lc, rc]
        self.last_cmd = (lc, rc)
        await self.p.link.request(f"DRIVE {lc} {rc}", retries=0)

    async def _stop(self):
        await self._drive(0, 0)

    def _tel(self):
        return self.p.last_tel or {}

    def _yaw(self):
        imu = self._tel().get("imu") or {}
        if not imu.get("ok", 1) or "yaw" not in imu:
            return None
        return imu["yaw"] / 10.0

    def _tilt(self, tel=None):
        imu = (tel or self._tel()).get("imu") or {}
        v = imu.get(self.c.get("tilt_axis", "pit"))
        return None if v is None else round(v / 10.0 * float(self.c.get("tilt_sign", 1)), 1)

    def _speed(self):
        c = self.c
        t = self._tilt()
        if t is not None and t > c["ramp_deg"]:
            return self._shaped(c["ramp_up_speed"])
        if t is not None and t < -c["ramp_deg"]:
            return self._shaped(c["ramp_down_speed"])
        return self._shaped(c["speed"])

    async def _obs(self, timeout=0.8):
        v = self.p.vision
        end = time.time() + timeout
        stopped = False
        while True:
            s = v.snapshot()
            if s and s.get("line") is not None and s["seq"] != self.seq:
                self.seq = s["seq"]
                self.obs = s["line"]
                try:
                    self._floor_motion(self.obs)
                except Exception as e:                        # only a help: never stop a run for it
                    log.warning("floor motion: %s", e)
                    self.fm.key = None
                return self.obs
            if time.time() > end and not stopped:
                await self._stop()               # no pictures: don't drive blind
                stopped = True
            if time.time() > end + 3.0:
                raise Abort("no camera pictures")
            await asyncio.sleep(0.008)

    def _tr(self, event, **kw):
        if len(self.trace) < 30000:
            row = {"t": round(time.time() - self.t0, 3), "event": event, "state": self.state,
                   "travel": round(self.travel), "yaw": self._yaw(), "tilt": self._tilt(),
                   "l": self.last_cmd[0], "r": self.last_cmd[1], "msg": self.msg,
                   "vb": round((self._tel().get("mot") or {}).get("mv", 0) / 1000, 2) or None,
                   "slip": round(self.enc_k if self.enc_ok else self.slip, 2), "boost": round(self.bst), "ev": round(self.enc_v) if self.enc_ok else None,
                   "gy": round(self.enc_gy, 2) if self.enc_ok and not all(self.enc_on) else None,
                   "enc": "/".join(str(x) for x in (self._tel().get("enc") or [])[:4])}
            row.update(kw)
            self.trace.append(row)

    def _save_trace(self):
        if not self.trace:
            return
        try:
            d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
            os.makedirs(d, exist_ok=True)
            name = os.path.join(d, (self.run_name or "line") + ".csv")
            cols = ["t", "event", "state", "travel", "yaw", "tilt", "l", "r", "alpha", "tx", "ty", "entry_x",
                    "solid", "exits", "stem", "markers", "end", "gap", "red", "silver", "obst", "bends", "deg", "res", "msg", "vb", "slip", "boost", "ev", "enc", "gy"]
            with open(name, "w", newline="") as f:
                w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
                w.writeheader()
                w.writerows(self.trace)
            old = sorted(x for x in os.listdir(d) if x.startswith("line_") and x.endswith(".csv"))
            for x in old[:-400]:
                os.remove(os.path.join(d, x))
            log.info("line run: trace saved to %s", name)
        except Exception as e:
            log.warning("line run: could not save the trace: %s", e)

    def _snap(self, tag):
        """Camera picture + map of an important moment, for checking afterwards."""
        if self.snaps >= 60 or not self.p.vision:
            return
        self.snaps += 1
        try:
            import cv2
            import numpy as np
            s = self.p.vision.snapshot()
            if s is None:
                return
            d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs", self.run_name or "line")
            os.makedirs(d, exist_ok=True)
            m = self.p.vision.line.render({"hud": self.hud(), "target": self.target}, scale=2)
            cam = cv2.resize(s["bgr"], (int(m.shape[0] * s["bgr"].shape[1] / s["bgr"].shape[0]), m.shape[0]))
            img = np.hstack([cam, m])
            name = os.path.join(d, f"{self.snaps:02d}_{round(time.time() - self.t0, 1)}s_{tag}.jpg")
            asyncio.get_running_loop().run_in_executor(None, cv2.imwrite, name, img)
        except Exception as e:
            log.warning("snapshot: %s", e)

    def _obs_row(self, obs):
        ex = ";".join(f"{e['side'][0]}{e['x']:.0f},{e['y']:.0f}" for e in obs.get("exits", []))
        mk = ";".join(f"{m['side']}{m['pos'][0]}{m['y']:.0f}" for m in obs.get("markers", []))
        st = obs.get("stem")
        return {"entry_x": None if obs.get("entry_x") is None else round(obs["entry_x"]), "exits": ex,
                "solid": obs.get("solid"),
                "stem": st and f"{st['ang']:.1f}/{st['len']:.0f}",
                "markers": mk, "end": obs["end"] and round(obs["end"]["y"]), "gap": obs["gap"] and round(obs["gap"]["d"]),
                "red": obs["red"] and round(obs["red"]["y"]), "silver": obs["silver"] and round(obs["silver"]["y"]),
                "obst": obs["obstacle"] and round(obs["obstacle"]["d"]),
                "bends": ";".join(f"{b['deg']:+.0f}@{b['x']:.0f},{b['y']:.0f}{'+' if b['cont'] else ('?' if b['cont'] is None else '')}"
                                  for b in (obs.get("route") or {}).get("bends", []))}

    # ------------------------------------------------------------------ turning
    async def _turn(self, deg, max_pct=None, min_pct=None, again=True):
        """Turn on the spot by deg (+ = right) with the STM32's IMU loop. Out of time before it got there
        (weak battery, a bump): the rest once more, with more power."""
        c = self.c
        await self._stop()
        self._odo()
        e0, y0 = self._tel().get("enc"), self._yaw()
        loop = asyncio.get_running_loop()
        self.turn_fut = loop.create_future()
        self._tr("turn", deg=deg)
        hi = int(max_pct if max_pct is not None else c["turn_pct"])
        lo = int(min_pct if min_pct is not None else c["turn_min_pct"])
        self.last_turn = {}
        try:
            ok, data = await self.p.link.request(f"TURN {deg:.0f} {hi} {lo}", retries=1)
            if not ok:
                if "UNKNOWN" in str(data):
                    return await self._turn_pi(deg)            # older firmware
                raise Abort(f"TURN failed: {data}")
            try:
                d = await asyncio.wait_for(asyncio.shield(self.turn_fut), 3.0 + abs(deg) / 25)
            except asyncio.TimeoutError:
                await self._req("STOP")
                d = {"turn": "timeout"}
        finally:
            self.turn_fut = None
        self._odo_t = time.time()
        self._tgt, self._act, self._real = [0, 0], [0.0, 0.0], (0.0, 0.0)
        if d.get("ys"):
            self._set_yaw_sign(int(d["ys"]))
        self.counts["turns"] = self.counts.get("turns", 0) + 1
        self.last_turn = d
        self._tr("turned", deg=deg, res=d.get("turn"), msg=f"got {d.get('got')}")
        if d.get("turn") == "cancel":
            raise Abort("turn cancelled (STOP / button A)")
        if again and d.get("turn") == "timeout" and d.get("got") is not None and 8 < abs(deg - float(d["got"])) <= abs(deg) + 5:
            rest = deg - float(d["got"])
            self._tr("turn_again", deg=round(rest), msg=f"turned only {d['got']} of {deg:.0f} deg: the rest with more power")
            return await self._turn(rest, max_pct=max(hi, 80), min_pct=min(80, lo + 20), again=False)
        self.prev_alpha = None
        self._mem_reset()
        y = self._yaw()
        self.pose = self.pose[:2] + (self.pose[2] if y is None else y * self.yaw_sign,)
        self.turn_tr = self.travel
        self.seen_ahead = None
        self.poses = [(time.time(),) + self.pose]              # the poses from before the turn don't count any more
        self._floor_reset()
        self.bite, self.spin, self.feats = 0, 0, []
        await asyncio.sleep(0.12)                              # a fresh picture after the turn
        self._enc_turned(e0, y0)
        self._enc_reset()
        return d.get("turn") == "done"

    async def _turn_pi(self, deg):
        """Fallback when the firmware has no TURN: IMU loop on the Pi (50 ms telemetry)."""
        c = self.c
        y0 = self._yaw()
        if y0 is None:
            raise Abort("no IMU: can't turn")
        dirn = 1 if deg > 0 else -1
        end = time.time() + 3 + abs(deg) / 30
        while time.time() < end:
            y = self._yaw()
            moved = wrap(y - y0)
            if not self.yaw_known and abs(moved) > 8:
                self._set_yaw_sign(1 if moved * dirn > 0 else -1)
            prog = moved * self.yaw_sign * dirn if self.yaw_known else abs(moved)
            rem = abs(deg) - prog
            if rem <= 6:
                break
            p = c["turn_min_pct"] + (c["turn_pct"] - c["turn_min_pct"]) * min(1.0, rem / 45)
            await self.p.link.request(f"DRIVE {int(dirn * p)} {int(-dirn * p)}", retries=0)
            self.last_cmd = (int(dirn * p), int(-dirn * p))
            self._tgt = [0, 0]                       # turning on the spot: no distance
            await asyncio.sleep(0.04)
        await self._stop()
        await asyncio.sleep(0.25)
        self._enc_reset()
        return True

    def _set_yaw_sign(self, ys):
        """Which way the IMU yaw counts (+1: grows on a right turn). Saved in config.json, so
        the next run knows it from the start (before its first turn)."""
        self.yaw_sign, self.yaw_known = ys, True
        imu = self.p.cfg.setdefault("imu", {})
        if imu.get("yaw_sign") != ys:
            imu["yaw_sign"] = ys
            try:
                self.p.save_config()
            except Exception as e:
                log.warning("could not save the IMU yaw sign: %s", e)

    def _hold_u(self, hold):
        """Steering (real %) to keep the IMU heading `hold`."""
        y = self._yaw()
        if hold is None or y is None or not self.yaw_known:
            return 0.0
        err = wrap(hold - y) * self.yaw_sign            # + = must turn right
        return max(-25.0, min(25.0, 1.5 * err))

    async def _drive_mm(self, mm, speed=None, until=None, frames=True):
        """Straight on (IMU heading kept) for mm (negative = back). Returns the observation
        that matched `until`, or None."""
        spd = self._shaped(speed if speed is not None else self.c["gap_speed"])
        spd = spd if mm >= 0 else -spd
        start = self.travel
        hold = self._yaw()
        self._odo()
        while abs(self.travel - start) < abs(mm):
            if frames:
                obs = await self._obs()
                if until and until(obs):
                    await self._stop()
                    return obs
            else:
                await asyncio.sleep(0.05)
            await self._drive_hold(spd, hold)
        await self._stop()
        return None

    # ------------------------------------------------------------------ following
    def _cmd_real(self, cmd):
        """Track command % -> real power % (the firmware's TRACK_MIN shaping)."""
        tm = float(self.c["track_min"])
        return 0.0 if abs(cmd) < 0.5 else math.copysign(tm + abs(cmd) * (100 - tm) / 100, cmd)

    def _stuck_turning(self):
        """Steering a clear turn for 0.8 s while the gyro says the robot isn't rotating:
        stuck (typically one track stopped and the other too weak to drag the robot round).
        Returns the turn direction (+1 right, -1 left) or 0."""
        y = self._yaw()
        lr, rr = (self._cmd_real(v) for v in self.last_cmd)
        if y is None or abs(lr - rr) < 25 or max(abs(lr), abs(rr)) < 45:
            self.stall_h = []
            return 0
        now = time.time()
        d = 1 if lr > rr else -1
        if getattr(self, "stall_d", 0) != d:                  # turning the other way now: start measuring again
            self.stall_h, self.stall_d = [], d
        h = self.stall_h = [x for x in getattr(self, "stall_h", []) if now - x[0] < 1.5] + [(now, y)]
        if now - h[0][0] < 0.8:
            return 0
        if abs(wrap(y - h[0][1])) < 3:
            self.stall_h = []
            return 1 if lr > rr else -1
        return 0

    def _stuck_still(self, obs):
        """Driving forward (some power on the tracks) but nothing moves for 0.8 s: no track
        vibration in the tilt, no heading change, the line in exactly the same place in the
        picture. (Moving, the tilt jitters by a degree or more.)"""
        lr, rr = (self._cmd_real(v) for v in self.last_cmd)
        t, y = self._tilt(), self._yaw()
        if t is None or y is None or max(abs(lr), abs(rr)) < 30 or lr + rr <= 0 or self.enc_ok and self.enc_v > 15:
            self.still_h = []
            return False
        now = time.time()
        ms = self._tel().get("ms")
        h = self.still_h = [x for x in getattr(self, "still_h", []) if now - x[0] < 1.2] + [(now, t, y, obs.get("entry_x"), ms)]
        if now - h[0][0] < 0.8 or len(h) < 8 or len({x[4] for x in h}) < 6:
            return False                                 # too short, or no fresh telemetry (then we can't tell)
        ts = [x[1] for x in h]
        ys = [wrap(x[2] - h[0][2]) for x in h]
        es = [x[3] for x in h if x[3] is not None]
        still = max(ts) - min(ts) < 0.35 and max(ys) - min(ys) < 0.6 and (len(es) < 4 or max(es) - min(es) <= 3)
        if still:
            self.still_h = []
        return still

    async def _unstall(self):
        """Stuck driving forward: too little power for this robot (weight, a bump, a low battery).
        Raise Least power that moves it above what the tracks had (saved, so it stays), give it a
        short push and go on. It raises it to move_min_top (45 %) at most: on Dec 26, 2026 it went from 14 to
        80 % in 6 s and the robot was too fast to steer afterwards. Stuck three times in a row there: give up."""
        c = self.c
        self.counts["stuck"] = self.counts.get("stuck", 0) + 1
        l, r = self.last_cmd
        tilt = self._tilt()
        uphill = tilt is not None and tilt > float(c["ramp_deg"])
        if uphill and float(c["ramp_up_speed"]) < 80:
            # uphill it needs more than on the flat: more power for ramps only, the rest stays as it is
            old = float(c["ramp_up_speed"])
            c["ramp_up_speed"] = new = float(min(80, max(old + 10, max(abs(l), abs(r)) + 4)))
            try:
                self.p.save_config()
            except Exception as e:
                log.warning("could not save ramp_up_speed: %s", e)
            self._tr("stuck", msg=f"not moving up the ramp with tracks {l}/{r}: speed uphill {old:.0f} -> {new:.0f}")
            self._snap("stuck")
            self.msg = f"stuck on the ramp: pushing harder (uphill {new:.0f} %)"
            await self._drive(self._shaped(new), self._shaped(new))
            await asyncio.sleep(0.3)
            self.msg = ""
            return
        old = float(c.get("move_min", 0))
        top = float(c.get("move_min_top", 45))
        if old >= top:                                   # no more raising; one false alarm must not end a run
            now = time.time()
            t0, n = getattr(self, "top_stuck", (0.0, 0))
            self.top_stuck = (now, n + 1 if now - t0 < 3 else 1)
        if uphill or (old >= top and self.top_stuck[1] >= 3):
            await self._stop()
            self.top_stuck = (0.0, 0)
            at = f"with uphill speed {float(c['ramp_up_speed']):.0f} %" if uphill else f"with least power {old:.0f} %"
            self.state, self.msg = "lost", f"stuck: it doesn't move {at}. Check what blocks it, the battery and the tracks"
            self._tr("stuck", msg=self.msg)
            self._snap("stuck_gave_up")
            raise Abort(self.msg)
        new = max(old, float(min(top, max(old + 8, max(abs(l), abs(r)) + 4))))
        if new != old:
            c["move_min"] = new
            try:
                self.p.save_config()
            except Exception as e:
                log.warning("could not save move_min: %s", e)
        self._tr("stuck", msg=f"not moving with tracks {l}/{r}: least power that moves it {old:.0f} -> {new:.0f} %"
                              + (" (limit)" if new >= top else ""))
        self._snap("stuck")
        self.msg = f"stuck: pushing harder (least power {new:.0f} %)"
        lr, rr = (self._cmd_real(v) for v in (l, r))
        k = self._shaped(min(100.0, new + 20)) / max(1.0, abs(lr), abs(rr))
        await self._drive(lr * k, rr * k)                # short push to get it going
        await asyncio.sleep(0.3)
        self.msg = ""

    async def _unstick(self, dirn):
        """Stuck in a turn: turn on the spot with both tracks (much stronger than one track
        dragging the other), harder each try. Nothing moves even at full power: give up."""
        c = self.c
        self.counts["stuck"] = self.counts.get("stuck", 0) + 1
        l, r = self.last_cmd
        self._tr("stuck", msg=f"steering {l}/{r} but not turning: turning on the spot instead")
        self._snap("stuck")
        for lo in (max(55, int(c["turn_min_pct"])), 85):
            self.msg = f"stuck in a turn: spinning on the spot ({lo} %)"
            await self._turn(20 * dirn, max_pct=100, min_pct=lo)
            got = (getattr(self, "last_turn", None) or {}).get("got")
            if got is None or abs(float(got)) >= 5:
                self.msg = ""
                return
        await self._stop()
        self.state = "lost"
        self.msg = "stuck: it doesn't turn even at full power. Check the tracks, motors and battery"
        self._snap("stuck_gave_up")
        raise Abort(self.msg)

    async def _follow(self):
        self.state, self.msg = "follow", ""
        self._snap("start")
        while True:
            obs = await self._obs()
            self._odo()
            dirn = self._stuck_turning()
            if dirn:
                await self._unstick(dirn)
                continue
            if self._stuck_still(obs):
                await self._unstall()
                continue
            self._learn_speed(obs)
            own = self._own_way(obs)
            if not self._mem_update(obs):
                obs = dict(obs, line=False, entry=False, target=None, exits=[], end=None, gap=None, route=None, stem=None,
                           other=True)
            if self._way_update(obs) is False:
                obs = dict(obs, line=False, entry=False, target=None, exits=[], end=None, gap=None, route=None, stem=None,
                           other=True)
            self.own_n = self.own_n + 1 if own else 0
            if self.own_n >= 3:
                self._tr("own_way", msg="this is the line I came along: not driving back")
                self._snap("own_way")
                self._trail_cut()
                if not await self._back_to_line():
                    self.own_n = 0
                    await self._search()
                continue
            if obs.get("ang") is not None and obs.get("entry"):
                self.last_ang = obs["ang"]
            if self._goal_check(obs):
                await self._goal()
            if self._silver_check(obs):
                await self._silver()
                continue
            if self._obstacle_check(obs):
                await self._obstacle(obs)
                continue
            dec = self._marker_check(obs)
            if dec:
                await self._cross(dec)
                continue
            if await self._stub(obs):
                continue
            ended = obs.get("end") and not obs.get("exits") and not obs["end"].get("edge") and \
                obs["end"]["y"] < obs["y_near"] + 45
            off = self.mem_side and not obs.get("entry") and self._mem_on(obs)   # it left the picture sideways
            if not obs["line"] or off or (ended and not obs.get("gap")):
                def close(hist):
                    hist = self._same_way(hist, obs, 1.0)
                    if len(hist) < 2:
                        return False
                    t, tr, y, _ = hist[-1]
                    return y - (self.travel - tr) <= obs["y_near"] + 60
                left, bend = self._way_left()
                if left > 5 and bend and not self.way_ext and (close(self.red) or close(self.sil)) and await self._track(obs):
                    continue                            # a strip is close, but a bend comes before it: round the bend first
                if close(self.red):
                    await self._goal()                  # the line ends at the red strip
                if close(self.sil):
                    await self._silver()                # the line ends at the silver strip
                    continue
                left, bend = self._way_left()
                if left > (60 if self.way_ext else 5) and (bend or (self.mem_side if ended else self.mem_on)) and await self._track(obs):
                    continue                            # it left the picture: on along the map
                if not self.c.get("line_map", True) and (self.mem_side if ended else self.mem_on) and (off or ended or not obs["line"]) and self._mem_on(obs) and (self._mem_target() or (0, 0))[1] > 60:
                    await self._steer(obs)              # it left the picture: on along the remembered line
                    continue
                if (self.mem_side or abs(self.prev_alpha or 0) > 12) and not obs.get("gap"):
                    await self._corner(self.mem_side or (1 if self.prev_alpha > 0 else -1),
                                       skip=12 if obs["line"] or obs.get("other") else 0)   # lost it in a sharp bend
                    continue
                await self._gap()
                continue
            if self._green_ahead(obs):
                await self._steer_stem(obs)                 # green crossing coming: straight into it
                continue
            if self._way_left()[0] > 0 and await self._track(obs):
                self.stem_on, self.line_yaw = False, None
                continue
            plan = self._corner_check(obs)
            if plan == "wait":
                await self._steer_stem(obs)                 # a sharp bend coming, not sure yet what: no cutting
                continue
            if plan:
                await self._corner_turns(plan)              # sharp corner: drive up to it, turn there
                continue
            self.stem_on, self.line_yaw = False, None
            await self._steer(obs)

    async def _stub(self, obs):
        """The line in view ends soon, and it turned on the spot just before: in the ~17 cm in front that it hasn't seen
        since, there may be the red strip (the stub is what sticks out behind it). Back up and look, once."""
        e, hid = obs.get("end"), self.turn_tr + obs["y_near"] - 20 - self.travel
        if not e or hid < 30 or not obs.get("entry") or (not self.way_ext and self._way_left()[0] > 180) or obs.get("leaves") or obs.get("gap") or e.get("edge") or self.red or \
                e["y"] > obs["y_near"] + 130 or obs.get("solid", 1) < 0.5:
            return False
        self.turn_tr = -1e9
        self._tr("look", msg="the line ends right behind the turn: backing up to see what lies in front of me", **self._obs_row(obs))
        await self._stop()
        await self._drive_mm(-hid - 20)
        for _ in range(4):
            obs = await self._obs()
            self._odo()
            self._goal_check(obs)
        return True

    async def _steer(self, obs, straight=False, speed=None):
        c = self.c
        near = None
        if not straight and self._mem_on(obs):
            near = self._mem_target()
            if near and not obs.get("entry") and near[1] < 60:
                near = None                                   # driven to its end
        if obs.get("target"):
            tx, ty = obs["target"]
            alpha = math.degrees(math.atan2(tx, max(1.0, ty)))
            if straight:
                alpha = max(-20.0, min(20.0, alpha))
            self.prev_alpha = alpha                           # where the line in view goes (for the decisions)
        if near:
            tx, ty = near[0]
            alpha = math.degrees(math.atan2(tx, max(1.0, ty)))
        da, last = 0.0, self.steer_last
        if last and last[2] == bool(near) and 0 < obs["t"] - last[1] < 0.3:
            da = (alpha - last[0]) / (obs["t"] - last[1])
        self.steer_last = (alpha, obs["t"], bool(near))
        spd = self._speed() if speed is None else self._shaped(speed)
        # steering along the remembered line the aiming point is near: one stopped track can't turn as
        # tightly as this angle asks, so turn on the spot sooner, until it points along the line again
        lim = float(c["pivot_deg"])
        if near:
            lim = 12.0 if self.spin * alpha > 0 else min(lim, float(c["near_spin_deg"]))
            if not obs.get("entry"):
                # the line has left the picture (a bend): steering gently past it carries the robot 20 cm away
                # (octagon, Dec 26, 20:39). Turn on the spot to the remembered line instead.
                lim = 5.0 if self.spin * alpha > 0 else 10.0
        self.spin = 0
        if abs(alpha) > lim:
            self.spin = (1 if alpha > 0 else -1) if near else 0
            p = self._shaped(c["pivot_pct"])
            l, r = (p, -p) if alpha > 0 else (-p, p)
        else:
            base = spd * max(0.35, 1 - 0.6 * abs(alpha) / c["pivot_deg"])
            u = c["steer_kp"] * alpha + c["steer_kd"] * da
            l, r = self._bitten(base + u, base - u, alpha)
        self.target = (tx, ty)
        await self._drive(l, r)
        self._tr("follow", alpha=round(alpha, 1), tx=round(tx), ty=round(ty), **self._obs_row(obs))

    def _learn_speed(self, obs):
        """Floor features (a crossing, the red strip) move towards the robot as fast as it
        drives: this calibrates the mm/s used for the distances (median of the last 40
        measurements, within 0.6 .. 1.6 x speed_mm_s)."""
        if self.enc_ok or time.time() - self.fm_t < 1.0:
            self.feats = []                                   # the encoders or the floor pictures measure it better
            return
        kind = y = None
        for m in obs.get("markers", []):
            if m.get("cross_y") is not None:
                kind, y = "cross", m["cross_y"]
                break
        if y is None and obs.get("red"):
            kind, y = "red", obs["red"]["y"]
        bd = ((obs.get("route") or {}).get("bends") or [None])[0]
        if y is None and bd and abs(bd["in_ang"]) < 15 and bd["in_str"] and bd["out_len"] >= 40:
            kind, y = "bend", bd["y"]
        yaw = self._yaw()
        if y is None or yaw is None or min(self._real) < 20 or abs(self._real[0] - self._real[1]) > 12:
            self.feats = []                                   # turning, starting, stopping: don't measure
            return
        now = (obs["t"], kind, y, self._travel_at(obs["t"]), yaw, sum(self._real) / 2)
        if self.feats:
            p = self.feats[-1]
            if p[1] != kind or not -8 < p[2] - y < 60 or now[0] - p[0] > 0.3 or \
                    abs(wrap(yaw - self.feats[0][4])) > 4 or abs(now[5] - self.feats[0][5]) > 5:
                self.feats = []                               # another feature, or not driving evenly
        self.feats.append(now)
        # the first 0.2 s of an even drive don't count (still speeding up)
        ref = next((p for p in self.feats if p[0] - self.feats[0][0] >= 0.2 and 0.2 <= now[0] - p[0] <= 0.5), None)
        if ref is None or now[3] - ref[3] < 15:
            return
        ratio = (ref[2] - y) / (now[3] - ref[3])
        if 0.4 < ratio < 2.5:
            self.ratios.append(ratio)
            del self.ratios[:-40]
            if len(self.ratios) >= 5:
                rs = sorted(self.ratios)
                med = rs[len(rs) // 2]
                base = float(self.c["speed_mm_s"]) / 100
                old = self.speed_k
                self.speed_k = max(0.6 * base, min(1.6 * base, old * med ** 0.5))
                self.ratios, self.feats = [], []
                self._tr("speed_learn", msg=f"{kind} came {med:.2f}x as fast as reckoned: {old * 100:.0f} -> "
                                            f"{self.speed_k * 100:.0f} mm/s at full power")

    # ------------------------------------------------------------------ green squares
    def _green_ahead(self, obs):
        """A green square that belongs to a coming crossing was seen (and the decision is not
        due yet)."""
        return bool(self.mk or self._squares(obs))

    def _squares(self, obs):
        """Squares in this picture that belong to a coming crossing. Left out: those of the crossing it just
        turned at, i.e. a crossing less than green_ignore_mm from the turn. It is the crossing's place that
        counts, not the robot's: the next crossing can be only 250 mm further and is in view right after the
        turn (Dec 26, 2026: ignored until 150 mm after the turn, by then its square was out of view)."""
        tr = self._travel_at(obs["t"])
        return [m for m in obs.get("markers", []) if m["pos"] == "before" and m.get("cross_y") is not None and
                tr + m["cross_y"] >= self.green_ignore_until]

    async def _steer_stem(self, obs, speed=None):
        """Into a green crossing: follow only the straight piece of line the robot is on, aiming
        along it (not at a branch: the branches only matter after the decision). When too
        little of it is left in view, keep the IMU heading the line had."""
        self.stem_on = True
        st = obs.get("stem") if obs.get("line") else None
        y = self._yaw()
        if st and self.state == "intersection" and self.line_yaw is not None and y is not None and self.yaw_known and \
                abs(wrap(y + st["ang"] * self.yaw_sign - self.line_yaw)) > 12:
            st = None                                     # past the crossing: not the line it came on (the printed
            #                                               logo behind a T, Dec 26, 20:38: turned 11 deg short)
        if st and st["len"] >= 30:
            if y is not None and self.yaw_known and (st["len"] >= 60 or self.line_yaw is None):
                # the line's heading (IMU): measured while a good length of it is in view
                ly = wrap(y + st["ang"] * self.yaw_sign)
                off = 0.0 if self.line_yaw is None else wrap(ly - self.line_yaw)
                if abs(off) < 30:                             # (more: another line in view, or it was turned round)
                    self.line_yaw = ly if self.line_yaw is None else wrap(self.line_yaw + 0.3 * off)
            o = dict(obs)
            o["target"] = (st["tx"], st["ty"])
            await self._steer(o, straight=True, speed=speed)
            return
        spd = self._speed() if speed is None else self._shaped(speed)
        self.target = None
        await self._drive_hold(spd, self.line_yaw)
        self._tr("hold", msg="straight on" + ("" if self.line_yaw is None else f", heading {self.line_yaw:.1f}"),
                 **self._obs_row(obs))

    async def _learn_turn_point(self, side):
        """Right after a 90 deg green turn the new line should run straight out from under the turning
        centre. Where it really is says how far off the turn point was: for a right turn a line to the
        right = turned too late (past the crossing), to the left = too early; mirrored for left. Moves
        Turn after crossing mm a little that way (saved), whatever the cause: the camera's distance, the
        speed, or the robot really turning about another point than the track middle. Only in small steps:
        one bad turn (a wave in the mat, a slipping track) took it from 25 to 70 mm, and the next run turned
        far past the crossing (Dec 30, 00:25)."""
        c = self.c
        offs = []
        for _ in range(4):
            obs = await self._obs()
            st = obs.get("stem") if obs.get("line") else None
            # (short, but straight ahead: green squares close behind the crossing hide the rest)
            if st and abs(st["ang"]) <= (25 if st["len"] >= 60 else 6 if st["len"] >= 25 else -1):
                offs.append(st["a"])                      # the line's x where y = 0 (the turning centre)
        if len(offs) < 2:
            self._tr("turn_learn", msg="turn point: new line not clear enough to measure")
            return
        a = sorted(offs)[len(offs) // 2]
        err = a if side == "R" else -a                    # + = turned too late (past the crossing)
        if abs(err) > 100:
            self._tr("turn_learn", msg=f"turn point: new line {a:.0f} mm off, too far to trust")
            return
        old = float(c["cross_offset_mm"])
        step = -0.6 * err
        if abs(old) <= 40 or step * old > 0:                  # (back from a value that can hardly be right: quickly)
            step = max(-10.0, min(10.0, step))
        new = old + step
        # no farther than 40 mm by itself
        new = round(max(min(-40.0, old), min(max(40.0, old), new)) / 5) * 5
        self.learned_turn = err
        msg = f"turn point: new line {abs(a):.0f} mm {'right' if a > 0 else 'left'} = turned {abs(err):.0f} mm " \
              f"{'late' if err > 0 else 'early'}; Turn after crossing {old:.0f} -> {new:.0f} mm"
        self._tr("turn_learn", msg=msg)
        if new != old:
            c["cross_offset_mm"] = new
            try:
                self.p.save_config()
            except Exception as e:
                log.warning("could not save the turn point: %s", e)

    def _marker_check(self, obs):
        c = self.c
        tr_obs = self._travel_at(obs["t"])
        for m in self._squares(obs):
            self.mk.append({"t": obs["t"], "travel": tr_obs, "side": m["side"], "cross": m["cross_y"],
                            "yaw": self._yaw(), "x": m["x"]})
        yaw = self._yaw()
        self.mk = [x for x in self.mk if self.travel - x["travel"] < 600 and obs["t"] - x["t"] < 4 and
                   (yaw is None or x["yaw"] is None or abs(wrap(yaw - x["yaw"])) < 30)]
        if not self.mk:
            return None
        latest = max(self.mk, key=lambda x: x["t"])
        cross_now = latest["cross"] - (self.travel - latest["travel"])
        recent = obs["t"] - latest["t"] < 0.3
        if recent and cross_now > obs["y_near"] + 35:
            return None                                   # wait until it is close
        if not recent and cross_now > obs["y_near"] + 100:
            return None
        grp = [x for x in self.mk if abs(x["cross"] - (self.travel - x["travel"]) - cross_now) < 70]
        need = int(c.get("marker_frames", 2))
        nl = sum(1 for x in grp if x["side"] == "L")
        nr = sum(1 for x in grp if x["side"] == "R")
        # dead end = two squares, one each side of the line, seen together in the same pictures.
        # One square that sometimes looks like the other side (far away, blurred into a branch) is
        # one square: it goes by the side it was seen on most.
        both = 0
        for t in {x["t"] for x in grp}:
            xl = [x["x"] for x in grp if x["t"] == t and x["side"] == "L"]
            xr = [x["x"] for x in grp if x["t"] == t and x["side"] == "R"]
            if xl and xr and max(xr) - min(xl) >= 35:
                both += 1
        self.mk = []
        if max(nl, nr) < need:
            return None
        if both >= need and min(nl, nr) >= need:
            dec = "U"
        else:
            # the nearer, latest pictures are the sharpest: they decide
            last = sorted(grp, key=lambda x: x["t"])[-6:]
            kl = sum(1 for x in last if x["side"] == "L")
            kr = len(last) - kl
            dec = "L" if kl > kr else ("R" if kr > kl else latest["side"])
        return {"dec": dec, "cross": cross_now, "nl": nl, "nr": nr, "both": both}

    async def _cross(self, dec):
        c = self.c
        self.counts["markers"] = self.counts.get("markers", 0) + 1
        what = {"L": "green left: turn left", "R": "green right: turn right", "U": "green both sides: dead end, turn round"}
        self.state, self.msg = "intersection", what[dec["dec"]]
        self._tr("marker", msg=f"{self.msg} (L{dec['nl']} R{dec['nr']}, both {dec.get('both', 0)}, crossing {dec['cross']:.0f} mm)")
        self._snap("green_" + dec["dec"])
        # short high beep = one green square (turn left / right), long low beep = both sides (turn round);
        # in the background, so the drive to the turn point isn't delayed
        self._beeps([(700, 700)] if dec["dec"] == "U" else [(1800, 120)])
        start = self.travel
        dist = dec["cross"] + float(c["cross_offset_mm"])
        slow = min(float(c["speed"]), 35)
        while self.travel - start < dist - self._v() * float(c.get("coast_s", 0.08)):
            obs = await self._obs()
            self._odo()
            self._learn_speed(obs)
            if self._stuck_still(obs):
                await self._unstall()
                continue
            await self._steer_stem(obs, speed=slow)          # straight on along the line, branches ignored
        await self._stop()
        deg = base = {"L": -90, "R": 90, "U": 180}[dec["dec"]]
        y = self._yaw()
        if self.line_yaw is not None and y is not None and self.yaw_known:
            off = wrap(y - self.line_yaw) * self.yaw_sign     # + = the robot points right of the line
            if abs(off) <= 35:
                deg = round(base - off, 1)                    # 90 deg from the LINE, not from where it points
            self._tr("turn_fix", deg=round(deg), msg=f"robot {off:+.0f} deg off the line")
        await self._turn(deg)
        if dec["dec"] == "U":
            self.trail, self.back_at, self.wrong = [], [], [] # dead end: now the way back is the right one
        self.p.vision.line.reset_track(0)
        if dec["dec"] in ("L", "R") and c.get("cross_learn", True):
            await self._learn_turn_point(dec["dec"])
        self.green_ignore_until = self.travel + float(c["green_ignore_mm"])
        self.mk = []
        self.stem_on, self.line_yaw = False, None
        self.state, self.msg = "follow", ""

    # ------------------------------------------------------------------ sharp corners
    def _corner_check(self, obs, replan=False):
        """A sharp corner (no green) close ahead: the plan to drive up to it and turn there, plus
        the next corner(s) when they come too soon after it for the camera to see them (zigzag).
        The camera sees nothing of the last ~20 cm in front of the robot, so steering at what it
        sees cuts corners and loses the line; the corner's place is known, so it drives there.
        "wait" = a sharp bend is close but it can't tell yet whether the line also goes on straight
        (a crossing) or what comes right after it: drive straight along the line meanwhile."""
        c = self.c
        if not c.get("corners", True) or (not replan and self.travel < self.corner_ignore_until):
            return None
        r = obs.get("route")
        if not r or not r.get("bends") or not obs.get("entry") or obs.get("obstacle"):
            return None
        # green squares anywhere near (any side, before or after): a crossing, the squares decide
        if obs.get("markers"):
            self.green_seen_tr = self.travel
        if self.mk or self.travel - getattr(self, "green_seen_tr", -1e9) < 300:
            return None
        lim = float(c.get("corner_deg", 55))
        b = r["bends"][0]
        # a 45 deg bend between two straight pieces (octagon): steered round, the real robot swings wide and
        # loses the line behind it (Dec 26, 20:39). Its place and angle are measured well, so turn there too
        gentle = abs(b["deg"]) < lim
        if gentle:
            lim = float(c.get("bend_deg", 36))
            if b["cont"] is not False or not b.get("in_str") or b["in_len"] < 40 or b["out_len"] < 60 or \
                    abs(b["in_ang"]) > 12:
                return None                               # (or it isn't driving along that straight piece: zigzag)
        if abs(b["deg"]) < lim or b["cont"] is True or b.get("branch"):
            return None                                   # gentle (steered), or a crossing / T (not a corner)
        if b["y"] - obs["y_near"] > float(c["look_mm"]) + 30:
            return None                                   # not close yet: the target is still before it
        if b["out_len"] < 30 or abs(b["in_ang"]) > 35:
            return None                                   # too little of the new line to measure it / far off it
        st = obs.get("stem")
        # a clear corner beside the way it drives (it stands beside the line): drive at the corner itself
        aim = gentle or (not st and bool(b.get("in_str")) and b["in_len"] >= 60 and abs(b["in_ang"]) <= 20 and abs(b["x"]) <= 110
                         and self.yaw_known)
        if not aim and (not b.get("in_str", True) or not st or st["len"] < 40 or abs(st["ang"] - b["in_ang"]) > 12):
            return None                                   # not a straight piece leading to it (still in a curve)

        if b["cont"] is None:
            return None if replan else "wait"           # the map doesn't reach past it yet

        # more sharp bends close after it = a wiggly line (zigzag): if it goes on the same way overall,
        # steer through it like any curve (cutting a little is fine); corner turns are for real turns
        clus = [b]
        for nb in r["bends"][1:]:
            if clus[-1]["out_len"] >= 130 or abs(nb["deg"]) < 30:
                break
            clus.append(nb)
        if clus[-1]["out_len"] < 130 and r.get("edge") and b["y"] - obs["y_near"] > 90 and not replan:
            return "wait"                                 # can't see yet what comes after it: straight on meanwhile
        if len(clus) > 1:
            net = sum(x["deg"] for x in clus)
            if abs(net) <= 60 or any(x["out_len"] < 60 for x in clus[:-1]):
                return "wiggle" if replan else None

        def snap(d):
            return math.copysign(90.0, d) if 75 <= abs(d) <= 105 else d
        off = float(c["cross_offset_mm"])
        blind = obs["y_near"] + off + 40                  # after a turn the camera sees the new line from here on
        a = math.radians(b["in_ang"])
        legs = [{"dist": b["x"] * math.sin(a) + b["y"] * math.cos(a), "deg": snap(b["deg"])}]   # along the line
        k = 0
        while k + 1 < len(r["bends"]) and r["bends"][k]["out_len"] < blind and len(legs) < 3:
            nb = r["bends"][k + 1]
            if abs(nb["deg"]) < (min(lim, 30) if gentle else lim) or nb["cont"] is True:
                break
            legs.append({"dist": r["bends"][k]["out_len"], "deg": snap(nb["deg"])})
            k += 1
        if gentle and len(legs) == 2 and abs(b["deg"]) >= 35 and 28 <= legs[1]["deg"] * (1 if b["deg"] > 0 else -1) <= 57:
            # an octagon: 45 deg each (the second one is measured up to 10 deg wrong at the edge of the picture)
            for lg in legs:
                lg["deg"] = math.copysign(45.0, b["deg"])
        return {"legs": legs, "in_ang": b["in_ang"], "yaw": self._yaw(), "y": b["y"], "x": b["x"], "gentle": gentle, "aim": aim,
                "out": r["bends"][k]["out_len"],
                "tr": self._travel_at(obs["t"])}             # where the robot was when the picture was taken

    def _half_square(self, obs, leg, left):
        """The corner it drives up to is the first bend of a half square or zigzag: right behind it the line bends back
        the other way and goes on as before (seen best from close by, also with green squares farther on)."""
        B = (obs.get("route") or {}).get("bends") or []
        for b, nb in zip(B[:-1], B[1:]):
            if b["deg"] * leg["deg"] > 0 and abs(b["y"] - left) < 60:
                return b["y"] - obs["y_near"] > 30 and b["cont"] is False and not b.get("branch") and nb["cont"] is False and \
                    b["out_len"] < 100 and b["deg"] * nb["deg"] < 0 and abs(nb["deg"]) >= 40 and abs(b["deg"] + nb["deg"]) <= 25
        return False

    def _bend_ahead(self, obs):
        """Standing on a straight piece, pointing along it: the line in view comes from the side at an angle, so it
        bends where the two meet, in front of the picture. {"dist", "deg"} or None."""
        st, p = obs.get("stem"), obs.get("path")
        if not st or not p or not obs.get("entry") or obs.get("markers") or st["len"] < 55 or obs.get("solid", 0) < 0.8 or \
                not 28 <= abs(st["ang"]) <= 65:
            return None
        x0, y0 = p[0]
        d = y0 - x0 / math.tan(math.radians(st["ang"])) + float(self.c["cross_offset_mm"])
        return {"dist": d, "deg": float(st["ang"])} if 15 < d < y0 + 10 else None

    async def _corner_turns(self, plan):
        c = self.c
        self.counts["corners"] = self.counts.get("corners", 0) + 1
        legs = plan["legs"]
        desc = ", then ".join(f"{'right' if lg['deg'] > 0 else 'left'} {abs(lg['deg']):.0f}°" for lg in legs)
        self.state, self.msg = "corner", f"corner: {desc}"
        self._tr("corner_plan", msg=f"{self.msg}; corner {plan['y']:.0f} mm ahead"
                 + "".join(f", next after {lg['dist']:.0f} mm" for lg in legs[1:]))
        self._snap("corner")
        y0 = plan["yaw"]
        # IMU headings of the lines: the incoming one (measured), then each turn from it
        head = None if y0 is None or not self.yaw_known else wrap(y0 + plan["in_ang"] * self.yaw_sign)
        slow = min(float(c["speed"]), 35)
        self.line_yaw = head
        start = plan["tr"]
        dist = legs[0]["dist"] + float(c["cross_offset_mm"])
        wig = sq = 0
        while self.travel - start < dist - self._v() * float(c.get("coast_s", 0.08)):
            obs = await self._obs()
            self._odo()
            self._learn_speed(obs)
            if self._obstacle_check(obs):
                await self._obstacle(obs)
                return
            left = dist - float(c["cross_offset_mm"]) - (self._travel_at(obs["t"]) - start)
            wig += len(legs) == 1 and self._half_square(obs, legs[0], left)
            # green squares at the corner itself: it is a crossing, they decide
            sq += any(abs(m["cross_y"] - left) < 60 for m in self._squares(obs))
            if wig >= 2 or sq >= 2:
                self._tr("corner_plan", msg="not a corner: green squares there" if sq >= 2 else "not a corner: a half square, steering through it")
                self.stem_on, self.line_yaw = False, None
                self.state, self.msg = "follow", ""
                return
            if self._stuck_still(obs):
                await self._unstall()
                continue
            # closer = measured better (and a zigzag's next corner may have come into view): update
            y = self._yaw()
            away = head is not None and y is not None and abs(wrap(y - head)) > 40       # something turned it round
            p2 = None if away else self._corner_check(obs, replan=True)
            if p2 == "wiggle" and obs["route"]["bends"][0]["y"] - obs["y_near"] > 30:
                self._tr("corner_plan", msg="not a corner: the line wiggles on (zigzag), steering through it")
                self.stem_on, self.line_yaw = False, None
                self.state, self.msg = "follow", ""
                return
            if isinstance(p2, dict) and p2["legs"][0]["deg"] * legs[0]["deg"] > 0 and \
                    p2["y"] - obs["y_near"] >= 50:
                left = dist - (self.travel - start)
                new_left = p2["legs"][0]["dist"] + float(c["cross_offset_mm"]) - (self.travel - p2["tr"])
                if abs(new_left - left) < 60:
                    if p2.get("gentle") and plan.get("gentle") and (
                            len(p2["legs"]) < len(legs)
                            or (p2["y"] - obs["y_near"] < 90 and p2["legs"][0]["deg"] * p2["legs"][-1]["deg"] < 0)
                            or any(m["deg"] * n["deg"] < 0 for m, n in zip(p2["legs"], legs))):
                        # closer, the second bend of an octagon leaves the picture sideways: it is still there
                        # (and just before that it is measured wrong, even to the other side)
                        p2["legs"], p2["out"] = p2["legs"][:1] + legs[1:], plan["out"]
                    if len(p2["legs"]) != len(legs):
                        self._tr("corner_plan", msg="corner: now " + ", then ".join(
                            f"{'right' if lg['deg'] > 0 else 'left'} {abs(lg['deg']):.0f}°" for lg in p2["legs"])
                            + "".join(f", next after {lg['dist']:.0f} mm" for lg in p2["legs"][1:]))
                    legs, start = p2["legs"], p2["tr"]
                    if head is not None and p2["yaw"] is not None:      # the angles belong to this measurement
                        head = self.line_yaw = wrap(p2["yaw"] + p2["in_ang"] * self.yaw_sign)
                    dist = legs[0]["dist"] + float(c["cross_offset_mm"])
                    plan = p2
            if plan.get("aim") and plan["yaw"] is not None and self.yaw_known:
                # the straight piece in view already bends with the line: drive at the corner point itself
                await self._drive_hold(self._shaped(slow), wrap(plan["yaw"] + self.yaw_sign * max(-25.0, min(25.0,
                                       math.degrees(math.atan2(plan["x"], max(1.0, plan["y"])))))))
                self._tr("hold", msg="straight to the bend", **self._obs_row(obs))
                continue
            await self._steer_stem(obs, speed=slow)          # straight on along the line up to the corner
        await self._stop()
        o = self.obs or {}
        ahead = o.get("line") and o.get("entry") and o.get("solid", 0) >= 0.8 and abs(o["entry_x"]) < 60 and \
            any(e["side"] == "top" for e in o.get("exits") or [])
        seen = self._yaw() if ahead and len(legs) == 1 else None
        i = -1
        while i + 1 < len(legs):
            i += 1
            lg = legs[i]
            if i:
                # the next corner of a zigzag, not seen from here: drive the measured length blind
                s0 = self.travel
                spd = self._shaped(slow)
                while self.travel - s0 < lg["dist"] - self._v() * float(c.get("coast_s", 0.08)):
                    await self._obs()
                    self._odo()
                    await self._drive_hold(spd, head)
                await self._stop()
            deg = lg["deg"]
            y = self._yaw()
            if head is not None and y is not None:
                head = wrap(head + deg * self.yaw_sign)       # the new line's heading
                deg = round(wrap(head - y) * self.yaw_sign, 1)  # turn to it from where the robot points now
            await self._turn(deg)
            self.bend_at = (self.travel, deg)
            if plan.get("gentle") and i < 3 and head is not None:
                # does the line in view bend off again in the part right in front that the camera can't see?
                nb = self._bend_ahead(await self._look(2))
                self._tr("look", **self._obs_row(self.obs))
                nx = legs[i + 1] if i + 1 < len(legs) else None
                if nb and (nx is None or (nx["deg"] * nb["deg"] > 0 and abs(nx["dist"] - nb["dist"]) < 90)):
                    legs = legs[:i + 1] + [nb]
                    self._tr("corner_plan", msg=f"next bend: {nb['deg']:.0f} deg after {nb['dist']:.0f} mm"
                             + (f" (planned {nx['deg']:.0f} after {nx['dist']:.0f})" if nx else ""))
        self.seen_ahead = seen
        self.p.vision.line.reset_track(0)
        o, back = self.obs or {}, 0
        if plan.get("gentle") and o.get("entry") and o.get("leaves") and not o.get("exits") and \
                (o.get("end") or {}).get("y", 1e9) < o["y_near"] + 45:
            # only a stub in view, and it goes off sideways: the next bend is right here, too near to be seen well
            self._tr("look", msg="the line bends off again right in front: backing up a little to see it", **self._obs_row(o))
            back = 70
            await self._drive_mm(-back)
        if plan.get("gentle"):
            self.bend_tr = (self.travel, 1 if legs[-1]["deg"] > 0 else -1)
        if plan.get("gentle") and self.yaw_known and self._yaw() is not None:
            # it stands on the new piece now, but the camera only sees from 17 cm on, and the piece can be
            # shorter (octagon): remember it, or print beside the track is taken for the line
            px, py, h = self.pose
            sa, ca = math.sin(math.radians(h)), math.cos(math.radians(h))
            self.mem = [(px + d * sa, py + d * ca) for d in range(0, int(max(plan["out"], 110)) + 61 + back, 12)]
            # which way it goes on after that is a fair guess only after two bends the same way
            side = (1 if legs[-1]["deg"] > 0 else -1) if len(legs) > 1 and legs[-1]["deg"] * legs[-2]["deg"] > 0 else 0
            self.mem_on, self.mem_side, self.mem_tr = True, side, self.travel
        if len(legs) == 1 and abs(legs[0]["deg"]) == 90 and c.get("cross_learn", True):
            await self._learn_turn_point("R" if legs[0]["deg"] > 0 else "L")
        self.corner_ignore_until = self.travel + 5
        self.stem_on, self.line_yaw = False, None
        self.state, self.msg = "follow", ""

    # ------------------------------------------------------------------ gaps / lost
    async def _gap(self):
        c = self.c
        self.counts["gaps"] = self.counts.get("gaps", 0) + 1
        self.state, self.msg = "gap", "line ended: straight on"
        self._mem_reset()
        self._snap("gap")
        at = self.travel                                      # where it saw the line end
        tr, side = self.bend_tr
        if self.travel - tr < 260:
            # just behind a 45 deg bend and nothing in view: rather another bend in the part the camera can't see
            # (octagon) than a gap. Look there first, then to the other side, before driving on
            self.bend_tr = (-1e9, 0)
            self._tr("gap", msg="nothing in view behind the bend: looking left and right")
            far = max(0.0, self.travel - tr)
            for deg in (0, None, side * 40, -side * 80):
                if deg:
                    await self._turn(deg)
                else:                                         # first to the bend, then on back until the floor right behind
                    k = min(130.0, far)                       # it comes into view (a red strip, the next bend)
                    await self._drive_mm(-k if deg == 0 else k - far - 120)
                self.p.vision.line.reset_track(0)
                for _ in range(4):
                    obs = await self._obs()
                    self._odo()
                    self._goal_check(obs)
                if self._found(obs) and obs.get("solid", 0) >= 0.6 or self.red:
                    self.state, self.msg = "follow", ""
                    self._tr("found", msg="line in view again")
                    return
            await self._turn(side * 40)
            self.turn_tr = -1e9
        if self.travel - self.turn_tr < 40:
            # nothing (or only the end of a line) right after a turn: the end of the line (or the red strip) may lie in the ~19 cm the
            # camera can't see. Back up a bit and look before driving on blind
            self.turn_tr = -1e9
            seen, self.seen_ahead = self.seen_ahead, None
            self._tr("gap", msg="no line ahead after the turn: backing up to look")
            await self._drive_mm(-120)
            for _ in range(4):
                obs = await self._obs()
                self._odo()
                self._goal_check(obs)
            if self._found(obs) or self.red:
                self.state, self.msg = "follow", ""
                self._tr("found", msg="line in view again")
                return
            y = self._yaw()
            if seen is not None and y is not None:
                # a short step in the line: before the turn its next piece was in view straight ahead
                self._tr("gap", msg="turning back to the line seen before the corner")
                await self._drive_mm(120)
                await self._turn(round(wrap(seen - y) * self.yaw_sign, 1))
                self.p.vision.line.reset_track(0)
                obs = await self._look(3)
                if self._found(obs):
                    self.turn_tr = -1e9
                    self.state, self.msg = "follow", ""
                    self._tr("found", msg="line in view again")
                    return
        y = self._yaw()
        hold = None if y is None else y + self.last_ang * self.yaw_sign
        start = max(at, self.travel)
        spd = self._shaped(c["gap_speed"])
        self._tr("gap", msg=f"hold {hold}")
        while self.travel - start < float(c["gap_mm"]):
            obs = await self._obs()
            self._odo()
            if self._goal_check(obs):
                await self._goal()
            if self._silver_check(obs):
                await self._silver()
                return
            if self._obstacle_check(obs):
                await self._obstacle(obs)                   # the "line end" was an obstacle hiding it
                return
            cont = obs.get("exits") or (obs.get("end") and obs["end"]["y"] > obs["y_near"] + 90)
            if obs["line"] and obs.get("entry") and cont:
                self.state, self.msg = "follow", ""
                self._tr("found", msg="line again after the gap")
                return
            nr = obs.get("near")
            if obs["line"] and nr and abs(nr["x"]) < 130 and nr["y"] < 320 and nr["len"] > 25:
                await self._steer(obs)
                continue
            await self._drive_hold(spd, hold)
        await self._search()

    def _after_bend(self, side):
        """Right after a planned bend of about 45 deg to that side (octagon)."""
        t, d = self.bend_at
        return 30 <= d * (side or 0) <= 65 and 0 <= self.travel - t < 200

    async def _corner(self, side, skip=0):
        """The line went out of view while turning (sharp bend): keep turning that way. skip = degrees to
        turn before believing anything: what is in view now isn't the line."""
        c = self.c
        self.state, self.msg = "follow", "sharp bend: turning to find the line"
        self._tr("corner", msg=self.msg)
        y0 = self._yaw()
        t0 = time.time()
        p = self._shaped(c["pivot_pct"])
        after = self._after_bend(side)
        self._mem_reset()
        seen = None                                            # heading at which a clear line was in view before the turn
        far, sides = None, 1                                   # heading at which only a piece of line farther off was in view
        while time.time() - t0 < 5.0 * sides:                  # (the tracks turn only ~35 deg/s on the spot)
            obs = await self._obs()
            self._odo()
            self._tr("corner", **self._obs_row(obs))
            if not obs.get("entry"):
                self.p.vision.line.reset_track(0)              # not where it was seen last: it may come in anywhere now
            # the line comes in from the side it turns to; what lies on the other side is something else
            x = obs.get("entry_x") if obs.get("entry") else (obs.get("near") or {}).get("x")
            y = self._yaw()
            fresh = not skip or y0 is None or y is None or abs(wrap(y - y0)) >= skip
            if sides > 1 and y is not None:
                fresh = wrap(y - y0) * side * self.yaw_sign > 0       # back past where it stood: only now the other side
            # (it surely left the picture on that side: then it comes in from there, or it is clearly tape;
            # printed letters reach 0.83)
            sol = obs.get("solid", 1)
            lim = -25 if not skip or sol >= 0.9 else 10 if sol >= 0.65 else 1e9
            if skip and not fresh and obs.get("entry") and sol >= 0.9 and self._found(obs) and abs(obs["entry_x"]) < 60:
                seen = y
            e = obs.get("end")
            if fresh and e and obs.get("entry") and sol >= 0.75 and e["y"] - obs["y_near"] >= 25 and abs(obs["entry_x"]) < 40 and \
                    not self._own_way(obs):
                seen = y                                      # a short bit of line straight ahead: if nothing better comes
            if seen is not None and abs(wrap(y - y0)) > 100:
                # nothing that way: the line in view before was the right one after all (it cut across a step)
                await self._stop()
                self._tr("corner", msg="nothing there: turning back to the line seen before")
                await self._turn(round(wrap(seen - y) * self.yaw_sign, 1))
                self.p.vision.line.reset_track(0)
                if not self._found(await self._look(3)):
                    await self._drive_mm(-100)                # (its other end, or the goal strip, may be too near to be seen)
                    for _ in range(4):
                        obs = await self._obs()
                        self._odo()
                        self._goal_check(obs)
                    if not self._found(obs) and not self.red:
                        break
                self.state, self.msg = "follow", ""
                return
            if fresh and self._found(obs) and (x is None or x * side >= lim):
                # right after a planned bend to the same side (an octagon with a 90 deg corner behind it) the line comes in
                # 58 to 79 mm out on that side, every time in the runs of Dec 29 to 31; twice it took the dashed line
                # behind it instead, which lay at -18 and -20 mm
                away = bool(after and sides == 1 and x is not None and x * side < 40 and y is not None and y0 is not None and
                            abs(wrap(y - y0)) < 75)
                if not away and (obs.get("entry") or y is None or y0 is None or obs["near"]["y"] < obs["y_near"] + 60):
                    await self._stop()
                    self.state, self.msg = "follow", ""
                    return
                # a piece of line that begins only far ahead: rather another part of the course (Dec 29, 23:53: the
                # dashed line behind the octagon). The line it was on comes in near the robot: turn on, that one only
                # if there is nothing better on either side
                if far is None:
                    far = y
                    self._tr("corner", msg="that line lies straight ahead right after a bend: another one, turning on" if away else
                             f"that line begins only {obs['near']['y']:.0f} mm ahead: another one, turning on")
            if far is not None and seen is None and y is not None and wrap(y - y0) * side * self.yaw_sign > 105:
                if sides == 1:
                    sides, side, skip = 3, -side, 0
                    self._tr("corner", msg="nothing better that way: looking on the other side")
                else:
                    await self._stop()
                    self._tr("corner", msg="nothing better: turning to the line farther off")
                    await self._turn(round(wrap(far - y) * self.yaw_sign, 1))
                    self.p.vision.line.reset_track(0)
                    self.state, self.msg = "follow", ""
                    return
            y = self._yaw()
            if y0 is not None and y is not None and self.yaw_known and abs(wrap(y - y0)) > 150:
                break
            await self._drive(side * p, -side * p)
        await self._stop()
        await self._search()

    def _found(self, obs):
        if not obs["line"]:
            return False
        if obs.get("solid", 1) < 0.5:
            return False                                      # printed letters or a tile seam, not the tape
        if self._own_way(obs):
            if not self.own_seen:
                self._tr("own_way", msg="line in view is the one I came along: looking on")
            self.own_seen = True
            return False
        if obs.get("entry"):
            return bool(obs.get("exits")) or (obs.get("end") and obs["end"]["y"] > obs["y_near"] + 60)
        nr = obs.get("near")
        return bool(nr and nr["d"] < 260 and nr["len"] > 30)

    async def _look(self, n=2):
        obs = None
        for _ in range(n):
            obs = await self._obs()
        return obs

    async def _search(self):
        c = self.c
        self.counts["lost"] = self.counts.get("lost", 0) + 1
        self.state, self.msg = "search", "line lost: looking around"
        self._snap("lost")
        await self._stop()
        side = 1 if (self.prev_alpha or self.last_ang or 0) >= 0 else -1
        if await self._back_to_line():
            return
        self.state, self.msg = "search", "line lost: looking around"
        step = 30
        n = max(1, int(round(float(c["search_deg"]) / step)))
        for attempt in range(2):
            pos = 0
            plan = [side] * n + [-side] * (2 * n) + [side] * n
            if self.c.get("own_way", True) and len(self.trail) >= 6 and self.yaw_known:
                plan = [side] * n + [-side] * (12 + n - 1)    # all round: the way it came is known and isn't taken
            for d in plan:
                obs = await self._look()
                if self._found(obs):
                    break
                await self._turn(d * step)
                pos += d
            else:
                obs = await self._look()
            if self._found(obs):
                self.p.vision.line.reset_track(obs["entry_x"] if obs.get("entry") else 0)
                self.state, self.msg = "follow", ""
                self._tr("found", msg="line found again")
                return
            if attempt == 0:
                self.state, self.msg = "search", "line lost: backing up"
                await self._drive_mm(-float(c["lost_back_mm"]))
        await self._stop()
        self.state, self.msg = "lost", "line lost: lack of progress. Put me on the checkpoint, switch 1 off and on"
        self._snap("gave_up")
        raise Abort(self.msg)

    # ------------------------------------------------------------------ goal
    def _same_way(self, hist, obs, max_age):
        """Keep sightings that are recent and seen while heading the same way as now
        (their position is only predicted from the distance driven straight on)."""
        yaw = self._yaw()
        return [x for x in hist if obs["t"] - x[0] < max_age and
                (yaw is None or x[3] is None or abs(wrap(yaw - x[3])) < 25)]

    def _green_cross_y(self, obs):
        """How far ahead a green crossing is (it will be turned at), or None."""
        ys = [m["cross_y"] for m in self._squares(obs)]
        ys += [x["cross"] - (self.travel - x["travel"]) for x in self.mk]
        return min(ys) if ys else None

    def _goal_check(self, obs):
        r = obs.get("red")
        # green first: a red strip at or beyond a green crossing is on another way (or after the turn)
        cy = self._green_cross_y(obs)
        if cy is not None:
            if r and r["y"] >= cy - 20:
                if obs["t"] - getattr(self, "red_skip_log", 0) > 1.0:
                    self.red_skip_log = obs["t"]
                    self._tr("red_skip", msg=f"red strip {r['y']:.0f} mm ahead ignored: green crossing first ({cy:.0f} mm)")
                r = None
            self.red = [x for x in self.red if x[2] - (self.travel - x[1]) < cy - 20]
        if r:
            self.red.append((obs["t"], self._travel_at(obs["t"]), r["y"], self._yaw()))
        self.red = self._same_way(self.red, obs, 2.0)
        if len(self.red) < 3:
            return False
        t, tr, y, _ = self.red[-1]
        pred = y - (self.travel - tr)
        hit = pred <= float(self.c["goal_stop_mm"]) or \
            (obs["t"] - t > 0.3 and pred <= obs["y_near"] and y <= obs["y_near"] + 100)
        if hit:
            self._tr("goal_seen", msg=f"red seen {len(self.red)}x, last at {y:.0f} mm {obs['t'] - t:.2f} s ago, now ~{pred:.0f} mm")
        return hit

    def _beeps(self, notes):
        """Play (hz, ms) notes on the buzzer in the background (Beeps setting)."""
        if not self.c.get("beeps", True):
            return

        async def play():
            for hz, ms in notes:
                await self.p.link.request(f"BEEP {hz} {ms}", retries=0)
                await asyncio.sleep(ms / 1000 + 0.04)
        asyncio.get_running_loop().create_task(play())

    async def _goal(self):
        c = self.c
        self._beeps([(1000, 150), (1500, 350)])          # red strip: low-high
        # the strip left the picture at the bottom: drive the last bit blind
        t, tr, y, _ = self.red[-1]
        rest = min(150.0, y - (self.travel - tr) - float(c["goal_stop_mm"]))
        if rest > 5:
            await self._drive_mm(rest, speed=min(float(c["speed"]), 35), frames=False)
        await self._stop()
        self.state, self.msg = "goal", f"red strip: stopped for {c['goal_wait_s']:.0f} s"
        self._snap("goal")
        self._tr("goal")
        await self._req("LEDMODE rainbow")
        end = time.time() + float(c["goal_wait_s"])
        while time.time() < end:
            await asyncio.sleep(0.1)
        self.state, self.msg = "finished", f"goal reached in {time.time() - self.t0:.0f} s"
        raise Finished()

    # ------------------------------------------------------------------ obstacle
    def _obstacle_check(self, obs):
        c = self.c
        ob = obs.get("obstacle")
        t = self._tilt()
        self.obst_h = [x for x in self.obst_h if obs["t"] - x[0] < 1.0]
        if not ob or (t is not None and abs(t) > c["ramp_deg"] / 2) or abs(self.prev_alpha or 0) > 35:
            self.obst_n = 0
            return False
        if ob["d"] > float(c["obst_mm"]):
            self.obst_n = 0
            return False
        kind = ob.get("kind", "obstacle")
        # decided by the line (or by width) a moment ago, now only by colour (too close to see the
        # floor in front of it): keep the better decision
        sure = ob.get("line_in") is not None or kind == "wall" and "wide" in ob.get("why", "")
        last = getattr(self, "obst_kind", None)
        if not sure and last and obs["t"] - last[0] < 0.8:
            kind = last[1]
        elif sure:
            self.obst_kind = (obs["t"], kind)
        if kind != "obstacle":
            self.obst_n = 0
            if obs["t"] - getattr(self, "obst_logged", 0) > 1.0:
                self.obst_logged = obs["t"]
                self._tr("wall", msg=f"{kind} {ob['d']:.0f} mm ahead ignored: {ob.get('why', '')} "
                                     f"(width {ob.get('width')}, sat {ob.get('sat')}, line {ob.get('line_in')})")
            return False
        self.obst_n += 1
        if (ob.get("width") or 0) >= 60 and ob.get("n", 0) >= 40:
            return self.obst_n >= 2
        # few points: often only noise of the depth camera, which stays put in the picture. A real thing
        # comes closer as the robot drives: go round it only when it does
        h = self.obst_h
        h.append((obs["t"], self._travel_at(obs["t"]), ob["d"]))
        drv, came = h[-1][1] - h[0][1], h[0][2] - h[-1][2]
        if len(h) >= 4 and drv >= 25 and 0.5 * drv <= came <= 2.0 * drv:
            return True
        if obs["t"] - getattr(self, "obst_logged", 0) > 1.0:
            self.obst_logged = obs["t"]
            self._tr("obst_small", msg=f"something small {ob['d']:.0f} mm ahead (width {ob.get('width')}, {ob.get('n')} points): "
                                       "watching if it comes closer")
        return False

    def _way_round(self, obs, sg):
        """How far out and past the block so that the whole robot clears it: its nose reaches front_mm ahead
        of the turning centre and it is 2 x half_mm wide. The settings are the least it drives."""
        c, ob = self.c, obs["obstacle"]
        half, room = float(c.get("half_mm", 100)), 40.0
        out, past = float(c["obst_out_mm"]), float(c["obst_pass_mm"])
        w = min(200.0, max(120.0, max(ob.get("width") or 0, ob.get("ox1", 0) - ob.get("ox0", 0))))  # its depth can't be seen: as deep as wide
        edge = ob.get("ox1", 60) if sg > 0 else -ob.get("ox0", -60)            # how far it reaches on that side
        if w > 130:
            edge += 25                                                         # its far corner is often hidden: measured short
        out = max(out, min(350.0, edge + half + room))
        past = max(past, float(c["front_mm"]) + max(0.0, ob["d"]) + w + half + room)
        st = obs.get("stem") or {}
        a = st["ang"] if st.get("len", 0) >= 60 and abs(st.get("ang", 90)) <= 20 else 0.0
        return out, past, round(90 * sg + a, 1)                               # square to the line, not to where it points

    async def _obstacle(self, obs):
        c = self.c
        self.counts["obstacles"] = self.counts.get("obstacles", 0) + 1
        self.obst_tr = self.travel                            # (no way straight back to the line from behind it)
        await self._stop()
        side = c.get("obst_side", "auto")
        if side == "auto":
            fr = obs.get("free") or {"L": 0, "R": 0}
            side = "left" if fr["L"] < fr["R"] else "right"
        sg = 1 if side == "right" else -1
        self.state, self.msg = "obstacle", f"obstacle {obs['obstacle']['d']:.0f} mm ahead: going round on the {side}"
        self._snap("obstacle")
        ob = obs["obstacle"]
        self._tr("obstacle", msg=f"{self.msg} ({ob.get('why', '')}: width {ob.get('width')}, sat {ob.get('sat')}, "
                                 f"line {ob.get('line_in')}, {ob.get('n')} points)")
        out, past, first = self._way_round(obs, sg)
        self._tr("obst_way", msg=f"{out:.0f} mm out, {past:.0f} mm past it (settings {c['obst_out_mm']:.0f}, {c['obst_pass_mm']:.0f}; "
                                 f"it reaches from {obs['obstacle'].get('ox0')} to {obs['obstacle'].get('ox1')} mm)")
        await self._turn(first)
        await self._drive_mm(out)
        await self._turn(-90 * sg)
        await self._drive_mm(past)
        await self._turn(-90 * sg)
        self.msg = "back to the line"
        found = await self._drive_mm(max(float(c["obst_back_mm"]), out + 150),
                                     until=lambda o: o["line"] and (o.get("entry") or
                                                                    (o.get("near") and o["near"]["y"] < o["y_near"] + 50)))
        if found is None:
            await self._turn(90 * sg)
            await self._search()
            return
        # put the turning centre on the line, then turn back along it
        ly = obs_y = (found["near"]["y"] if not found.get("entry") and found.get("near") else found["y_near"] + 15)
        await self._drive_mm(obs_y + 5)
        await self._turn(90 * sg)
        self.p.vision.line.reset_track(0)
        self.green_ignore_until = self.travel + 80
        self.obst_n = 0
        self.state, self.msg = "follow", ""
        self._tr("obstacle_done", msg=f"line at {ly:.0f} mm")

    # ------------------------------------------------------------------ evacuation zone
    def _silver_check(self, obs):
        c = self.c
        if c.get("evac", "try") == "off" or self.travel < self.silver_block_until:
            return False
        s = obs.get("silver")
        line_goes_on = any(e["side"] == "top" for e in obs.get("exits", []))
        end = obs.get("end")
        # the line must end right at the grey band (the silver strip is where the line stops)
        at_end = end is not None and not end.get("edge") and s is not None and \
            s["y_far"] >= end["y"] - 15 and s["y"] - end["y"] < 60
        if s and not line_goes_on and at_end:
            self.sil.append((obs["t"], self._travel_at(obs["t"]), s["y"], self._yaw()))
        self.sil = self._same_way(self.sil, obs, 1.5)
        if len(self.sil) < 3:
            return False
        t, tr, y, _ = self.sil[-1]
        return y - (self.travel - tr) <= obs["y_near"] + 30

    async def _silver(self):
        if self.c.get("evac") == "stop":
            t, tr, y, _ = self.sil[-1]
            rest = min(150.0, y - (self.travel - tr) + 20)
            if rest > 5:
                await self._drive_mm(rest, frames=False)
            await self._stop()
            self.state, self.msg = "finished", "evacuation zone reached (evac = stop)"
            self._snap("silver")
            raise Finished()
        await self._evac()

    async def _evac(self):
        """FIRST VERSION, UNTESTED on the real field."""
        c = self.c
        self.state, self.msg = "evac", "evacuation zone: going in"
        self._snap("evac")
        self._tr("evac")
        self.evac_in = (self._yaw(), self.pose[:2])               # the way in: that line must not be taken as the exit
        await self._drive_mm(float(c["evac_enter_mm"]), frames=False)
        end = time.time() + float(c["evac_time_s"])
        co = self.p.collector
        if self.p.cfg["collect"].get("pickup") and not co.untaught_poses():
            await self._rescue(end)
        else:
            self.note = "evacuation: no victims (teach the pickup spot and the arm poses first)"
        await self._evac_exit()

    async def _rescue(self, end):
        co = self.p.collector
        v = self.p.vision
        done = {"silver": 0, "black": 0}
        poses = self.p.cfg.get("poses", {})
        if poses.get("cam_collect", {}).get("taught"):
            await co.pose("cam_collect")
        v.mode = "balls"
        turned = 0
        moves = 0
        try:
            while time.time() < end and (done["silver"] < 2 or done["black"] < 1):
                await asyncio.sleep(0.5)
                want = "silver" if done["silver"] < 2 else "black"
                targets, _ = v.targets()
                pick = [t for t in targets if t["color"] == want or (want == "silver" and t["color"] == "grey")]
                if not pick:
                    if turned >= 360:
                        if moves >= 3:
                            break
                        turned = 0
                        moves += 1
                        self.msg = "no victims in view: moving on"
                        await self._drive_mm(250, frames=False)
                    else:
                        self.msg = f"looking for a {want} victim"
                        await self._turn(30)
                        turned += 30
                    continue
                t = pick[0]
                self.msg = f"collecting a {want} victim (#{t['id']})"
                ok, why = await co.start(t["id"], "collect")
                if not ok:
                    self.note = f"collect: {why}"
                    await self._turn(30)
                    continue
                while co.active():
                    await asyncio.sleep(0.1)
                if co.state != "done":
                    self.note = f"collect: {co.state} {co.msg}"
                    continue
                if await self._deposit(want):
                    done[want] += 1
                turned = 0
        finally:
            if co.active():
                await co.abort("evacuation time over")
            v.mode = "line"
            self.state = "evac"

    async def _deposit(self, colour):
        """Bring the victim to its corner: green triangle (silver) / red triangle (black)."""
        import cv2
        import numpy as np
        c = self.c
        v = self.p.vision
        self.msg = f"looking for the {'green' if colour == 'silver' else 'red'} corner"
        for _ in range(13):
            await asyncio.sleep(0.3)
            s = v.snapshot()
            if s is None:
                continue
            hsv = cv2.cvtColor(s["bgr"], cv2.COLOR_BGR2HSV)
            if colour == "silver":
                m = cv2.inRange(hsv, (35, 60, 35), (95, 255, 255))
            else:
                m = cv2.inRange(hsv, (0, 90, 50), (8, 255, 255)) | cv2.inRange(hsv, (170, 90, 50), (180, 255, 255))
            if m.mean() / 255 < 0.015:
                await self._turn(30)
                continue
            ys, xs = np.nonzero(m)
            fx, cx = s["K"][0], s["K"][2]
            ang = math.degrees(math.atan2(float(np.median(xs)) - cx, fx))
            if abs(ang) > 5:
                await self._turn(ang)
            self.msg = "driving to the corner"
            for _ in range(60):                          # max ~ 3 s
                s = v.snapshot()
                hsv = cv2.cvtColor(s["bgr"], cv2.COLOR_BGR2HSV)
                if colour == "silver":
                    m = cv2.inRange(hsv, (35, 60, 35), (95, 255, 255))
                else:
                    m = cv2.inRange(hsv, (0, 90, 50), (8, 255, 255)) | cv2.inRange(hsv, (170, 90, 50), (180, 255, 255))
                h = m.shape[0]
                if m[int(h * 0.8):].mean() / 255 > 0.25:     # fills the bottom of the picture: there
                    break
                sp = self._shaped(c["gap_speed"])
                await self._drive(sp, sp)
                await asyncio.sleep(0.05)
            await self._stop()
            self.msg = "releasing the victim"
            for step in c.get("release", []):
                if "pose" in step:
                    await self.p.collector.pose(step["pose"])
                elif "wait" in step:
                    await asyncio.sleep(int(step["wait"]) / 1000)
            await self._drive_mm(-150, frames=False)
            return True
        return False

    def _way_in(self):
        """Looking back at the line it came in on? It looks like an exit, but leads back to the start."""
        y = self._yaw()
        yin, _ = getattr(self, "evac_in", (None, None))
        return y is not None and yin is not None and abs(wrap(y - yin)) > 180 - 50

    async def _evac_exit(self):
        self.state, self.msg = "evac", "looking for the exit line"
        poses = self.p.cfg.get("poses", {})
        if poses.get("arm_line", {}).get("taught"):           # arm back where it rides during line following
            await self.p.collector.pose("arm_line", wait=True)
        if poses.get("cam_line", {}).get("taught"):
            await self.p.collector.pose("cam_line")
        self.p.vision.mode = "line"
        self.p.vision.line.reset_track(0)
        await asyncio.sleep(0.3)
        for loop in range(3):
            for k in range(12):
                obs = await self._look()
                if self._found(obs) and self._way_in():
                    self._tr("evac", msg="line ignored: that is the way it came in")
                elif self._found(obs) and not obs.get("silver"):
                    self.silver_block_until = self.travel + 1500
                    self.green_ignore_until = self.travel + 100
                    self.state, self.msg = "follow", "out of the evacuation zone"
                    return
                y, yin = self._yaw(), getattr(self, "evac_in", (None,))[0]
                deg = 30.0
                if y is not None and yin is not None and self.yaw_known:
                    # to the next of 12 headings counted from the way in: small errors don't add up
                    e = wrap(yin + (k + 1) * 30 * self.yaw_sign - y) * self.yaw_sign
                    deg = round(e, 1) if 5 < e < 60 else 30.0
                await self._turn(deg)
            await self._drive_mm(300, frames=False)
        raise Abort("evacuation zone: exit not found")
