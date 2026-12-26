#!/usr/bin/env python3
"""
HTFMORT beat finder: listens to every song once and writes down where its beats are, how loud each part is and what
kind of song it is. With that the face on the robot's screen (and the LED strip, if you want) dances to the real music.

Nothing is taken from the name of a song: everything comes from the sound itself, so your own uploads work too.
One song is examined once, in a second program with low priority (never during a run), and kept in music/beats.

    analyse()  sound -> beats, 8 frequency bands, energy, character
    Beats      the library: which songs are examined, who gets which dance and colours
    Dancer     while a song plays: the lines for the STM32 ("FM", "FK", "FV", see firmware/include/beat.h)
"""
import json
import logging
import math
import os
import pathlib
import subprocess
import sys
import threading
import time
import zlib

try:
    import numpy as np
except ImportError:
    np = None

log = logging.getLogger("beats")
VERSION = 1                                # another number: every song is examined again
RATE = 44100
HOP = 441                                  # 10 ms
WIN = 1024
FPS = RATE // HOP                          # 100 pictures of the sound a second
BANDS = 8                                  # for the bars on the screen
LFPS = 25                                  # and their pictures a second

# The dances, in the order of the firmware (enum Dance in beat.h)
DANCES = ["bounce", "headbang", "cool", "sway", "robot", "stars", "gym", "hands", "singer", "party"]
# Two colours for each song: eyes, lights and LED strip. The colours of the menu and the web page.
PALETTES = [("3fe6d4", "ff6fa8"), ("ffb81f", "ff2b4e"), ("9d7bff", "3fe6d4"), ("ff6fa8", "9d7bff"), ("54e08a", "ffd23a"), ("5aa9ff", "ff8a3d"),
            ("ff2b4e", "5aa9ff"), ("ffd23a", "9d7bff"), ("ff8a3d", "3fe6d4"), ("5aa9ff", "54e08a"), ("ff6fa8", "ffb81f"), ("54e08a", "ff2b4e")]


# ------------------------------------------------------------------ the sound ---
def _filters(edges):
    """Triangles over the frequencies: one row per band."""
    hz = np.fft.rfftfreq(WIN, 1 / RATE)
    f = np.zeros((len(edges) - 2, len(hz)), np.float32)
    for i in range(len(edges) - 2):
        a, b, c = edges[i:i + 3]
        f[i] = np.clip(np.minimum((hz - a) / (b - a), (c - hz) / (c - b)), 0, None)
    return f


def _spectrum(x):
    """24 bands from 100 Hz to 11 kHz, 100 times a second."""
    w = np.hanning(WIN).astype(np.float32)
    fb = _filters(np.geomspace(90, 12500, 26)).T
    n = max(1, (len(x) - WIN) // HOP + 1)
    out = np.zeros((n, 24), np.float32)
    for a in range(0, n, 2048):                            # in pieces: a long song needs little memory
        b = min(n, a + 2048)
        s = np.asarray(x[a * HOP:(b - 1) * HOP + WIN])
        s = s.astype(np.float32) / 32768 if s.dtype == np.int16 else s.astype(np.float32)
        if len(s) < WIN:
            s = np.pad(s, (0, WIN - len(s)))
        v = np.lib.stride_tricks.sliding_window_view(s, WIN)[::HOP][:b - a]
        m = np.abs(np.fft.rfft(v * w, axis=1)).astype(np.float32)
        out[a:b] = (m * m) @ fb
    return out


def _mean(x, n):
    """Sliding average."""
    n = max(1, int(n)) | 1
    c = np.cumsum(np.concatenate([[0.0], np.pad(x.astype(np.float64), n // 2, "edge")]))
    return ((c[n:] - c[:-n]) / n)[:len(x)].astype(np.float32)


def _like(bpm):
    """People tap near 2 beats a second."""
    return np.exp(-0.5 * (np.log2(bpm / 116) / 0.65) ** 2)


def _tempo(o):
    """The most likely speed (beats per minute) from the rhythm of the onsets, those it is often mixed up with, and how regular it is."""
    n = len(o)
    f = np.fft.rfft(o - o.mean(), 2 * n)
    ac = np.fft.irfft(f * np.conj(f))[:n]
    ac = ac / (ac[0] + 1e-9) * (n / np.maximum(n - np.arange(n), n * 0.3))
    bpm = np.arange(60, 200, 0.2)
    lag = 60 * FPS / bpm
    at = lambda k: np.interp(np.minimum(lag * k, n - 1), np.arange(n), ac)
    s = (at(1) + 0.6 * at(2) + 0.5 * at(4) + 0.25 * at(3) + 0.25 * at(8)) * _like(bpm)
    i = int(np.argmax(s))
    v = float(bpm[i])
    return [v] + [v * k for k in (1.5, 1 / 1.5, 2, 0.5) if 62 <= v * k <= 195], float(at(1)[i])


def _best(o):
    """Tries the likely speeds: the right one has a strong onset on every beat, not only on every second one."""
    cand, sure = _tempo(o)
    top = np.percentile(o, 98) + 1e-9
    best = None
    for bpm in cand:
        b = _track(o, bpm)
        if len(b) < 4:
            continue
        v = np.clip(np.stack([o[np.clip(b + k, 0, len(o) - 1)] for k in range(-3, 4)]).max(0) / top, 0, 1)
        g = np.diff(b)
        q = float(v.mean()) * float(_like(bpm)) ** 0.6 * max(0.1, 1 - 3 * float(g.std() / g.mean()))
        if best is None or q > best[0]:
            best = (q, bpm, b)
    return (best[1], sure, best[2]) if best else (120.0, 0.0, np.zeros(0, int))


def _track(o, bpm):
    """The beats themselves: the best chain of onsets with about this distance (Ellis 2007)."""
    p = 60 * FPS / bpm
    k = np.exp(-0.5 * (np.arange(-int(p), int(p) + 1) * 32 / p) ** 2)
    loc = np.convolve(o, k, "same")
    loc = loc / (loc.std() + 1e-9)
    lo, hi = int(round(2 * p)), max(1, int(round(p / 2)))
    d = np.arange(-lo, -hi + 1)
    cost = -110 * np.log(-d / p) ** 2
    n = len(o)
    score, back = np.zeros(n), np.full(n, -1)
    first = True
    for t in range(n):
        a = t - lo
        if t - hi < 0:
            score[t] = loc[t]
            continue
        c = cost[max(0, -a):] + score[max(0, a):t - hi + 1]
        j = int(np.argmax(c))
        if first and loc[t] < 0.01 * loc.max():
            score[t] = loc[t]
            continue
        first = False
        score[t] = loc[t] + c[j]
        back[t] = max(0, a) + j
    tail = np.arange(max(0, n - int(1.5 * p)), n)
    t = int(tail[np.argmax(score[tail])])
    out = []
    while t >= 0:
        out.append(t)
        t = back[t]
    return np.array(out[::-1])


def analyse(x):
    """x: int16 or float samples, mono, 44.1 kHz. Returns a dict with arrays and "meta"."""
    e = _spectrum(x)
    n = len(e)
    ref = float(np.percentile(e.sum(1), 98)) / 24 + 1e-9
    lg = np.log1p(e / ref * 300)
    # ---- onsets: where the sound suddenly gets louder in any band
    up = np.zeros_like(lg)
    up[2:] = np.maximum(lg[2:] - lg[:-2], 0)
    flux = up.sum(1)
    low = up[:, :7].sum(1)
    o = np.maximum(flux - _mean(flux, 0.7 * FPS), 0)
    o = o / (o.std() + 1e-9)
    bpm, sure, beats = _best(o)
    dur = len(x) / RATE
    if len(beats) < 4:                                      # hardly any sound: a steady 2 beats a second
        bpm, sure, beats = 120.0, 0.0, np.arange(0, max(n, 60), FPS // 2)
    beats = np.minimum(beats, n - 1)
    gaps = np.diff(beats)
    bpm = float(60 * FPS / np.median(gaps)) if len(gaps) < 8 else float(60 * FPS * len(gaps) / (beats[-1] - beats[0]))
    # ---- before the first and after the last beat it goes on at the same speed
    p = 60 * FPS / bpm
    pre = np.arange(beats[0] - p, 0, -p)[::-1]
    post = np.arange(beats[-1] + p, n, p)
    beats = np.concatenate([pre, beats, post])
    ib = np.clip(np.round(beats).astype(int), 0, n - 1)
    # ---- how strong every beat is
    near = np.stack([o[np.clip(ib + k, 0, n - 1)] for k in range(-3, 4)]).max(0)
    q = float(np.percentile(near, 85)) + 1e-9
    strong = np.clip(near / q, 0, 1)
    # ---- the "one" of every bar: more bass and more change
    lowb = np.stack([low[np.clip(ib + k, 0, n - 1)] for k in range(-3, 4)]).max(0)
    lb = _mean(lg.mean(1), p)
    chord = np.array([np.abs(lg[min(n - 1, i + 5):i + int(p)].mean(0) - lg[max(0, i - int(p)):max(1, i - 4)].mean(0)).sum() if 0 < i < n - 8 else 0 for i in ib])
    z = lambda v: (v - v.mean()) / (v.std() + 1e-9)
    s = z(lowb) + 0.5 * z(near) + 0.8 * z(chord)
    one = int(np.argmax([s[k::4].mean() for k in range(4)])) if len(s) >= 8 else 0
    # ---- energy of every part, 0 .. 100: loudness and how much happens
    db = 10 * np.log10(_mean(e.sum(1), 2 * p) + 1e-9)
    loud = np.clip((db - (np.percentile(db, 95) - 14)) / 14, 0, 1)
    busy = _mean(flux, 4 * p)
    busy = np.clip(busy / (np.percentile(busy, 92) + 1e-9), 0, 1)
    energy = 0.55 * loud + 0.45 * busy
    # ---- the bars: 8 bands, 25 times a second, each compared with its own loudest moments
    g = e[:n // (FPS // LFPS) * (FPS // LFPS)].reshape(-1, FPS // LFPS, 24).max(1) if n >= 8 else e[:1]
    g = np.stack([v.sum(1) for v in np.array_split(g, BANDS, axis=1)], 1)
    top = np.percentile(g, 97, axis=0) + g.max() * 1e-4
    lev = np.clip(1 + np.log10(g / top + 1e-9) / 2.2, 0, 1) ** 1.6
    # ---- character
    w = e.mean(0)
    bright = float((np.arange(24) * w ** 0.5).sum() / (w ** 0.5).sum() / 23)
    peaks = (o[1:-1] > o[:-2]) & (o[1:-1] >= o[2:]) & (o[1:-1] > 1.0)
    dens = float(peaks.sum() / max(1.0, dur))
    punch = float(near.mean() / (o.mean() + 1e-9))
    held = float(np.mean(e.max(1) / (e.sum(1) + 1e-9)))     # one clear tone: a melody without drums
    meta = {"v": VERSION, "len": round(dur, 2), "bpm": round(bpm, 2), "sure": round(sure, 3), "one": one, "bright": round(bright, 3), "dens": round(dens, 2),
            "punch": round(punch, 2), "tone": round(held, 3), "energy": round(float(energy.mean()), 3),
            "seed": zlib.crc32((np.round(lg[::50, ::3], 1) * 10).astype(np.int16).tobytes()) & 0xFFFF}
    return {"beats": (beats * HOP / RATE + WIN / 2 / RATE).astype(np.float32), "strong": (strong * 100).astype(np.uint8),
            "energy": (energy[ib] * 100).astype(np.uint8), "bands": (lev * 255).astype(np.uint8), "meta": meta}


def scores(m):
    """How well every dance fits to a song, from its character."""
    c = lambda v, a, b: max(0.0, min(1.0, (v - a) / (b - a)))
    fast, slow = c(m["bpm"], 105, 150), c(m["bpm"], 105, 72)
    hit, bright, full, tone = c(m["punch"], 6, 18), c(m["bright"], .30, .55), c(m["dens"], 2, 7), c(m["tone"], .25, .55)
    return {"bounce": .55 + .25 * bright + .15 * hit, "headbang": .25 + .5 * hit + .35 * fast + .15 * full - .3 * tone, "cool": .5 + .3 * (1 - fast) * (1 - slow) + .25 * hit - .1 * bright,
            "sway": .2 + .75 * slow + .25 * (1 - hit), "robot": .4 + .25 * full + .3 * hit * (1 - tone) + .1 * bright, "stars": .4 + .35 * bright + .2 * fast,
            "gym": .35 + .3 * hit + .2 * (1 - abs(fast - .4)), "hands": .4 + .25 * full + .2 * fast, "singer": .25 + .5 * tone + .2 * (1 - hit), "party": .35 + .3 * full + .3 * fast}


# ----------------------------------------------------------------- the library ---
def load(path):
    try:
        with np.load(path) as z:
            d = {k: z[k] for k in ("beats", "strong", "energy", "bands")}
            d["meta"] = json.loads(str(z["meta"]))
        return d if d["meta"].get("v") == VERSION and len(d["beats"]) else None
    except Exception:
        return None


def save(path, d):
    tmp = pathlib.Path(str(path) + ".tmp")
    with open(tmp, "wb") as f:
        np.savez_compressed(f, **{**d, "meta": json.dumps(d["meta"])})
    os.replace(tmp, path)


class Beats:
    """folder/beats/<song>.npz, made in the background. free(): may the Pi work on it now (not during a run)?"""

    def __init__(self, folder, free=lambda: True, changed=lambda: None):
        self.dir = pathlib.Path(folder) / "beats"
        self.free, self.changed = free, changed
        self.lock = threading.RLock()
        self.want = {}                                      # key -> what to examine
        self.ready = {}                                     # key -> data (only the last few)
        self.bad = set()
        self.proc = None
        self.busy = None                                    # the key that is examined now
        self.first = None                                   # the song that plays: before the others
        self.wake = threading.Event()
        self.quit = False
        try:
            self.looks = json.loads((self.dir / "looks.json").read_text(encoding="utf-8"))
        except Exception:
            self.looks = {}
        if np is not None:
            threading.Thread(target=self._work, daemon=True, name="beats").start()

    @staticmethod
    def file_key(path):
        s = os.stat(path)
        return "f_%08x_%x" % (zlib.crc32(pathlib.Path(path).name.encode("utf-8")), s.st_size)

    @staticmethod
    def tune_key(notes):
        return "t_%08x" % zlib.crc32(json.dumps(notes).encode())

    def library(self, files, tunes):
        """All songs there are: files = paths, tunes = lists of notes. Examines the new ones, forgets the deleted ones."""
        if np is None:
            return
        want = {}
        for f in files:
            try:
                want[self.file_key(f)] = ["--file", str(f)]
            except OSError:
                continue
        for t in tunes:
            want[self.tune_key(t)] = ["--tune", json.dumps(t)]
        with self.lock:
            self.want = want
            gone = [k for k in self.looks if k not in want]
            for k in gone:
                self.looks.pop(k)
            if gone:
                self._keep_looks()
        if self.dir.is_dir():
            for f in self.dir.glob("f_*.npz"):
                if f.stem not in want:
                    f.unlink(missing_ok=True)
        self.wake.set()

    def get(self, key):
        """The data of a song, or None while it is not examined yet (then it is the next one)."""
        with self.lock:
            d = self.ready.get(key)
        if d is None and np is not None and key not in self.bad:
            d = load(self.dir / f"{key}.npz")
            if d:
                d["dance"], d["palette"] = self.look(key, d["meta"])
                with self.lock:
                    self.ready = {**dict(list(self.ready.items())[-3:]), key: d}
            elif self.first != key:
                self.first = key
                self.wake.set()
        return d

    def look(self, key, meta):
        """Which dance and which colours: what fits best and what no other song of this section has."""
        with self.lock:
            if key in self.looks:
                return tuple(self.looks[key])
            same = [v for k, v in self.looks.items() if k[0] == key[0]]
            s = scores(meta)
            seed = meta["seed"]
            dance = max(range(len(DANCES)), key=lambda i: s[DANCES[i]] - 0.6 * sum(v[0] == i for v in same) + (seed >> i & 1) * 0.02)
            order = [(seed + i) % len(PALETTES) for i in range(len(PALETTES))]
            pal = min(order, key=lambda i: (sum(v[1] == i for v in same), order.index(i)))
            self.looks[key] = [dance, pal]
            self._keep_looks()
            return dance, pal

    def _keep_looks(self):
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            tmp = self.dir / "looks.tmp"
            tmp.write_text(json.dumps(self.looks), encoding="utf-8")
            os.replace(tmp, self.dir / "looks.json")
        except OSError as e:
            log.warning("looks: %s", e)

    def missing(self):
        with self.lock:
            return [k for k in self.want if k not in self.bad and not (self.dir / f"{k}.npz").is_file()]

    def _work(self):
        while not self.quit:
            todo = self.missing()
            if self.first in todo:
                todo = [self.first]
            if not todo:
                self.wake.wait(60)
                self.wake.clear()
                continue
            if not self.free():                             # a run: the Pi has more important things to do
                time.sleep(1)
                continue
            self._examine(todo[0])
            time.sleep(0.2)

    def _examine(self, key):
        with self.lock:
            what = self.want.get(key)
        if not what:
            return
        t0 = time.time()
        out = self.dir / f"{key}.npz"
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            self.busy = key
            env = {**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}        # one core, the others are for the camera
            self.proc = subprocess.Popen([sys.executable, str(pathlib.Path(__file__).resolve()), *what, "--out", str(out)], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env=env)
            stopped = False
            while self.proc.poll() is None:
                if self.quit or not self.free() or time.time() - t0 > 180:
                    stopped = time.time() - t0 <= 180
                    self.proc.kill()
                    self.proc.wait()
                    break
                time.sleep(0.05)
            err = (self.proc.stderr.read() or b"").decode(errors="replace").strip()
            self.proc.stderr.close()
            if stopped:
                return                                      # later, from the beginning
            if not out.is_file():
                raise RuntimeError(err[-300:] or "no result")
            log.info("beats: %s examined in %.1f s", key, time.time() - t0)
            self.changed()
        except Exception as e:
            self.bad.add(key)
            log.warning("beats: %s: %s", key, e)
        finally:
            self.busy = self.proc = None

    def close(self):
        self.quit = True
        self.wake.set()
        p = self.proc
        if p and p.poll() is None:
            p.kill()


# ------------------------------------------------------------ while a song plays ---
class Dancer:
    """Gives the lines for the STM32. Call lines() about 20 times a second with the song that is heard now.

    FM <dance> <rrggbb> <rrggbb> <bpm> <energy 0..100> <leds 0|1> <seed> <volume 0..100>    twice a second; "FM -1" = the music is over
    FK <number> <ms> <strength> [<ms> <strength>]                           the next two beats; a number that 4 divides = the "one"
    FV <8 hex digits>                                                       the 8 bands now, low to high
    """

    def __init__(self):
        self.on = False
        self.key = None
        self.t_style = self.t_beat = 0.0
        self.sent_no = -1
        self.style = ""

    def stop(self):
        was, self.on, self.key = self.on, False, None
        return ["FM -1"] if was else []

    def lines(self, now, key, d, pos, leds, vol=70):
        """now: clock (s), d: data of the song, pos: the second that is heard now, leds: may the strip join in, vol: volume 0..100."""
        out = []
        b = d["beats"]
        i = int(np.searchsorted(b, pos + 0.02))             # the next beat
        if key != self.key:
            self.key, self.sent_no, self.t_style = key, -1, 0.0
        self.on = True
        one = d["meta"]["one"]
        e = int(d["energy"][min(max(i - 1, 0), len(b) - 1)])
        c1, c2 = PALETTES[d["palette"] % len(PALETTES)]
        style = f"FM {d['dance']} {c1} {c2} {round(d['meta']['bpm'])}"
        rest = f" {int(bool(leds))} {d['meta']['seed']} {max(0, min(100, round(vol)))}"
        if now - self.t_style >= 0.5 or style + rest != self.style:
            self.style, self.t_style = style + rest, now
            out.append(f"{style} {e}{rest}")
        no = i - one + 4                                    # so that the "one" of a bar can be divided by 4
        if i < len(b) and (no != self.sent_no or now - self.t_beat > 0.5):
            self.sent_no, self.t_beat = no, now
            ln = f"FK {no}"
            for k in range(i, min(i + 2, len(b))):
                ln += f" {max(0, round((float(b[k]) - pos) * 1000))} {int(d['strong'][k])}"
            out.append(ln)
        g = d["bands"]
        j = min(max(int((pos + 0.03) * LFPS), 0), len(g) - 1)
        out.append("FV " + "".join("%x" % (int(v) >> 4) for v in g[j]))
        return out


# ------------------------------------------------------------- the second program ---
def main():
    a = sys.argv[1:]
    opt = {a[i]: a[i + 1] for i in range(0, len(a) - 1, 2)}
    try:
        os.nice(15)
    except (AttributeError, OSError):
        pass
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    import audio
    if "--tune" in opt:
        x = audio.render_song(json.loads(opt["--tune"]))
    else:
        x = np.memmap(opt["--file"], np.int16, "r", offset=audio.Player._data_at(opt["--file"]))
    d = analyse(x)
    save(opt["--out"], d)
    print(json.dumps(d["meta"]))


if __name__ == "__main__":
    main()
