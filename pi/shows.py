#!/usr/bin/env python3
"""
HTFMORT song show: a song gets its own animation on the robot's touch screen, with the lyrics in time and the LED strip in the same colours.

The web page (Music -> Song show) brings the lyrics, pictures of the words (written by the browser, so every alphabet works, Arabic too) and
the video as small grey pictures. Here the lyrics get their times, the song gets its scenes, and while it plays the lines go to the STM32
a little ahead (FP FY FZ FI, see firmware/include/stage.h). Nothing is sent during a run: server.py asks for lines only when a song may dance,
and everything the page asks for here stops at once when a run starts (Busy).

    parse()       .lrc (also with times for every word), .srt / .vtt or plain text -> lines with words
    guess()       plain text: a first guess of the times, from where the song is busy. Tapping along on the page makes them right
    direct()      which scene comes when: from the beats, the energy and the words that come back
    Shows         the library: music/shows/<song>.json (times, mix) and .bin (pictures of the words, video)
    Runner        while a song plays: the lines for the STM32
"""
import base64
import bisect
import json
import logging
import math
import os
import pathlib
import random
import re
import struct
import threading
import time

try:
    import numpy as np
except ImportError:
    np = None
import beats

log = logging.getLogger("shows")
SCENES = ["face", "video", "sunset", "tunnel", "city", "stars"]             # the order of the firmware (enum Scene in stage.h)
FACE, VIDEO, SUNSET, TUNNEL, CITY, STARS = range(6)
BALL, TWINS, RINGS, PAINT, CHESS, DISCO, TOWER, BARS, TRAIN, RAINBOW, FIREWORK, PUMP, WAVE, RAVE = range(14)     # lights.h
LIGHTS = {FACE: [-1], VIDEO: [DISCO, CHESS, PAINT], SUNSET: [WAVE, TRAIN], TUNNEL: [RINGS, TOWER], CITY: [BARS, CHESS], STARS: [FIREWORK, TWINS]}
LOOKS = ["all", "face", "scenes", "video"]  # everything, only the face, no face, only the video (no lyrics)
STYLES = ["dots", "sharp"]                  # the video: 64 x 48 light dots, or JPEGs of 192 x 144 (firmware with "scr" >= 8)
SHOT, MAX_SHOT = 1080, 6144                 # bytes of a JPEG in one line, bytes of one JPEG (PART and shotRoom in stage.cpp)
KEEP = ("mix", "look", "style", "offset", "timing", "lines")     # what the Save button keeps
ALONE = [-1, DISCO, PAINT, BARS, CHESS, WAVE, RINGS]    # the lights when there is only the video
VFPS, VW, VH = 10, 64, 48                   # the video on the screen: pictures a second, dots
VBYTES = VW * VH // 2
PIECE = 900                                 # bytes of a card in one line, as PIECE in stage.cpp
MAX_CARD, MAX_WORDS, SLOTS = 7296, 24, 4
MAX_BODY = 96 * 1024 * 1024
LETTERS = 42                                # a longer line is cut in two (two rows of about 22 letters fit)


class Busy(Exception):
    """A run has started: it comes first."""


# ----------------------------------------------------------------- the lyrics ---
_T = r"(\d{1,3}):(\d{1,2}(?:[.:]\d{1,3})?)"
_TN = r"\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?"


def _sec(m, s):
    return int(m) * 60 + float(s.replace(":", "."))


def _split(words, n=LETTERS):
    """One line -> pieces that fit on the screen, about equally long. words: [time or None, text]."""
    size = sum(len(w[1]) + 1 for w in words) - 1
    k = max(1, math.ceil(size / n), math.ceil(len(words) / MAX_WORDS))
    if k == 1 or len(words) < 2:
        return [words]
    out, cur, used, done = [], [], 0, 0
    for w in words:
        if cur and len(out) < k - 1 and used + len(w[1]) / 2 > size * (len(out) + 1) / k:
            out.append(cur)
            cur = []
        cur.append(w)
        used += len(w[1]) + 1
    return out + [cur]


def parse(text):
    """-> (lines, kind). A line = {"t": start or None, "w": [[start or None, word], ...], "gap": a new part begins here}. kind: words, lines or none (no times)."""
    text = str(text or "").replace("\r\n", "\n").replace("\r", "\n").replace("\ufeff", "")[:40000]
    text = "".join(c for c in text if c == "\n" or c == "\t" or ord(c) >= 32 and c not in "\u200b\u2028\u2029")
    out, kind = [], "none"
    if re.search(r"\d+:\d\d[.,]\d+ *--> *\d*:?\d*:?\d\d", text):                  # .srt, .vtt
        kind = "lines"
        for block in re.split(r"\n\s*\n", text):
            m = re.search(r"(?:(\d+):)?(\d+):(\d\d)[.,](\d+) *--> *(?:(\d+):)?(\d+):(\d\d)[.,](\d+)[^\n]*\n(.*)", block, re.S)
            if not m:
                continue
            at = lambda h, a, b, c: int(h or 0) * 3600 + int(a) * 60 + int(b) + float("0." + c)
            words = re.sub(r"<[^>]*>|\{[^}]*\}", "", m[9]).split()
            if words:
                out.append({"t": at(*m.group(1, 2, 3, 4)), "e": at(*m.group(5, 6, 7, 8)), "w": [[None, w] for w in words]})
    elif re.search(r"^\s*\[" + _T + r"\]", text, re.M):                           # .lrc
        kind = "lines"
        off = re.search(r"^\s*\[offset:\s*([+-]?\d+)", text, re.M | re.I)
        off = -int(off[1]) / 1000 if off else 0
        for l in text.split("\n"):
            tags = re.match(r"\s*((?:\[" + _T + r"\]\s*)+)(.*)", l)
            if not tags:
                continue
            rest = tags[4]
            words, t = [], None
            for a in re.split("(<" + _TN + ">)", rest):
                m = re.fullmatch(r"<" + _T + ">", a or "")
                if m:
                    t = _sec(*m.groups()) + off
                    kind = "words"
                else:
                    for w in (a or "").split():
                        words.append([t, w])
                        t = None
            for m in re.finditer(r"\[" + _T + r"\]", tags[1]):
                t0 = max(0.0, _sec(*m.groups()) + off)
                out.append({"t": t0, "w": [list(w) for w in words]})               # without words: here the line before it is over
        out.sort(key=lambda l: l["t"])
    else:
        gap = False
        for l in text.split("\n"):
            l = l.strip()
            if not l or re.fullmatch(r"[\[(].{0,40}[\])]:?|(?:verse|chorus|bridge|intro|outro|refrain|pre-chorus|strofa|ritornello) *\d*:?", l, re.I):
                gap = True
                continue
            out.append({"t": None, "w": [[None, w] for w in l.split()], "gap": gap})
            gap = False
    fin = []
    for l in out[:600]:
        l["w"] = [[t, w[:28]] for t, w in l["w"]]
        parts = _split(l["w"]) if l["w"] else [[]]
        size = sum(len(w[1]) + 1 for w in l["w"]) or 1
        used = 0
        for i, p in enumerate(parts):
            n = {"t": l["t"] if not i else p[0][0] if p[0][0] is not None else None, "w": p}
            if i:
                n["part"] = used / size                                           # this much of the line was sung before
            elif l.get("gap"):
                n["gap"] = True
            if l.get("e") and i == len(parts) - 1:
                n["e"] = l["e"]
            used += sum(len(w[1]) + 1 for w in p)
            fin.append(n)
    return fin, kind if fin else "none"


def _bars(d):
    """Seconds where every bar begins, and the numbers of their first beats."""
    n = np.arange(d["meta"]["one"] % 4, len(d["beats"]), 4)
    return d["beats"][n].astype(float), n


def guess(lines, d, check=lambda: None):
    """Plain text: every line gets the beginning of a bar. Lines come where the song is busy in the middle (voices, 300 Hz to 3 kHz)."""
    bar, no = _bars(d)
    g = d["bands"][:, 2:6].astype(float).mean(1)
    if len(bar) < 2:
        bar = np.arange(0, max(4.0, len(lines) * 3.0), 2.0)
    act = np.array([g[int(a * beats.LFPS):max(int(a * beats.LFPS) + 1, int(b * beats.LFPS))].mean() if int(a * beats.LFPS) < len(g) else 0 for a, b in zip(bar, list(bar[1:]) + [bar[-1] + 2])])
    act = np.clip((act - np.percentile(act, 8)) / (np.percentile(act, 90) - np.percentile(act, 8) + 1e-6), 0, 1)
    n = len(lines)
    steps = 1
    while n * 1.02 > len(bar) * steps and steps < 8:                                # many lines: half and quarter bars too
        steps *= 2
    if steps > 1:
        x = np.arange(len(bar) * steps) / steps
        bar, act = np.interp(x, np.arange(len(bar)), bar), np.repeat(act, steps)
    m = len(bar)
    if n >= m:
        t = np.linspace(bar[0], bar[-1], n)
    else:
        want = max(1.0, float((act > .35).sum()) / n)                              # bars for one line
        cum = np.concatenate([[0], np.cumsum(act)])
        score = np.full((n, m), -1e9)
        back = np.zeros((n, m), int)
        for s in range(m):
            score[0, s] = act[s] * 1.5 - .02 * s - .8 * (cum[s])  * .15
        for i in range(1, n):
            check()
            w = want + (1 if lines[i].get("gap") else 0)
            for s in range(i, m):
                a = max(i - 1, s - 24)
                p = np.arange(a, s)
                quiet = 1 - (cum[s] - cum[p]) / np.maximum(s - p, 1)               # a long pause is fine where nobody sings
                v = score[i - 1, p] - .35 * np.minimum(np.abs(s - p - w), 6) * (1 - .6 * quiet)
                k = int(np.argmax(v))
                score[i, s], back[i, s] = v[k] + act[s] * 1.5, p[k]
        tail = np.array([-.03 * (m - 1 - s) - .12 * (cum[m] - cum[min(m, s + 1)]) for s in range(m)])
        s = int(np.argmax(score[n - 1] + tail))
        at = [s]
        for i in range(n - 1, 0, -1):
            s = back[i, s]
            at.append(s)
        t = bar[np.array(at[::-1])]
    for l, v in zip(lines, t):
        l["t"] = round(float(v), 2)
    return lines


def _weight(w):
    return 1.2 + len(re.sub(r"[\W_\u064b-\u0652]", "", w))


def place(lines, length):
    """Lyrics of the whole song under a short clip of it: if even the first line comes after the end, no word would ever appear. Then they all move so that the first one comes at the start.
    -> lines, how many seconds earlier they are now, how many lines still come after the end."""
    t = [l["t"] for l in lines if l["w"] and l["t"] is not None and "part" not in l]
    by = 0.0
    if t and length > 0 and min(t) > length - 1:
        by = round(min(t) - .3, 3)
        low = lambda v: None if v is None else round(max(0.0, v - by), 3)
        lines = [dict(l, t=low(l["t"]), w=[[low(a), w] for a, w in l["w"]], **({"e": low(l["e"])} if l.get("e") else {})) for l in lines if l["w"] or l["t"] is None or l["t"] >= by]
    return lines, by, sum(v - by > length - .5 for v in t)


def timed(lines, length):
    """Every word gets its second and every line its end. Lines without words only end the one before."""
    ls = [dict(l, w=[list(w) for w in l["w"]]) for l in lines]
    i = 0
    while i < len(ls):                                                              # the pieces of a long line share its time
        j = i + 1
        while j < len(ls) and "part" in ls[j]:
            j += 1
        if j > i + 1:
            t0 = ls[i]["t"] or 0
            t1 = ls[j]["t"] if j < len(ls) and ls[j]["t"] is not None else ls[j - 1].get("e") or t0 + 4
            dur = max(.6, min(t1 - t0, sum(_weight(w[1]) for l in ls[i:j] for w in l["w"]) * .16 + 1.5))
            for k in range(i + 1, j):
                if ls[k]["t"] is None:
                    ls[k]["t"] = t0 + dur * ls[k]["part"]
        i = j
    out = []
    for i, l in enumerate(ls):
        if not l["w"]:
            continue
        t0 = max(0.0, float(l["t"] or 0))
        nxt = next((x["t"] for x in ls[i + 1:] if x["t"] is not None and x["t"] > t0 + .05), length)
        room = max(.3, min(l.get("e") or 1e9, nxt) - t0)
        wt = [_weight(w[1]) for w in l["w"]]
        sung = max(.25, min(room * .92, sum(wt) * .115 + .25))                      # about as fast as people sing, but it must fit
        s, at = 0.0, []
        for w, k in zip(l["w"], wt):
            at.append(w[0] if w[0] is not None else t0 + sung * s / sum(wt))
            s += k
        for k in range(1, len(at)):
            at[k] = max(at[k], at[k - 1] + .02)
        end = min(nxt - .04, max(at[-1] + 1.1, t0 + sung + .7), t0 + 9)
        out.append({"t": round(t0, 3), "end": round(max(end, t0 + .35), 3), "at": [round(v, 3) for v in at], "w": [w[1] for w in l["w"]]})
    return out


# --------------------------------------------------------------- the director ---
def direct(d, lines, mix=0, look="all", video=None):
    """The scenes: [{"t", "scene", "led", "c": [a, b], "var", "dance", "e": energy}]. A new one every 4 bars (8 when the song is fast)."""
    bar, first = _bars(d)
    length = d["meta"]["len"]
    if len(bar) < 2:
        bar, first = np.array([0.0]), np.array([0])
    n = 8 if d["meta"]["bpm"] > 158 else 4
    en = d["energy"].astype(float)
    bands = d["bands"].astype(float)
    f = []                                                                          # what every bar sounds like
    for i, b in enumerate(bar):
        e = bar[i + 1] if i + 1 < len(bar) else length
        q = bands[int(b * beats.LFPS):max(int(b * beats.LFPS) + 1, int(e * beats.LFPS))]
        f.append(np.concatenate([q.mean(0) / 255 if len(q) else np.zeros(8), [en[first[i]:first[i] + 4].mean() / 100 * 2]]))
    f = np.array(f)
    new = np.concatenate([[0], np.abs(np.diff(f, axis=0)).sum(1)])
    off = max(range(min(n, len(bar))), key=lambda k: new[k::n].mean() + (.02 if k == 0 else 0))      # where the parts begin
    cut = sorted({0, *range(off, len(bar), n)})
    if len(cut) > 1 and cut[1] < n / 2:
        cut.pop(1)
    if len(cut) > 1 and length - bar[cut[-1]] < 2.5:
        cut.pop()
    parts = []
    for i, c in enumerate(cut):
        e = cut[i + 1] if i + 1 < len(cut) else len(bar)
        t0 = 0.0 if not i else float(bar[c])
        t1 = float(bar[e]) if e < len(bar) else length
        words = " ".join(w.lower() for l in lines if t0 - .3 <= l["t"] < t1 - .3 for w in l["w"])
        parts.append({"t": t0, "end": t1, "f": f[c:e].mean(0), "e": float(en[first[c]:(first[e] if e < len(bar) else len(en))].mean()), "w": words})
    same = []                                                                       # the same sound or the same words = the same kind of part
    for p in parts:
        for k, q in enumerate(same):
            if (p["w"] and p["w"] == q["w"]) or (np.abs(p["f"] - q["f"]).sum() < .45 and abs(p["e"] - q["e"]) < 14):
                p["k"] = k
                break
        else:
            p["k"] = len(same)
            same.append(p)
    rnd = random.Random(d["meta"]["seed"] * 977 + mix * 7919)
    vid = lambda p: bool(video) and (video.get("loop") or (p["t"] >= video["shift"] - .2 and p["end"] <= video["shift"] + video["n"] / VFPS + .5))
    used = [0] * len(SCENES)
    pal = beats.PALETTES
    base = d["palette"] % len(pal)
    cols = [pal[base], pal[(base + 1 + rnd.randrange(5)) % len(pal)], pal[(base + 6 + rnd.randrange(5)) % len(pal)]]
    kinds, cues, was = {}, [], -1
    lo = sorted(p["e"] for p in parts)[len(parts) // 3]
    for i, p in enumerate(parts):
        loud = 2 if p["e"] >= 62 else 1 if p["e"] >= 38 or p["e"] > lo + 8 else 0
        pool = [[SUNSET, STARS, FACE], [CITY, FACE, SUNSET, STARS], [TUNNEL, FACE, CITY, STARS]][loud]
        pool = [FACE] if look == "face" else [s for s in pool if s != FACE] if look == "scenes" else pool[:]
        rnd.shuffle(pool)
        if vid(p) and look != "face":
            pool = [VIDEO] + pool
        if look == "video" and video:
            pool = [VIDEO]
        hist = kinds.setdefault(p["k"], [])
        want = [s for s in hist if s in pool and s != was] or [s for s in pool if s != was] or pool
        if not i and look == "all":
            s = FACE                                                                # it begins with its face
        else:
            s = min(want, key=lambda v: (used[v] + 1) / (3 if v == VIDEO else 1.5 if v == FACE else 1) - (.5 if v in hist else 0))      # about every second part is the video
        if s not in hist:
            hist.append(s)
        used[s] += 1
        jump = i and p["e"] > parts[i - 1]["e"] + 18                                # it goes off: the lights have their own moment for that
        led = LIGHTS[s][(mix + i) % len(LIGHTS[s])] if not jump else -1
        if look == "video":
            led = ALONE[(mix + p["k"]) % len(ALONE)] if not jump else -1
        c = cols[p["k"] % 3]
        if (i // 3 + mix) % 2:
            c = (c[1], c[0])
        dance = d["dance"] if s != FACE or not used[FACE] % 3 == 2 else (d["dance"] + 3 + mix) % len(beats.DANCES)
        cues.append({"t": round(p["t"], 3), "scene": s, "led": led, "c": list(c), "var": rnd.randrange(8), "dance": dance, "e": round(p["e"])})
        was = s
    return cues


# --------------------------------------------------------------- the pictures ---
def wall(grey, check=lambda: None):
    """The video, n x 48 x 64 grey values, for the light dots: full contrast, 16 steps, and never more than 3 flashes a second."""
    n = len(grey)
    step = 50                                                                       # 5 s at a time: small enough to stop when a run starts
    lim = []
    for a in range(0, n, step):
        check()
        lim.append(np.percentile(grey[a:a + step].reshape(len(grey[a:a + step]), -1).astype(np.float32), (6, 97), axis=1))
    lo, hi = np.concatenate(lim, axis=1)
    k = VFPS * 2 + 1
    roll = lambda x, fn: fn(np.lib.stride_tricks.sliding_window_view(np.pad(x, k // 2, "edge"), k), axis=1)
    lo, hi = roll(lo, np.min), roll(hi, np.max)
    span = np.maximum(hi - lo, 40)[:, None, None]
    part = lambda a: np.clip((grey[a:a + step].astype(np.float32) - lo[a:a + step, None, None]) / span[a:a + step], 0, 1) ** 1.15
    m = []
    for a in range(0, n, step):
        check()
        m.append(part(a).mean((1, 2)))
    m = np.concatenate(m) + 1e-4
    keep = calm(m) / m
    out = []
    for a in range(0, n, step):
        check()
        q = np.clip(np.round(np.clip(part(a) * keep[a:a + step, None, None], 0, 1) * 15), 0, 15).astype(np.uint8)
        out.append((q[:, :, ::2] << 4 | q[:, :, 1::2]).tobytes())
    return b"".join(out)


def gains(grey, check=lambda: None):
    """For the sharp video: how bright every picture may be (%), so that it never flashes more than 3 times a second."""
    m = []
    for a in range(0, len(grey), 100):
        check()
        m.append(grey[a:a + 100].reshape(len(grey[a:a + 100]), -1).mean(1))
    m = np.concatenate(m) / 255 + 1e-4
    return [int(x) for x in np.clip(np.round(calm(m) / m * 100), 0, 300)]


def calm(m, most=3):
    """Brightness of every picture -> the same without fast flicker: where it goes up and down more than 3 times a second, only its average is left."""
    n = len(m)
    top = max(float(np.percentile(m, 98)), .05)
    turn, last, way, ext = [], m[0], 0, m[0]
    for i in range(1, n):                                                           # turning points of clear changes (10 % of the brightest)
        if way >= 0 and m[i] < ext - .08 * top:
            turn.append(i)
            way, ext = -1, m[i]
        elif way <= 0 and m[i] > ext + .08 * top:
            turn.append(i)
            way, ext = 1, m[i]
        ext = max(ext, m[i]) if way >= 0 else min(ext, m[i])
    w = np.zeros(n)
    for a, b in zip(turn, turn[2 * most - 1:]):                                     # 6 turns = 3 flashes
        if b - a <= VFPS:
            w[max(0, a - 4):b + 5] = 1
    k = np.ones(9) / 9
    w = np.clip(np.convolve(np.pad(w, 4, "edge"), k, "valid") * 2, 0, 1)
    avg = np.convolve(np.pad(m, 5, "edge"), np.ones(11) / 11, "valid")
    return m * (1 - w) + np.minimum(avg, m * 3 + .01) * w


# ---------------------------------------------------------------- the library ---
class Shows:
    """folder/shows. player: audio.Player (names of the songs, their beats)."""

    def __init__(self, player):
        self.player = player
        self.dir = pathlib.Path(player.dir) / "shows"
        self.lock = threading.RLock()
        self.cache = {}                                    # song -> the show, ready to play
        self.heads = {}                                    # song -> (time of the file, line for the list)
        self.busy = lambda: False                          # a run is on

    def check(self):
        if self.busy():
            raise Busy()

    def _json(self, name):
        return self.dir / f"{name}.json"

    def head(self, name):
        try:
            h = json.loads(self._json(name).read_text(encoding="utf-8"))
            for q in (h, h.get("saved", {})):              # from before the sharp video
                q.setdefault("style", "dots")
            return h if h.get("v") == 1 and (self.dir / h["bin"]).is_file() else None
        except Exception:
            return None

    def names(self):
        return [f.stem for f in self.dir.glob("*.json")] if self.dir.is_dir() else []

    def _beats(self, name):
        key = self.player._beat_key("file", name)
        return self.player.beats.get(key) if self.player.beats and key else None

    def _write(self, name, h):
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.dir / f"{name}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(json.dumps(h, ensure_ascii=False))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self._json(name))
        with self.lock:
            self.cache.pop(name, None)

    def lines(self, name, text):
        """The lyrics from the page -> lines with times, for the pictures of the words."""
        d = self._beats(name)
        if d is None:
            return None
        ls, kind = parse(text)
        if kind == "none" and ls:
            whole = [l for l in ls if "part" not in l]
            guess(whole, d, check=self.check)
        return {"lines": ls, "timing": {"none": "guess"}.get(kind, kind)}

    def put(self, name, body):
        """From the page: 4 bytes length, JSON {lines, timing, text, look, mix, cards: [[w, h, big, text, [[x y w h] ...]] ...], video: {n, shift, loop} | null}, the cards, the video in grey."""
        n = struct.unpack("<I", body[:4])[0]
        q = json.loads(body[4:4 + n].decode("utf-8"))
        at = 4 + n
        index, blob = {}, []
        size = 0
        for w, h, big, text, box in q["cards"][:2500]:
            self.check()
            w, h = int(w), int(h)
            b = (w + 3) // 4 * h
            if not (0 < w <= 320 and 0 < h <= 120 and b <= MAX_CARD and 0 < len(box) <= MAX_WORDS and at + b <= len(body)):
                raise ValueError("a picture of the words is damaged")
            for x in box:
                if min(x) < 0 or x[0] + x[2] > w or x[1] + x[3] > h or x[2] < 1 or x[3] < 1:
                    raise ValueError("a picture of the words is damaged")
            index[f"{int(bool(big))} {text}"] = [w, h, size, [[int(v) for v in x] for x in box]]
            blob.append(body[at:at + b])
            at += b
            size += b
        lines = [{"t": None if l.get("t") is None else float(l["t"]), "w": [[None if w[0] is None else float(w[0]), str(w[1])] for w in l["w"]], **{k: l[k] for k in ("part", "gap", "e") if k in l}} for l in q["lines"][:1200]]
        old = self.head(name) or {}
        h = {"v": 1, "text": str(q.get("text", ""))[:40000], "timing": str(q.get("timing", "guess")), "lines": lines, "cards": index, "look": q.get("look") if q.get("look") in LOOKS else "all",
             "style": q.get("style") if q.get("style") in STYLES else "dots",
             "mix": int(q.get("mix", 0)) % 1000, "offset": 0.0, "video": None}
        v = q.get("video")
        if v == "keep" and old.get("video"):
            with open(self.dir / old["bin"], "rb") as f:
                f.seek(old["video"]["at"])
                blob.append(f.read(old["video"]["n"] * VBYTES))
                sh = old["video"].get("sharp")
                if sh:
                    f.seek(sh["at"])
                    blob.append(f.read(sum(sh["sizes"])))
            h["video"] = {**old["video"], "at": size}
            if sh:
                h["video"]["sharp"] = {**sh, "at": size + old["video"]["n"] * VBYTES}
        elif isinstance(v, dict):
            k = int(v["n"])
            if k < 5 or at + k * VW * VH > len(body):
                raise ValueError("the video is damaged")
            grey = np.frombuffer(body, np.uint8, k * VW * VH, at).reshape(k, VH, VW)
            blob.append(wall(grey, self.check))
            h["video"] = {"n": k, "at": size, "shift": round(float(v.get("shift", 0)), 2), "loop": bool(v.get("loop")), "name": str(v.get("name", ""))[:80]}
            sizes = [int(x) for x in v.get("sharp") or []]
            if sizes:
                at += k * VW * VH
                if len(sizes) != k or min(sizes) < 100 or max(sizes) > MAX_SHOT or at + sum(sizes) > len(body) or body[at:at + 2] != b"\xff\xd8":
                    raise ValueError("the sharp video is damaged")
                blob.append(body[at:at + sum(sizes)])
                h["video"]["sharp"] = {"at": size + k * VBYTES, "sizes": sizes, "gain": gains(grey, self.check)}
        if h["look"] == "video" and not h["video"]:
            h["look"] = "all"
        self._style(h)
        h["saved"] = self._keep(h)
        self.check()
        self.dir.mkdir(parents=True, exist_ok=True)
        h["bin"] = f"{name}.{int(time.time() * 1000):x}.bin"
        with open(self.dir / h["bin"], "wb") as f:
            for b in blob:
                f.write(b)
            f.flush()
            os.fsync(f.fileno())
        self._write(name, h)
        self._tidy(name, h["bin"])
        return h

    def _tidy(self, name, keep=None):
        for f in self.dir.glob("*.bin"):
            if f.name != keep and re.fullmatch(re.escape(name) + r"\.[0-9a-f]+\.bin", f.name):
                f.unlink(missing_ok=True)

    @staticmethod
    def _style(h):
        if not (h["video"] or {}).get("sharp"):
            h["style"] = "dots"

    @staticmethod
    def _keep(h, t=None):
        return {**{k: json.loads(json.dumps(h[k])) for k in KEEP}, "t": round(t or time.time())}

    @staticmethod
    def same(h):
        """Is it as it was saved? (A show from before the Save button counts as saved.)"""
        return "saved" not in h or all(h[k] == h["saved"][k] for k in KEEP)

    def list(self):
        """All shows on the Pi, the newest first."""
        out = []
        for n in self.names():
            if n not in self.player.meta:
                continue
            try:
                t = self._json(n).stat().st_mtime
            except OSError:
                continue
            if self.heads.get(n, (0,))[0] != t:
                self.check()
                h = self.head(n)
                if not h:
                    continue
                self.heads[n] = (t, {"name": n, "same": self.same(h), "t": h.get("saved", {}).get("t") or round(t), "video": bool(h["video"]), "lyrics": bool(h["lines"]), "look": h["look"]})
            out.append(self.heads[n][1])
        return sorted(out, key=lambda x: -x["t"])

    def change(self, name, q):
        """mix, look, offset (s, + = later), starts: [second of every line] from tapping along. The robot plays it like that from now on.
        save: keeps it as it is now, back: as it was saved."""
        h = self.head(name)
        if not h:
            raise ValueError("no show for this song")
        if "saved" not in h:
            h["saved"] = self._keep(h, self._json(name).stat().st_mtime)
        if q.get("back"):
            h.update({k: v for k, v in json.loads(json.dumps(h["saved"])).items() if k in KEEP})
        if "mix" in q:
            h["mix"] = int(q["mix"]) % 1000
        if q.get("look") in LOOKS:
            h["look"] = q["look"]
        if q.get("style") in STYLES:
            h["style"] = q["style"]
        if "offset" in q:
            h["offset"] = max(-10.0, min(10.0, round(float(q["offset"]), 2)))
        if "starts" in q:
            whole = [l for l in h["lines"] if "part" not in l and l["w"]]
            if len(q["starts"]) != len(whole):
                raise ValueError("the number of lines is different")
            for l, t in zip(whole, q["starts"]):
                l["t"] = max(0.0, round(float(t), 3))
                l.pop("e", None)
            for l in h["lines"]:
                l["w"] = [[None, w] for _, w in l["w"]]
                if "part" in l:
                    l["t"] = None
            h["lines"] = [l for l in h["lines"] if l["w"]]
            h["timing"], h["offset"] = "tap", 0.0
        if h["look"] == "video" and not h["video"]:
            h["look"] = "all"
        self._style(h)
        if q.get("save"):
            h["saved"] = self._keep(h)
        self._write(name, h)
        return h

    def delete(self, name):
        with self.lock:
            self.cache.pop(name, None)
        self._json(name).unlink(missing_ok=True)
        if self.dir.is_dir():
            self._tidy(name)

    def tidy(self):
        """The song is gone: so is its show."""
        for n in self.names():
            if n not in self.player.meta:
                self.delete(n)

    def get(self, name):
        """The show of a song, ready to play, or None (no show, or the song is not examined yet)."""
        with self.lock:
            if name in self.cache:
                return self.cache[name]
        h = self.head(name)
        d = self._beats(name) if h else None
        if h and d is None:
            return None                                    # asks again
        s = Show(h, d, self.dir / h["bin"]) if h else None
        with self.lock:
            if len(self.cache) > 40:
                self.cache.clear()
            self.cache[name] = s
        return s

    def info(self, name):
        h = self.head(name)
        if not h:
            return {"show": None, "ready": self._beats(name) is not None}
        s = self.get(name)
        out = {k: h[k] for k in ("text", "timing", "look", "style", "mix", "offset", "video")}
        out["lines"] = [{"t": l["t"], "w": " ".join(w for _, w in l["w"])} for l in h["lines"] if "part" not in l and l["w"]]
        out["moved"], out["after"] = (s.moved, s.after) if s else (0, 0)
        for l in out["lines"]:
            if l["t"] is not None:
                l["t"] = max(0.0, round(l["t"] - out["moved"], 3))
        out["same"], out["saved"] = self.same(h), h.get("saved", {}).get("t") or round(self._json(name).stat().st_mtime)
        k = -1
        for l in h["lines"]:                               # the pieces of a long line are one line for the page
            if not l["w"]:
                continue
            if "part" in l:
                out["lines"][k]["w"] += " " + " ".join(w for _, w in l["w"])
            else:
                k += 1
        return {"show": out, "ready": s is not None, "cues": [{"t": c["t"], "scene": SCENES[c["scene"]], "c": c["c"]} for c in s.cues] if s else [], "len": s.d["meta"]["len"] if s else 0}


class Show:
    def __init__(self, h, d, bin_):
        self.h, self.d, self.bin = h, d, bin_
        self._film = None
        self.video = h["video"]
        sh = (h["video"] or {}).get("sharp") if h.get("style") == "sharp" else None
        self.sharp = [int(x) for x in np.concatenate([[0], np.cumsum(sh["sizes"])]) + sh["at"]] if sh else None       # where every JPEG begins
        off = h.get("offset", 0)
        ls, self.moved, self.after = place(h["lines"], d["meta"]["len"])
        self.lines = timed(ls, d["meta"]["len"])
        for l in self.lines:
            l["t"], l["end"], l["at"] = l["t"] + off, l["end"] + off, [v + off for v in l["at"]]
        self.cues = direct(d, self.lines, h["mix"], h["look"], self.video)
        self.starts = [c["t"] for c in self.cues]
        self.cards = self._cards()
        size = max([c[2] + (c[0] + 3) // 4 * c[1] for c in h["cards"].values()], default=0)
        with open(bin_, "rb") as f:
            self.px = f.read(size)

    def film(self):
        """The same show with nothing but its video, for a win or a loss at the slot machine. None = it has no video."""
        if self._film is None and self.video:
            self._film = self if self.h["look"] == "video" else Show({**self.h, "look": "video"}, self.d, self.bin)
        return self._film

    def cue(self, t):
        return max(0, bisect.bisect_right(self.starts, t) - 1)

    def _cards(self):
        """When which picture with words is on the screen: a line, or in loud parts word by word, very big."""
        out, idx, b = [], self.h["cards"], self.d["beats"]
        if self.h["look"] == "video":
            return out
        half = np.sort(np.concatenate([b, (b[1:] + b[:-1]) / 2])) if len(b) > 1 else b
        for i, l in enumerate(self.lines):
            c = self.cues[self.cue(l["t"] + .3)]
            n = len(l["w"])
            gaps = [q - p for p, q in zip(l["at"], l["at"][1:] + [l["end"]])]
            big = [idx.get(f"1 {w}") for w in l["w"]]
            if c["e"] >= 58 and n <= 4 and all(big) and min(gaps) > .27 and (n <= 3 or (i + self.h["mix"]) % 2 == 0):
                at = l["at"][:]
                for k, t in enumerate(at):                 # exactly on the beat, if it is nearly there
                    j = min(range(max(0, bisect.bisect_left(half, t) - 1), min(len(half), bisect.bisect_left(half, t) + 1)), key=lambda j: abs(half[j] - t), default=None)
                    if j is not None and abs(half[j] - t) < .11 and (not k or half[j] > at[k - 1] + .2):
                        at[k] = float(half[j])
                for k, w in enumerate(l["w"]):
                    e = at[k + 1] - .02 if k + 1 < n else min(l["end"], at[k] + 1.6)
                    out.append((at[k], max(e, at[k] + .15), 1, big[k], [0]))
                continue
            q = idx.get("0 " + " ".join(l["w"]))
            if q and len(q[3]) == n:
                t0 = max(l["t"] - .25, out[-1][1] + .02 if out else 0)               # the line is there a moment before it is sung
                t0 = min(t0, l["t"])
                out.append((t0, l["end"], 0, q, [max(0, round((v - t0) * 100)) for v in l["at"]]))
        return sorted(out, key=lambda c: c[0])


class Runner:
    """Gives the lines for the STM32, beside those of beats.Dancer. Call lines() about 20 times a second."""

    def __init__(self):
        self.show = None
        self.dancer = beats.Dancer()
        self.on = False
        self.sharp = True                                  # can the firmware show the sharp video?
        self._reset()

    def _reset(self):
        self.sent = {}                                     # card -> how often its times were sent
        self.next = 0
        self.fp = {}                                       # scene -> when it was sent
        self.pic = -1
        self.pos = None
        self.cur = -1

    def stop(self):
        out = ["FP -1"] if self.show else []
        self.show, self.on = None, False
        self._reset()
        return out + self.dancer.stop()

    def lines(self, now, key, d, pos, leds, vol, show):
        """(lines, video lines: they may wait)."""
        out, slow = [], []
        if show is not self.show or (self.pos is not None and not -.3 < pos - self.pos[1] - (now - self.pos[0]) < .6):
            if self.show:
                out.append("FP -1")                        # another song or another place in it: from the beginning
            self._reset()
            self.show = show
        self.pos = (now, pos)
        self.on = True
        if not show:
            return out + self.dancer.lines(now, key, d, pos, leds, vol), slow
        i = show.cue(pos)
        cue = show.cues[i]
        if i != self.cur:
            self.cur = i
            self.dancer.t_style = 0.0                      # the colours change now
        dl = self.dancer.lines(now, key, d, pos, leds, vol)
        for l in dl:
            if l.startswith("FM "):
                p = l.split(" ")
                p[1:4] = [str(cue["dance"]), *cue["c"]]
                l = " ".join(p)
            out.append(l)
        for k in (i, i + 1):
            if k >= len(show.cues):
                break
            c = show.cues[k]
            left = c["t"] - pos
            if left < 2 and now - self.fp.get(k, -9) >= 1:
                self.fp[k] = now
                out.append(f"FP {k} {round(left * 1000)} {c['scene']} {c['led']} {c['c'][0]} {c['c'][1]} {c['var']}")
        # ---- the words: the STM32 keeps four pictures, so not too many ahead
        cards = show.cards
        while self.next < len(cards) and cards[self.next][1] < pos + .25:
            self.next += 1
        alive = [k for k in self.sent if cards[k][1] + .35 > pos]
        for k in alive:
            if self.sent[k] == 1 and cards[k][0] - pos < .7:                        # the time once more: it may have moved a little
                self.sent[k] = 2
                out.append(self._head(k, cards[k], pos))
        k = max([self.next] + [a + 1 for a in self.sent])
        if k < len(cards) and len(alive) < SLOTS and cards[k][0] - pos < 2.6:
            self.sent[k] = 1
            w, h, at, _ = cards[k][3]
            px = show.px[at:at + (w + 3) // 4 * h]
            out.append(self._head(k, cards[k], pos))
            for a in range(0, len(px), PIECE):
                out.append(f"FZ {k} {a} {base64.b64encode(px[a:a + PIECE]).decode()}")
        # ---- the video, 0.15 s ahead; the sharp one 0.3 s, it is 5 times as long on the wire
        sharp = show.sharp and self.sharp
        lead = .3 if sharp else .15
        v = show.video
        if v and (cue["scene"] == VIDEO or (i + 1 < len(show.cues) and show.cues[i + 1]["scene"] == VIDEO and show.cues[i + 1]["t"] - pos < .4)):
            n = int((pos + lead - v["shift"]) * VFPS)
            if n != self.pic and n >= 0 and (v["loop"] or n < v["n"]):
                self.pic = n
                slow += (self.sharp_lines if sharp else self.video_lines)(show, n, round((n / VFPS + v["shift"] - pos) * 1000))
        return out, slow

    @staticmethod
    def video_lines(show, n, ms):
        v = show.video
        with open(show.bin, "rb") as f:
            f.seek(v["at"] + n % v["n"] * VBYTES)
            p = f.read(VBYTES)
        return [f"FI {n} {k} {ms} {base64.b64encode(p[k * VBYTES // 2:(k + 1) * VBYTES // 2]).decode()}" for k in (0, 1)] if len(p) == VBYTES else []

    @staticmethod
    def sharp_lines(show, n, ms):
        k = n % show.video["n"]
        a, b = show.sharp[k:k + 2]
        with open(show.bin, "rb") as f:
            f.seek(a)
            p = f.read(b - a)
        m = (len(p) + SHOT - 1) // SHOT
        return [f"FJ {n} {i} {m} {len(p)} {ms} {show.video['sharp']['gain'][k]} {base64.b64encode(p[i * SHOT:(i + 1) * SHOT]).decode()}" for i in range(m)] if len(p) == b - a else []

    @staticmethod
    def _head(k, c, pos):
        t0, t1, big, (w, h, _, box), at = c
        return f"FY {k} {big} {round((t0 - pos) * 1000)} {round((t1 - t0) * 1000)} {w} {h} {len(box)} " + " ".join(f"{x} {y} {a} {b} {ms}" for (x, y, a, b), ms in zip(box, at))


def script(show, name, seconds=None, check=lambda: None):
    """Everything the STM32 would get for this song, for the preview on the page: [[ms, line], ...]. The video comes extra (FI lines are made there)."""
    r, out, t = Runner(), [[0, "SONG " + name]], 0.0
    end = seconds or show.d["meta"]["len"]
    while t < end:
        check()
        for l in r.lines(100 + t, "k", show.d, t, True, 100, show)[0]:
            out.append([round(t * 1000), l])
        t += .05
    return out


# ------------------------------------------------------------------- the page ---
async def http(request, shows, busy):
    """/shows                  GET: the list of all shows
       /show/<song>             GET: the show and its scenes, POST: a new one
       /show/<song>/<what>      GET script, wall, film (the JPEGs) | POST lines {text}, change {mix, look, offset, starts, save, back}, delete"""
    import asyncio
    from aiohttp import web
    loop = asyncio.get_running_loop()
    name, what = request.match_info.get("name"), request.match_info.get("what", "")
    if shows is None or name is not None and name not in shows.player.meta:
        raise web.HTTPNotFound(text="no such song")
    shows.busy = busy

    async def run(fn, *a):
        shows.check()
        r = await loop.run_in_executor(None, fn, *a)
        return r
    try:
        shows.check()
        return web.json_response({"shows": await run(shows.list)}) if name is None else await _http(request, shows, name, what, run)
    except Busy:
        raise web.HTTPConflict(text="a run is on: do it again afterwards")


async def _http(request, shows, name, what, run):
    from aiohttp import web
    if request.method == "GET":
        if not what:
            return web.json_response(await run(shows.info, name))
        s = await run(shows.get, name)
        if not s:
            raise web.HTTPNotFound(text="no show yet")
        if what == "script":
            text = await run(lambda: json.dumps(script(s, shows.player.title(name), check=shows.check)))
            shows.check()
            return web.Response(text=text, content_type="application/json")
        if what == "wall" and s.video:
            with open(s.bin, "rb") as f:
                f.seek(s.video["at"])
                return web.Response(body=f.read(s.video["n"] * VBYTES), content_type="application/octet-stream")
        if what == "film" and s.video and s.video.get("sharp"):
            with open(s.bin, "rb") as f:
                f.seek(s.video["sharp"]["at"])
                return web.Response(body=await run(f.read, sum(s.video["sharp"]["sizes"])), content_type="application/octet-stream")
        raise web.HTTPNotFound()
    if (request.content_length or 0) > MAX_BODY:
        raise web.HTTPRequestEntityTooLarge(max_size=MAX_BODY, actual_size=request.content_length)
    body = bytearray()
    async for b in request.content.iter_chunked(1 << 16):
        shows.check()
        body += b
        if len(body) > MAX_BODY:
            raise web.HTTPRequestEntityTooLarge(max_size=MAX_BODY, actual_size=len(body))
    try:
        if not what:
            await run(shows.put, name, bytes(body))
        elif what == "lines":
            r = await run(shows.lines, name, json.loads(body)["text"])
            return web.json_response(r if r else {"wait": True})
        elif what == "change":
            await run(shows.change, name, json.loads(body))
        elif what == "delete":
            await run(shows.delete, name)
        else:
            raise web.HTTPNotFound()
    except (ValueError, KeyError, TypeError, IndexError, struct.error) as e:
        raise web.HTTPBadRequest(text=str(e) or "damaged data")
    return web.json_response(await run(shows.info, name))
