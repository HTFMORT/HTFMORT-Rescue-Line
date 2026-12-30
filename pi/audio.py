#!/usr/bin/env python3
"""
HTFMORT speaker: music and sounds on the Raspberry Pi 5, for an I2S amplifier (MAX98357A or similar).

Wiring (Pi header pins):  5V = 2 or 4 | GND = 6 | BCLK = 12 (GPIO18) | LRC = 35 (GPIO19) | DIN = 40 (GPIO21)
Driver: speaker_setup.sh (dtoverlay in /boot/firmware/config.txt), once.

Everything is mixed here (numpy, 44.1 kHz) and piped into "aplay", so the volume works at once and no other
program is needed. Your own songs are converted to WAV by the web page before they are sent to the Pi.
If there is no driver, no aplay or no numpy, the robot works as before: only these buttons do nothing.
"""
import filecmp
import json
import logging
import math
import os
import pathlib
import re
import shutil
import subprocess
import sys
import threading
import time
import wave

try:
    import numpy as np
except ImportError:                       # server.py --no-camera with the system Python
    np = None
try:
    import beats                          # listens to the songs: the face and the LED strip dance to them
except ImportError:                       # an older copy of the folder
    beats = None

log = logging.getLogger("audio")
HERE = pathlib.Path(__file__).resolve().parent
RATE = 44100
CHUNK = 1024                              # 23 ms
BUFFER = 0.14                             # s: what aplay asks the card to keep
DELAY = 0.19                              # from here to the ear: pipe + buffer of aplay. Only a guess, Player._wait() measures it
LIMIT = 0.80                              # never the full output: keeps a 2 W speaker inside its rating
MAX_FILE = 90 * 1024 * 1024               # 17 min of mono 16 bit
PATIENCE = 8.0                            # s: so long a song or a sound waits for a card that another program is using
DEFAULTS = {"volume": 40, "loop": False, "shuffle": False, "quiet_run": True, "events": True, "hello": False, "leds": False, "sync": 0}
SYNC = 250                                # ms: "sync" = how much later the face and the LEDs come than the Pi thinks (minus = earlier).
                                          # Set by ear with the sync test: what is behind the sound card can't be measured here
TEST = (0.6, 0.8, 150)                    # sync test: first tock (s), one every 0.8 s, how many (2 minutes)
SOUNDS = ["Hello", "Horn", "Chirp", "Laser", "Boom", "Win", "Fail", "Alarm"]


def clean_name(s):
    """A file name from the page -> letters, digits, spaces and . _ - ( ) only, never a path."""
    s = pathlib.PurePosixPath(str(s).replace("\\", "/")).name
    s = re.sub(r"\.(wav|mp3|m4a|aac|ogg|opus|flac|mp4|webm)$", "", s, flags=re.I)
    s = re.sub(r"[^\w .()\-]", "_", s).strip(" .")[:60].strip(" .")
    return s


def clean_title(s, n=60):
    """A name for the page (song or group): any letters, one line."""
    return " ".join("".join(c if c.isprintable() else " " for c in str(s or "")).split())[:n].strip()


def find_card():
    """(ALSA device, name) of the first sound card that is not HDMI, or (None, why)."""
    if not shutil.which("aplay"):
        return None, "aplay is missing"
    try:
        out = subprocess.run(["aplay", "-l"], capture_output=True, text=True, timeout=4,
                             env={**os.environ, "LC_ALL": "C"}).stdout
    except Exception as e:
        return None, str(e)
    for m in re.finditer(r"^card \d+: (\S+) \[(.*?)\], device (\d+):", out, re.M):
        if not re.search(r"hdmi", m[1] + m[2], re.I):
            return f"plughw:CARD={m[1]},DEV={m[3]}", m[2]
    return None, "no driver yet"


def who_plays(proc="/proc"):
    """The program that has the speaker open right now, "" if nobody (or if Linux doesn't tell)."""
    for st in sorted(pathlib.Path(proc, "asound").glob("card*/pcm*p/sub*/status")):
        try:
            if "hdmi" in (st.parents[2] / "id").read_text().lower():
                continue
            m = re.search(r"owner_pid\s*:\s*(\d+)", st.read_text())
            if m:
                return pathlib.Path(proc, m[1], "comm").read_text().strip()
        except OSError:
            continue
    return ""


# ------------------------------------------------------------------ sounds ---
def _env(n, a=0.004, r=0.03):
    e = np.ones(n, np.float32)
    k = min(n, max(1, int(a * RATE)))
    e[:k] = np.linspace(0, 1, k)
    k = min(n, max(1, int(r * RATE)))
    e[-k:] *= np.linspace(1, 0, k)
    return e


def _osc(freq, n, kind="soft"):
    """freq: a number or an array (glides). soft = mellow square, tri, sin, noise."""
    if kind == "noise":
        return np.random.default_rng(1).uniform(-1, 1, n).astype(np.float32)
    ph = 2 * np.pi * np.cumsum(np.broadcast_to(np.asarray(freq, np.float64), n)) / RATE
    s = np.sin(ph)
    if kind == "sin":
        return s.astype(np.float32)
    if kind == "tri":
        return (2 / np.pi * np.arcsin(s)).astype(np.float32)
    f = float(np.max(freq))
    out = s.copy()
    for h, a in ((2, 0.22), (3, 0.30), (5, 0.14), (7, 0.07)):
        if f * h < 12000:
            out += a * np.sin(ph * h)
    return (out / 1.5).astype(np.float32)


def render_song(notes):
    """A tune from the list ([[hz, ms], ...]) for a real speaker: melody, the octave below, a little echo."""
    total = sum(ms for _, ms in notes)
    out = np.zeros(int(total / 1000 * RATE) + RATE // 2, np.float32)
    t = 0.0
    for hz, ms in notes:
        n = int(ms / 1000 * RATE)
        i = int(t / 1000 * RATE)
        t += ms
        if not hz or n < 64:
            continue
        m = max(64, n - int(0.012 * RATE))
        x = np.arange(m) / RATE
        vib = 1 + 0.004 * np.sin(2 * np.pi * 5.5 * x) * np.minimum(1, x / 0.25)
        lead = _osc(hz * vib, m) * _env(m) * (0.35 + 0.65 * np.exp(-x * 2.6))
        low = _osc(hz / 2, m, "tri") * _env(m, 0.006, 0.05) * np.exp(-x * 1.8)
        out[i:i + m] += 0.50 * lead + 0.30 * low.astype(np.float32)
    d = int(0.17 * RATE)
    out[d:] += 0.22 * out[:-d]
    return out / max(1.0, float(np.abs(out).max()) / 0.92)


def render_sound(name):
    r = lambda s: int(s * RATE)
    t = lambda s: np.arange(r(s)) / RATE

    def seq(ns, kind="soft", v=0.6):
        return np.concatenate([_osc(f, r(d), kind) * _env(r(d), 0.004, min(0.08, d / 2)) * v if f else
                               np.zeros(r(d), np.float32) for f, d in ns])
    if name == "Hello":
        return seq([(523, .09), (659, .09), (784, .09), (1047, .26)])
    if name == "Horn":
        n = r(.7)
        return (0.4 * _osc(311, n) + 0.4 * _osc(392, n)) * _env(n, .02, .08)
    if name == "Chirp":
        return np.concatenate([_osc(np.geomspace(a, b, r(d)), r(d), "sin") * _env(r(d), .006, .02) * .6
                               for a, b, d in ((900, 2400, .09), (2300, 1200, .07), (1300, 3000, .11), (2600, 2200, .05), (1500, 2800, .13))])
    if name == "Laser":
        one = _osc(np.geomspace(2600, 260, r(.17)), r(.17)) * _env(r(.17), .002, .05) * .6
        return np.concatenate([one, np.zeros(r(.03), np.float32)] * 3)
    if name == "Boom":
        x = t(1.3)
        nz = _osc(0, len(x), "noise")
        k = np.ones(24, np.float32) / 24
        return (0.9 * np.convolve(nz, k, "same") * 2.2 * np.exp(-x * 3.4) + 0.5 * _osc(np.geomspace(420, 170, len(x)), len(x), "tri") * np.exp(-x * 5)).astype(np.float32) * _env(len(x), .002, .1)
    if name == "Win":
        return seq([(784, .12), (784, .12), (784, .12), (1047, .36), (932, .2), (1047, .5)])
    if name == "Fail":
        return seq([(466, .22), (440, .22), (415, .22), (392, .55)], "tri", .8)
    if name == "Alarm":
        return seq([(988, .14), (740, .14)] * 3)
    if name == "Start":
        return seq([(659, .08), (988, .16)])
    if name == "Stop":
        return seq([(988, .08), (659, .16)])
    # Test: a rising tone through the range the speaker can play, then a clear chord
    x = np.geomspace(200, 6000, r(1.6))
    n = r(.9)
    ch = sum(_osc(f, n) for f in (523.25, 659.25, 783.99)) / 3 * _env(n, .01, .3)
    return np.concatenate([_osc(x, len(x), "sin") * _env(len(x), .02, .05) * .7, np.zeros(r(.12), np.float32), ch * .8])


# ------------------------------------------------------------------- voice ---
# The voice of the face on the robot's screen. No real words: every letter is a short sound, 15 letters a second,
# exactly as fast as the mouth on the screen moves (firmware face.cpp, talkOpen). The order of MOODS is the order of
# the looks in the firmware (EVT "m"): pitch in Hz, how far it jumps between syllables (half tones),
# end of the sentence (half tones), vibrato in Hz and depth, roughness, loudness.
MOODS = {"calm": (290, 4, -3, 0, 0, 0, .8), "happy": (345, 6, 0, 0, 0, 0, .9), "laugh": (385, 7, 2, 9, .03, 0, 1), "content": (270, 3, -3, 5, .012, 0, .7),
         "love": (330, 5, -2, 5, .025, 0, .8), "stars": (400, 8, 4, 0, 0, 0, 1), "focus": (270, 2, -2, 0, 0, 0, .8), "brave": (300, 5, 2, 0, 0, 0, 1),
         "angry": (225, 4, -2, 0, 0, .55, 1), "sad": (245, 3, -6, 4.5, .022, 0, .7), "worried": (320, 4, 2, 7, .025, 0, .8), "surprised": (430, 7, 5, 0, 0, 0, 1),
         "scared": (440, 6, 3, 11, .04, 0, 1), "dizzy": (300, 5, -2, 2.4, .08, 0, .8), "sleepy": (235, 2, -6, 0, 0, 0, .55), "asleep": (225, 2, -4, 0, 0, 0, .4),
         "bored": (240, 1, -4, 0, 0, 0, .7), "smug": (265, 4, -3, 0, 0, 0, .8), "curious": (335, 5, 5, 0, 0, 0, .85), "effort": (260, 4, 3, 13, .02, .3, 1),
         "whee": (420, 8, 7, 6, .03, 0, 1), "money": (380, 8, 4, 0, 0, 0, 1), "dead": (225, 1, -8, 0, 0, .2, .6), "ouch": (410, 6, -5, 10, .03, 0, .9),
         "green": (350, 6, 3, 0, 0, 0, .9), "glad": (330, 5, 0, 0, 0, 0, .85), "down": (250, 3, -5, 0, 0, 0, .7)}
LETTERS = 15                               # a second
_V = {"a": (760, 1300), "e": (500, 1900), "i": (330, 2350), "o": (500, 900), "u": (350, 760), "y": (340, 2200)}            # the two resonances of the mouth
_C = {"m": (280, 1000), "n": (290, 1550), "l": (370, 1250), "r": (430, 1150), "w": (330, 700), "b": (300, 800), "d": (320, 1700), "g": (300, 1500), "j": (320, 2100), "v": (320, 1300), "z": (300, 1700)}
_H = {"s": (4200, 8500, .30), "z": (4000, 8000, .12), "x": (3800, 8000, .28), "c": (2600, 6000, .22), "f": (1800, 7000, .13), "h": (900, 3500, .11), "t": (3200, 8000, .34), "k": (1500, 4200, .34),
      "q": (1400, 4000, .30), "p": (700, 2600, .30), "v": (1800, 5000, .05), "j": (2200, 5200, .16)}                        # noise: from, to, how loud


def render_test():
    """The sync test: a low "tock" on the speaker. At the same moment the STM32 lets the buzzer say "tick" and the LEDs flash."""
    first, step, n = TEST
    k = int(0.05 * RATE)
    t = np.arange(k) / RATE
    tock = (0.75 * np.sin(2 * np.pi * 620 * t) + 0.35 * np.sin(2 * np.pi * 1240 * t)) * np.exp(-t * 90)      # loud from the first moment
    x = np.zeros(int((first + step * n) * RATE), np.float32)
    for i in range(n):
        a = int(round((first + step * i) * RATE))
        x[a:a + k] += tock[:len(x) - a].astype(np.float32)
    return x


def _smooth(x, ms):
    k = max(1, int(ms / 1000 * RATE))
    c = np.cumsum(np.concatenate([np.full(k, x[0]), x, np.full(k, x[-1])]).astype(np.float64))
    return ((c[k:] - c[:-k]) / k)[k // 2:k // 2 + len(x)].astype(np.float32)


def _hiss(lo, hi, n, rng):
    """Noise between two frequencies."""
    f = np.fft.rfft(rng.standard_normal(n).astype(np.float32))
    hz = np.fft.rfftfreq(n, 1 / RATE)
    f *= 1 / (1 + (lo / np.maximum(hz, 1)) ** 6) / (1 + (hz / hi) ** 6)
    x = np.fft.irfft(f, n).astype(np.float32)
    return x / (float(np.abs(x).max()) + 1e-6)


def _sing(f0, amp, f1, f2, rough=0.0):
    """A voice: all the overtones of f0, those near the resonances of the mouth are louder. Everything as arrays."""
    n = len(f0)
    ph = 2 * np.pi * np.cumsum(f0.astype(np.float64)) / RATE
    at, full = np.arange(0, n + 63, 64), np.arange(n)
    g0, g1, g2 = (np.interp(at, full, v) for v in (f0, f1, f2))
    out = np.zeros(n, np.float32)
    for h in range(1, 1 + min(18, int(5200 / float(f0.min())))):
        hz = h * g0
        g = (0.10 + 1 / (1 + ((hz - g1) / 120) ** 2) + 0.75 / (1 + ((hz - g2) / 170) ** 2) + 0.30 / (1 + ((hz - 2900) / 260) ** 2)) / h ** 0.55
        g = np.where(hz > 5600, 0, g)
        out += np.interp(full, at, g).astype(np.float32) * np.sin(ph * h).astype(np.float32)
    if rough:
        out *= (1 - rough / 2 + rough / 2 * np.sign(np.sin(ph / 6))).astype(np.float32)
    return out * amp * 0.42


def render_purr(sec=1.35):
    n = int(sec * RATE)
    t, rng = np.arange(n) / RATE, np.random.default_rng()
    puff = np.clip(np.sin(2 * np.pi * 23 * t), 0, 1) ** 2                    # 23 little puffs a second
    x = (_hiss(220, 900, n, rng) * 0.9 + 0.35 * np.sin(2 * np.pi * 262 * t)) * (0.12 + puff)
    return (x * 0.42 * np.interp(t, [0, .28, sec - .3, sec], [0, 1, 1, 0])).astype(np.float32)


def render_clang():
    """Weight plates: iron on iron, with a little rattle after it."""
    n = int(1.1 * RATE)
    x, rng = np.zeros(n, np.float32), np.random.default_rng()
    for at, loud in ((0, 1.0), (.055 + rng.uniform(0, .02), .5), (.13 + rng.uniform(0, .03), .28)):
        a = int(at * RATE)
        t = np.arange(n - a) / RATE
        base = 395 * rng.uniform(.96, 1.05)
        for k, (f, v, d) in enumerate(((1, .5, .30), (1.52, .42, .24), (2.76, .5, .20), (4.18, .36, .13), (5.40, .34, .10), (8.93, .2, .05))):
            x[a:] += (loud * v * np.sin(2 * np.pi * base * f * t + k) * np.exp(-t / d)).astype(np.float32)
        m = min(int(.03 * RATE), n - a)
        x[a:a + m] += _hiss(1500, 8000, m, rng) * np.exp(-np.arange(m) / (.006 * RATE)).astype(np.float32) * loud * .8
    x *= np.interp(np.arange(n) / RATE, [0, .9, 1.1], [1, 1, 0]).astype(np.float32)
    return np.tanh(x * .55).astype(np.float32) * .5


_DIGITS = str.maketrans("0123456789", "oauioaieea")                          # every digit is one short vowel, so the mouth and the voice stay together


def render_voice(text, mood="calm"):
    """What the face says, as sound."""
    hz, jump, end, vr, vd, rough, loud = MOODS.get(mood) or MOODS["calm"]
    rng = np.random.default_rng()
    t = lambda s: np.arange(int(s * RATE)) / RATE

    def glide(s, pts, vow="a", vol=None, r=0.0):                             # one long sound: [(second, Hz), ...]
        x = t(s)
        f = np.interp(x, [p[0] for p in pts], [p[1] for p in pts]).astype(np.float32)
        a = np.interp(x, *(zip(*vol) if vol else ((0, .05, s - .12, s), (0, 1, 1, 0)))).astype(np.float32)
        v = [_V[c] for c in vow]
        w = np.linspace(0, s, len(v)) if len(v) > 1 else [0]
        return _sing(f, a, np.interp(x, w, [q[0] for q in v]).astype(np.float32), np.interp(x, w, [q[1] for q in v]).astype(np.float32), r)
    if text.startswith("Uaaah"):                                             # yawns
        return glide(1.9, [(0, 300), (.7, 430), (1.1, 420), (1.9, 230)], "uaao", [(0, 0), (.35, .8), (1.1, .8), (1.9, 0)]) * .9
    if text.startswith("Ah... aah"):
        return np.concatenate([glide(.35, [(0, 300), (.35, 350)], "a"), np.zeros(int(.28 * RATE), np.float32), glide(.6, [(0, 340), (.6, 470)], "a", [(0, 0), (.5, 1), (.6, 0)])]) * .8
    if "TCHOO" in text:                                                      # sneezes
        n = int(.55 * RATE)
        x = np.zeros(n, np.float32)
        k = int(.16 * RATE)
        x[:k] += _hiss(2400, 7500, k, rng) * np.interp(np.arange(k), [0, 300, k], [0, 1, .3])
        g = glide(.42, [(0, 560), (.42, 230)], "u", [(0, 0), (.02, 1.2), (.42, 0)])
        x[int(.10 * RATE):int(.10 * RATE) + len(g)] += g
        return x
    if text.startswith("Hic"):
        return glide(.085, [(0, 430), (.085, 980)], "i", [(0, 0), (.006, 1.2), (.07, 1.2), (.085, 0)])
    if text.startswith("Hihihi"):
        return np.concatenate([np.concatenate([_hiss(1200, 4500, 1300, rng) * .16, glide(.085, [(0, 620 - 45 * i), (.085, 540 - 45 * i)], "i"), np.zeros(700, np.float32)]) for i in range(5)])
    if text.startswith("Gulp"):
        return glide(.3, [(0, 420), (.12, 230), (.3, 520)], "ou")
    if text.startswith("Pop!"):
        return glide(.07, [(0, 900), (.07, 260)], "o", [(0, 0), (.003, 1.4), (.07, 0)])
    if text.startswith("Hnn"):                                               # 120 kg on the way up
        n = int(1.25 * RATE)
        g = glide(1.25, [(0, 150), (.25, 215), (.8, 262), (1.05, 285), (1.25, 190)], "uea", [(0, 0), (.08, .7), (.9, 1), (1.12, .9), (1.25, 0)], .7)
        x = np.arange(len(g)) / RATE
        return (g * (.82 + .18 * np.sin(2 * np.pi * 15 * x)) + _hiss(500, 2600, len(g), rng) * .10 * np.interp(x, [0, .2, 1.1, 1.25], [0, 1, 1, 0])).astype(np.float32)[:n]
    if text.startswith("Phew"):
        n = int(.75 * RATE)
        return (_hiss(700, 3600, n, rng) * np.interp(np.arange(n) / n, [0, .15, 1], [0, .4, 0]) + glide(.75, [(0, 420), (.75, 240)], "u", [(0, 0), (.1, .4), (.75, 0)])).astype(np.float32)[:n]
    if text.startswith("Hm hm"):                                             # hums a tune
        out = []
        for st, d in ((0, .26), (4, .26), (7, .26), (4, .26), (9, .5), (7, .7)):
            f = 262 * 2 ** (st / 12)
            x = t(d)
            out.append(_sing((f * (1 + .008 * np.sin(34 * x))).astype(np.float32), np.interp(x, [0, .04, d - .06, d], [0, 1, .8, 0]).astype(np.float32), np.full(len(x), 290, np.float32), np.full(len(x), 950, np.float32)))
        return np.concatenate(out)

    # ---- a sentence, letter by letter
    text = text.strip()[:60].translate(_DIGITS)
    low, L = text.lower(), RATE // LETTERS
    n = len(low) * L + (L * 2 if len(low) < 3 else L // 2)                   # a number alone: "ooone"
    note, amp, f1, f2 = (np.zeros(n, np.float32) for _ in range(4))
    noise = np.zeros(n, np.float32)
    words = [c.isalpha() for c in low]
    last = max((i for i, a in enumerate(words) if a), default=0)
    tone, cur, seen = [0, 2, 4, 7, 9], 0.0, False
    fa, fb = _V["a"]
    vol = 1.0
    for i, c in enumerate(low):
        a, b = i * L, (i + 1) * L if i < len(low) - 1 else n
        vowel = c in _V and not (c == "y" and i + 1 < len(low) and low[i + 1] in "aeiou")
        if vowel and not (i and low[i - 1] in _V):                           # a new syllable: another note
            st = rng.choice([x for x in tone if x <= jump + 1])
            cur = float(st) - jump / 2 - 1.6 * i / max(1, len(low)) + (3 if text[i].isupper() or (i and text[i - 1].isupper() and len(text) > 1 and text[i - 1:i + 2].isupper()) else 0)
            left = sum(1 for k in range(i + 1, last + 1) if low[k] in _V and low[k - 1] not in _V)
            if left < 2:                                                     # the end of the sentence goes up or down
                up = 6 if text.endswith("?") else end
                cur = up * (1.0 if left == 0 else 0.45) - 1
            vol = float(rng.uniform(.8, 1.0))
            seen = True
        note[a:b] = cur
        if vowel:
            amp[a:b], (fa, fb) = vol, _V[c]
        elif c in _C:
            amp[a:b], (fa, fb) = .42 * vol, _C[c]
            if c in "bdgj":
                amp[a:a + L // 3] = .04
        f1[a:b], f2[a:b] = fa, fb
        if c in _H and not (c == "h" and i and low[i - 1] in "sct"):
            lo, hi, v = (2300, 5600, .30) if low[i:i + 2] in ("sh", "ch") else _H[c]
            m = L if c in "szxcfhvj" else L // 2
            at = a if m == L else a + L // 3                                 # t, k, p: a short silence, then the click
            m = min(m + (L if low[i:i + 2] in ("sh", "ch") else 0), n - at)
            e = np.interp(np.arange(m) / m, [0, .2, .7, 1], [0, 1, .8, 0]) if c in "szxcfhvj" else np.exp(-np.arange(m) / (.010 * RATE))
            noise[at:at + m] += _hiss(lo, hi, m, rng) * e.astype(np.float32) * v
    if not seen:
        amp[:] = np.where(amp > 0, .5, 0)
    x = np.arange(n) / RATE
    f0 = hz * 2 ** (_smooth(note, 28) / 12) * (1 + vd * np.sin(2 * np.pi * vr * x + rng.uniform(0, 6)))
    amp = _smooth(amp, 14)
    amp[-400:] *= np.linspace(1, 0, 400)
    out = _sing(f0.astype(np.float32), amp, _smooth(f1, 26), _smooth(f2, 26), rough) + noise
    on = np.abs(out) > 0.02
    rms = float(np.sqrt((out[on] ** 2).mean())) if on.any() else 1.0             # every sentence equally loud
    out *= min(2.0, 0.19 / rms) * loud
    return np.tanh(out).astype(np.float32)


# ------------------------------------------------------------------ player ---
class Player:
    def __init__(self, cfg, changed=lambda: None, sim=False, folder=None, free=lambda: True):
        self.cfg = cfg                                    # config.json -> "audio" (kept by the server)
        for k, v in DEFAULTS.items():
            cfg.setdefault(k, v)
        self.changed = changed                            # called (any thread) when the page should know
        self.sim = sim
        self.dir = pathlib.Path(folder or HERE / "music")
        self.lock = threading.RLock()
        self.track = None                                 # {"name","kind","id","len","data" or "wave"}
        self.pos = 0                                      # samples
        self.paused = False
        self.fx = []                                      # [array, position] played over the music
        self.err = ""
        self.note = ""                                    # the last trouble with the card, for the page, until a sound works again
        self.next_look = 0.0                              # no card: when the player looks for it again by itself
        self.t0 = time.monotonic()
        self.gain = 0.0
        self.wake = threading.Event()
        self.quit = False
        self.songs = self._builtin()
        self.meta = {}
        self.heard_at = (0.0, 0.0)                        # clock, second of the song that is heard then (smooth)
        self.delay = DELAY                                # s from here to the ear, as long as it can't be measured
        self.lost = 0.0                                   # s: the card's own counter starts again after a gap in the sound
        self.told = False                                 # the measured delay is in the log
        self.here = None                                  # a song that plays on a phone or laptop: the page tells
        self.beats = beats.Beats(self.dir, free) if beats and np is not None else None         # free(): not during a run
        self.scan()
        self.dev, self.card = ("sim", "simulator") if sim else find_card()
        self.cache = {}
        self.tick = None                                  # beats of the sync test
        if np is None:
            self.err = "numpy is missing: start the server with ~/htf-venv/bin/python"
        else:
            threading.Thread(target=self._loop, daemon=True, name="audio").start()

    # ---- library
    def _builtin(self):
        """The tunes of the page (static/game/app.js, the same as on the buzzer)."""
        try:
            s = (HERE / "static" / "game" / "app.js").read_text(encoding="utf-8")
            s = s.split("/*SONGS-BEGIN*/", 1)[1].split("/*SONGS-END*/", 1)[0]
            return json.loads(s[s.index("["):s.rindex("]") + 1])[:-2]          # without Charge and Funeral
        except Exception as e:
            log.warning("songs: %s", e)
            return []

    def scan(self):
        files = {}
        try:
            old = json.loads((self.dir / "index.json").read_text(encoding="utf-8"))
        except Exception:
            old = {}
        if self.dir.is_dir():
            for f in sorted(self.dir.glob("*.wav"), key=lambda p: p.name.lower()):
                try:
                    with wave.open(str(f)) as w:
                        if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, RATE):
                            continue
                        files[f.stem] = {"len": round(w.getnframes() / RATE, 1), **{k: (old.get(f.stem) or {}).get(k, 0) for k in ("bpm", "off")},
                                         **{k: (old.get(f.stem) or {}).get(k, "") for k in ("title", "group")}}
                except Exception:
                    continue
        self.meta = files
        self._listen()

    def _listen(self):
        """The songs are examined once, in the background: where every beat is, how loud each part is (beats.py)."""
        if self.beats:
            self.beats.library([self.dir / f"{k}.wav" for k in self.meta], [notes for _, notes in self.songs])

    def _beat_key(self, kind, key):
        try:
            return self.beats.tune_key(self.songs[int(key)][1]) if kind == "song" else self.beats.file_key(self.dir / f"{key}.wav") if key in self.meta else None
        except (AttributeError, OSError, IndexError, ValueError, TypeError):
            return None

    def here_is(self, req):
        """The page plays a song itself (kind, key, pos), told every 2 s; without a song: it is over."""
        kind, key = req.get("kind"), req.get("key")
        if kind not in ("song", "file"):
            self.here = None
            return True, ""
        old = self.here
        k = old["key"] if old and (old["kind"], old["id"]) == (kind, key) else self._beat_key(kind, key)
        if not k:
            return False, "no such song"
        now, pos = time.monotonic(), float(req.get("pos") or 0)
        if old and old["key"] == k:                       # the same song goes on. A message can only be late, never early: the quickest one is right
            late = old["pos"] + now - old["t"] - pos
            if 0 < late < 0.11:                           # (the page tells a jump of 0.12 s or more at once)
                pos += late * 0.95
        self.here = {"kind": kind, "id": key, "key": k, "pos": pos, "t": now,
                     "vol": max(0, min(100, float(req.get("vol", 70)))),
                     "name": self.songs[int(key)][0] if kind == "song" else self.title(key), "len": sum(m for _, m in self.songs[int(key)][1]) / 1000 if kind == "song" else self.meta[key]["len"]}
        return True, ""

    def heard(self):
        """What is heard now: (name, key, its beats or None, second, volume, file name or None), or None. The robot's speaker comes first, then a phone or laptop."""
        now = time.monotonic()
        with self.lock:
            tr, h = self.track, self.here
            if tr and not self.paused:
                if not self.heard_at[0]:
                    return None                           # nothing came out yet
                name, key, pos, vol = tr["name"], tr.get("key"), self.heard_at[1] + min(0.25, now - self.heard_at[0]) - self.cfg["sync"] / 1000, self.cfg["volume"]
                file = tr["id"] if tr["kind"] == "file" else None
            elif h and now - h["t"] < 5 and h["pos"] + now - h["t"] < h["len"]:
                name, key, pos, vol = h["name"], h["key"], h["pos"] + now - h["t"], h["vol"]
                file = h["id"] if h["kind"] == "file" else None
            else:
                return None
        d = self.tick if key == "test" else self.beats.get(key) if self.beats and key else None
        return name, key, d, max(0.0, pos), vol, file

    def _card_says(self, p):
        """What Linux knows about the sound: (samples the card has played, samples it still has, bytes in the pipe, rate, samples in one
        portion of the card). False = the card hasn't begun yet, None = Linux doesn't tell."""
        try:
            import fcntl
            import termios
            m = re.match(r"plughw:CARD=([^,]+),DEV=(\d+)", self.dev or "")
            d = pathlib.Path("/proc/asound", m[1], f"pcm{m[2]}p", "sub0")
            s = (d / "status").read_text()
            if "RUNNING" not in s:
                return False
            hw = (d / "hw_params").read_text()
            n = lambda k, x: int(re.search(rf"^{k}\s*:\s*(-?\d+)", x, re.M)[1])
            return n("hw_ptr", s), n("delay", s), int.from_bytes(fcntl.ioctl(p.stdin, termios.FIONREAD, b"\0" * 4), sys.byteorder), n("rate", hw), n("period_size", hw)
        except Exception:
            return None

    def _wait(self, p, sent):
        """How many seconds of sound were sent but not heard yet: pipe + aplay + card. Measured, because the pipe and the buffer of the
        card are not as big as we asked for, that depends on the Pi and its Linux. False = nothing is heard yet, None = can't be measured."""
        c = self._card_says(p)
        if not c:
            return c
        played, left, pipe, rate, part = c[0] / c[3], c[1] / c[3], c[2] / 4 / RATE, c[3], c[4] / c[3]
        w, least = sent * CHUNK / RATE - played, left + pipe  # aplay itself holds up to one portion between the pipe and the card
        if not least - 0.03 < w - self.lost < least + 2 * part + 0.03:
            self.lost = w - least - part / 2                  # the sound had a gap: the card counts from 0 again
        return w - self.lost

    def _tick(self, now, wait=None):
        """The card takes the sound in pieces: this clock runs evenly, and is right to a few milliseconds."""
        raw = self.pos / RATE - (0 if self.sim else self.delay if wait is None else wait)
        t, s = self.heard_at
        s += now - t
        d = raw - s                                       # measured: some cards count in steps, always behind, so the highest value is right
        self.heard_at = (now, raw if abs(d) > 0.12 else s + d * (0.06 if wait is None else 0.3 if d > 0 else 0.02))

    def add_file(self, tmp, name, bpm=0, off=0):
        """A checked upload becomes a song. Returns (ok, text)."""
        try:
            with wave.open(str(tmp)) as w:
                good = (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, RATE) and w.getnframes() > RATE
        except Exception:
            good = False
        if not good:
            pathlib.Path(tmp).unlink(missing_ok=True)
            return False, "not a usable sound file"
        if (self.dir / f"{name}.wav").exists():            # never over another song (it can have a new name on the page)
            if filecmp.cmp(tmp, self.dir / f"{name}.wav", shallow=False):
                pathlib.Path(tmp).unlink(missing_ok=True)
                return True, name
            n, base = 2, name[:54].strip(" .")
            while (self.dir / f"{base} ({n}).wav").exists():
                n += 1
            name = f"{base} ({n})"
        os.replace(tmp, self.dir / f"{name}.wav")
        self.scan()
        try:
            self.meta[name]["bpm"] = max(0, min(300, float(bpm or 0)))        # beats per minute and the first beat (s)
            self.meta[name]["off"] = max(0, min(5, float(off or 0)))
            self._save_index()
        except Exception as e:
            log.warning("music index: %s", e)
        self.changed()
        return True, name

    def _save_index(self):
        tmp = self.dir / "index.tmp"                       # first complete, then in place: names survive a power cut
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(json.dumps(self.meta, ensure_ascii=False, indent=1))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.dir / "index.json")

    def title(self, name):
        return self.meta[name].get("title") or name

    def names(self):
        """Your songs in the order of the page: by group, then by name; songs without a group last."""
        g = lambda k: self.meta[k].get("group") or ""
        return sorted(self.meta, key=lambda k: (not g(k), g(k).casefold(), self.title(k).casefold()))

    def edit(self, name, title, group):
        """A new name and group for the page. The sound file keeps its own name and is not touched."""
        if name not in self.meta:
            return False, "no such song"
        title, group = clean_title(title), clean_title(group, 24)
        if not title:
            return False, "the name is empty"
        others = [k for k in self.meta if k != name]
        if any(self.title(k).casefold() == title.casefold() for k in others):
            return False, f"another song is already called {title}"
        group = next((g for g in (self.meta[k].get("group") or "" for k in others) if g.casefold() == group.casefold()), group)     # "dance" = "Dance"
        old = dict(self.meta[name])
        self.meta[name].update(title=title, group=group)
        try:
            self._save_index()
        except OSError as e:
            self.meta[name].update(old)
            return False, f"not saved: {e.strerror}"
        with self.lock:
            if self.track and self.track["kind"] == "file" and self.track["id"] == name:
                self.track["name"] = title
        self.changed()
        return True, title

    def delete(self, name):
        if name not in self.meta:
            return False, "no such song"
        with self.lock:
            if self.track and self.track["kind"] == "file" and self.track["id"] == name:
                self._stop()
        (self.dir / f"{name}.wav").unlink(missing_ok=True)
        self.meta.pop(name, None)
        self._save_index()
        self._listen()
        self.changed()
        return True, ""

    # ---- control
    def ready(self):
        """Look for the driver again (right after the Pi starts it can be late, or another program has the card)."""
        if not self.dev:
            self.dev, self.card = find_card()
        return bool(self.dev) and np is not None

    def why(self):
        return self.err or {"no driver yet": "no sound driver for the speaker. Run speaker_setup.bat once"}.get(self.card, self.card)

    def play(self, kind, key, slot=None):
        """slot: the slot machine wants it, ("win" or "lose", with its video?). Such a song plays once, also with loop or shuffle on."""
        if not self.ready():
            return False, self.why()
        if kind == "song":
            i = int(key)
            if not 0 <= i < len(self.songs):
                return False, "no such song"
            name, notes = self.songs[i]
            if i not in self.cache:
                self.cache = {i: render_song(notes)}        # only the last one is kept (memory)
            data = self.cache[i]
            tr = {"name": name, "kind": "song", "id": i, "data": data, "len": sum(m for _, m in notes) / 1000}
        else:
            if key not in self.meta:
                return False, "no such song"
            tr = {"name": self.title(key), "kind": "file", "id": key, "len": self.meta[key]["len"], "bpm": self.meta[key].get("bpm", 0), "off": self.meta[key].get("off", 0),
                  "data": np.memmap(self.dir / f"{key}.wav", np.int16, "r", offset=self._data_at(self.dir / f"{key}.wav"))}
        tr["key"], tr["slot"] = self._beat_key(kind, key), slot
        with self.lock:
            self.track, self.pos, self.paused = tr, 0, False
            self.heard_at = (0.0, 0.0)
        self.wake.set()
        self.changed()
        return True, tr["name"]

    def test(self, on=True):
        """Sync test: tock on the speaker, tick on the buzzer, flash of the LEDs, all three on the same beat."""
        tr = self.track
        if not on:
            return self.stop(False) if tr and tr["kind"] == "test" else (True, "")
        if not self.ready() or not self.beats:
            return False, self.why() or "beats.py is missing"
        first, step, n = TEST
        self.tick = self.tick or beats.test_beats(first, step, n)
        tr = {"name": "Sync test", "kind": "test", "id": 0, "data": render_test(), "len": first + step * n, "key": "test", "bpm": round(60 / step), "off": first}
        with self.lock:
            self.track, self.pos, self.paused = tr, 0, False
            self.heard_at = (0.0, 0.0)
        self.wake.set()
        self.changed()
        return True, tr["name"]

    @staticmethod
    def _data_at(path):
        """Where the samples start in the WAV file."""
        with open(path, "rb") as f:
            f.read(12)
            while True:
                h = f.read(8)
                if len(h) < 8:
                    return 44
                n = int.from_bytes(h[4:], "little")
                if h[:4] == b"data":
                    return f.tell()
                f.seek(n + (n & 1), 1)

    def sound(self, name):
        if not self.ready():
            return False, self.why()
        with self.lock:
            self.fx = self.fx[-3:] + [[render_sound(name), 0]]
        self.wake.set()
        return True, name

    def speak(self, text, mood="calm"):
        """The face says something ("purr" as mood = it is stroked). Not while a song plays. True = it is talking."""
        if not self.dev or np is None or (self.track and not self.paused):
            return False
        purr = mood == "purr"
        with self.lock:
            if purr and any(len(f) > 2 and f[2] == "purr" and len(f[0]) - f[1] > 0.4 * RATE for f in self.fx):
                return True                                # still purring
        x = render_purr() if purr else render_voice(text, mood if isinstance(mood, str) else list(MOODS)[mood] if 0 <= mood < len(MOODS) else "calm")
        with self.lock:
            self.fx = [f for f in self.fx if len(f) < 3 or (purr and f[2] == "purr")][-3:] + [[x, 0, "purr" if purr else "voice"]]      # one sentence at a time
        self.wake.set()
        return True

    def clang(self):
        """Weight plates: the face is in the gym."""
        if not self.dev or np is None or (self.track and not self.paused):
            return False
        x = render_clang()
        with self.lock:
            self.fx = self.fx[-3:] + [[x, 0]]                                # (not a voice: goes on while it talks)
        self.wake.set()
        return True

    def _stop(self):
        self.track, self.pos, self.paused = None, 0, False

    def stop(self, sounds=True):
        with self.lock:
            self._stop()
            if sounds:
                self.fx = []
        self.changed()
        return True, ""

    def pause(self, on):
        with self.lock:
            self.paused = bool(on) and self.track is not None
        self.wake.set()
        self.changed()
        return True, ""

    def seek(self, s):
        with self.lock:
            if self.track:
                self.pos = int(max(0.0, min(float(s), self.track["len"] - 0.2)) * RATE)
        self.changed()
        return True, ""

    def order(self):
        """Next, previous and shuffle stay in the section that is playing: your songs, or the built-in tunes."""
        tr, files = self.track, [("file", k) for k in self.names()]
        return files if files and not (tr and tr["kind"] == "song") else [("song", i) for i in range(len(self.songs))]

    def next(self, step=1):
        L = self.order()
        if not L:
            return False, "no songs"
        tr = self.track
        k = L.index((tr["kind"], tr["id"])) if tr and (tr["kind"], tr["id"]) in L else -1
        if self.cfg["shuffle"] and len(L) > 1:
            n = int.from_bytes(os.urandom(2), "little") % (len(L) - 1)
            k = n + (n >= k >= 0)
        else:
            k = (k + step) % len(L)
        return self.play(*L[k])

    # ---- robot events
    def run_event(self, what):
        """start / done / stop of a line run."""
        if what == "start" and (self.cfg["quiet_run"] or self.track and self.track["kind"] == "test"):
            self.stop(False)
        if self.cfg["events"] and self.dev and np is not None:
            self.sound({"start": "Start", "done": "Win"}.get(what, "Stop"))

    def info(self):
        with self.lock:
            tr = self.track
            now = None
            if tr:
                now = {"name": tr["name"], "kind": tr["kind"], "id": tr["id"], "len": round(tr["len"], 2),
                       "pos": round(max(0.0, self.pos / RATE - (0 if self.sim else DELAY)), 2), "paused": self.paused, "bpm": tr.get("bpm", 0), "off": tr.get("off", 0)}
            return {"type": "audio", "ok": bool(self.dev) and not self.err, "card": self.card or "", "why": "" if self.dev and not self.err else self.why(),
                    "note": self.note,
                    "sim": self.sim, "now": now, "files": [{"name": k, **self.meta[k]} for k in self.names()],
                    "sounds": SOUNDS, **{k: self.cfg[k] for k in DEFAULTS}}

    # ---- the sound itself
    def _mix(self):
        """The next 23 ms as float32, or None when there is nothing to play."""
        out, busy, ended = np.zeros(CHUNK, np.float32), False, False
        with self.lock:
            tr = self.track
            if tr and not self.paused:
                d = tr["data"][self.pos:self.pos + CHUNK]
                x = d.astype(np.float32)
                out[:len(x)] = x / 32768.0 if d.dtype == np.int16 else x
                self.pos += CHUNK
                busy = True
                if self.pos >= min(len(tr["data"]), int(tr["len"] * RATE) + RATE // 2):
                    ended = True
            for f in self.fx:
                x = f[0][f[1]:f[1] + CHUNK]
                out[:len(x)] = out[:len(x)] * 0.55 + x
                f[1] += CHUNK
                busy = True
            self.fx = [f for f in self.fx if f[1] < len(f[0])]
        g = LIMIT * (max(0, min(100, self.cfg["volume"])) / 100) ** 1.7
        out *= np.linspace(self.gain, g, CHUNK, dtype=np.float32)          # no clicks when the volume moves
        self.gain = g
        return (np.clip(out, -LIMIT, LIMIT) if busy else None), ended

    def _open(self):
        if self.sim:
            return None
        p = subprocess.Popen(["aplay", "-q", "-D", self.dev, "-t", "raw", "-f", "S16_LE", "-c", "2", "-r", str(RATE),
                                 "--buffer-time=140000", "-"], stdin=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
        try:                                               # a short pipe: Stop and the volume are heard at once
            import fcntl
            n = fcntl.fcntl(p.stdin, 1031, 8192)           # F_SETPIPE_SZ. The Pi 5 has bigger memory pages and gives 16384
            self.delay = max(n, 8192) / 4 / RATE + BUFFER
        except (ImportError, OSError):
            pass
        return p

    def _rewind(self, n, late):
        """aplay didn't start: the last n pieces are played again. Not a sentence that comes too late: the mouth on the screen
        doesn't wait. True = there is still something to play."""
        with self.lock:
            on = self.track is not None and not self.paused
            if on:
                self.pos = max(0, self.pos - n * CHUNK)
            for f in self.fx:
                f[1] = max(0, f[1] - n * CHUNK)
            self.fx = [f for f in self.fx if len(f) < 3 or late < 0.7]
            self.gain = 0.0
            return bool(on or self.fx)

    def _loop(self):
        p, opened, idle, clock = None, False, 0, 0.0
        sent, bad = 0, 0.0                                 # pieces since aplay was started; since when it can't be started
        while not self.quit:
            now = time.monotonic()
            if not self.dev and now >= self.next_look:     # nobody has to press a button to get the sound back
                self.next_look = now + (5.0 if now - self.t0 < 180 else 30.0)
                if self.ready():
                    log.info("speaker: %s", self.card)
                    self.changed()
            x, ended = self._mix()
            if x is None:
                idle += 1
                if opened and idle > 40:                   # 1 s of silence: let the amplifier sleep
                    if p:
                        try:
                            p.stdin.close()
                            p.wait(2)
                        except Exception:
                            p.kill()
                    p, opened = None, False
                if not opened:
                    self.gain = 0.0
                    self.wake.wait(1.0)
                    self.wake.clear()
                    continue
                x = np.zeros(CHUNK, np.float32)
            else:
                idle = 0
            try:
                if not opened:
                    p, opened, clock, sent = self._open(), True, time.monotonic(), 0
                    self.lost, self.told = 0.0, False
                sent += 1
                if p:
                    s = (x * 32767).astype("<i2")
                    p.stdin.write(np.repeat(s, 2).tobytes())
                    p.stdin.flush()
                    if self.note and sent * CHUNK > RATE:  # a second of sound went out: all is well again
                        bad, self.note = 0.0, ""
                        self.changed()
                else:                                      # simulator: only the clock runs
                    clock += CHUNK / RATE
                    time.sleep(max(0.0, clock - time.monotonic()))
                w = self._wait(p, sent) if p else None
                if w is False and sent * CHUNK > RATE:     # it takes the sound, so it does play
                    w = None
                now = time.monotonic()
                if p and not self.told and sent * CHUNK > 3 * RATE:
                    self.told = True
                    log.info("speaker: heard %.0f ms after it is sent (%s, guess %.0f ms)", 1000 * (w or self.delay), "measured" if w else "can't be measured", 1000 * self.delay)
                with self.lock:
                    if self.track and not self.paused and w is not False:
                        self._tick(now, w)
            except Exception as e:
                msg = ""
                try:
                    msg = (p.stderr.read() or b"").decode(errors="replace").strip().splitlines()[-1]
                except Exception:
                    pass
                if p:
                    p.kill()
                    try:
                        p.wait(1)
                    except Exception:
                        pass
                p, opened = None, False
                now = time.monotonic()
                busy = "busy" in msg.lower()
                if not bad:                                # (once, not for every try)
                    bad = now
                    who = who_plays() if busy else ""
                    log.warning("speaker: %s %s%s", e, msg, f" (used by {who})" if who else "")
                    self.note = ("another program on the Pi is using the speaker" + (f": {who}" if who else "") if busy
                                 else re.sub(r"^aplay: \w+:\d+: ", "", msg)[-90:] or "the sound card stopped answering")
                    self.changed()
                if sent * CHUNK <= RATE and now - bad < PATIENCE and self._rewind(sent, now - bad):
                    time.sleep(0.4)                        # right after a start this is normal: the same sound once more
                    continue
                self.stop()
                self.dev, self.card, bad = None, self.note, 0.0
                self.next_look = now + 5.0
                self.changed()
                continue
            if ended:
                if self.track and (self.track["kind"] == "test" or self.track.get("slot")):
                    self.stop(False)
                elif self.cfg["loop"] and self.track:
                    with self.lock:
                        self.pos = 0
                    self.changed()
                elif self.track:
                    self.next() if self.cfg["shuffle"] else self.stop(False)

    def close(self):
        self.quit = True
        if self.beats:
            self.beats.close()
        self.wake.set()
