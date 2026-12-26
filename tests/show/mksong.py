"""Test material made by ourselves: song.wav (48 s, 120 bpm: quiet start, verse, loud part, break, loud part), song.lrc, plain.txt, clip.mp4 (moving shapes with the same sound as pictures)."""
import numpy as np, wave, sys, os
out = sys.argv[1] if len(sys.argv) > 1 else "."; os.makedirs(out, exist_ok=True)
R = 44100; bpm = 120; b = 60 / bpm; N = 96; rng = np.random.default_rng(4)
x = np.zeros(int((N * b + 1) * R), np.float32)
def put(t, s, g=1.0):
    i = int(t * R); s = s[:len(x) - i]; x[i:i + len(s)] += g * s
def env(n, a, d): t = np.arange(n) / R; return np.minimum(t / a, 1) * np.exp(-t / d)
def tone(f, d, dec, h=(1, .5, .3, .2)): n = int(d * R); t = np.arange(n) / R; return sum(k * np.sin(2 * np.pi * f * (i + 1) * t) for i, k in enumerate(h)) * env(n, .008, dec)
n = int(.25 * R); t = np.arange(n) / R; kick = np.sin(2 * np.pi * (50 * t + 8 * (1 - np.exp(-t * 30)))) * np.exp(-t * 14)
snare = rng.normal(0, 1, n) * np.exp(-t * 22) * .5 + np.sin(2 * np.pi * 190 * t) * np.exp(-t * 25) * .4
hat = np.diff(rng.normal(0, 1, n + 1)) * np.exp(-t * 70) * .3
CH = [57, 53, 60, 55]; f = lambda m: 440 * 2 ** ((m - 69) / 12)
part = lambda k: 0 if k < 16 else 1 if k < 40 else 2 if k < 64 else 0 if k < 72 else 2                  # beats
for k in range(N):
    p = part(k); T = k * b; c = CH[k // 4 % 4]
    if p: put(T, kick, .9)
    if p and k % 2: put(T, snare, .6)
    if p: put(T + b / 2, hat, .7)
    if p == 2:
        for q in range(4): put(T + q * b / 4, tone(f(c + [12, 19, 24, 28][q]), .2, .09), .16)
    put(T, tone(f(c - 12), b, .3, (1, .6, .2)), .35 if p else .12)
    if k % 4 == 0:
        for m in (0, 3 if c in (57,) else 4, 7): put(T, tone(f(c + m), 4 * b, 1.2, (1, .2)), .12)
# the "voice": a sawtooth with a vowel sound, one note a word
LINES = [(8, "Wake up little robot"), (16, "Red lights on the floor tonight"), (20, "Seven motors counting one two three"), (24, "\u0623\u0646\u0627 \u0631\u0648\u0628\u0648\u062a \u0635\u063a\u064a\u0631 \u0623\u062d\u0628 \u0627\u0644\u0645\u0648\u0633\u064a\u0642\u0649"),
         (28, "Follow the line, non mollare mai"), (32, "HTFMORT \u064a\u0631\u0642\u0635 \u0643\u0644 \u0644\u064a\u0644\u0629"), (36, "Perch\u00e9 la notte \u00e8 nostra"),
         (40, "GO GO GO"), (44, "Dance on the grid"), (48, "GO GO GO"), (52, "\u0627\u0631\u0642\u0635 \u0645\u0639\u064a \u0627\u0644\u0622\u0646"), (56, "GO GO GO"), (60, "Dance on the grid"),
         (72, "GO GO GO"), (76, "Dance on the grid"), (80, "GO GO GO"), (84, "\u0627\u0631\u0642\u0635 \u0645\u0639\u064a \u0627\u0644\u0622\u0646")]
truth = []
for k, l in LINES:
    w = l.split(); step = min(1, 3.2 / len(w)); truth.append(k * b)
    for i, _ in enumerate(w):
        T = (k + i * step) * b; d = step * b * .85; m = int(d * R); tt = np.arange(m) / R; fr = f(CH[k // 4 % 4] + 12 + [0, 3, 7, 5, 3][i % 5]); s = 2 * ((fr * tt + .004 * np.sin(2 * np.pi * 5.5 * tt)) % 1) - 1
        S = np.fft.rfft(s); hz = np.fft.rfftfreq(m, 1 / R); S *= np.exp(-((hz - 700) / 260) ** 2) + .7 * np.exp(-((hz - 1200) / 300) ** 2) + .3 * np.exp(-((hz - 2600) / 400) ** 2)
        s = np.fft.irfft(S, m); put(T, s / (np.abs(s).max() + 1e-9) * np.minimum(np.minimum(tt / .03, 1), (d - tt) / .05), .30)
x = np.tanh(x * 1.1) * .8; pcm = (x * 32767).astype("<i2")
with wave.open(out + "/song.wav", "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(R); w.writeframes(pcm.tobytes())
open(out + "/song.lrc", "w", encoding="utf-8").write("[ti:Grid Runner]\n" + "".join(f"[{int(k*b)//60:02d}:{k*b%60:05.2f}]{l}\n" for k, l in LINES))
open(out + "/plain.txt", "w", encoding="utf-8").write("[Verse]\n" + "\n".join(l for _, l in LINES) + "\n")
try:
    import cv2
    v = cv2.VideoWriter(out + "/clip.webm", cv2.VideoWriter_fourcc(*"VP80"), 25, (640, 360)); print("video", v.isOpened())
    lev = [float(np.abs(x[int(i / 25 * R):int((i + 1) / 25 * R)]).mean()) for i in range(int(N * b * 25))]
    for i, a in enumerate(lev):
        T = i / 25; k = int(T / b); sc = k // 8 % 3; im = np.zeros((360, 640, 3), np.uint8); im[:] = [(60, 20, 30), (20, 40, 70), (50, 10, 60)][sc]; ph = T / b % 1
        if sc == 0: cv2.circle(im, (int(320 + 220 * np.sin(T * 3.14)), int(230 - 120 * abs(np.sin(ph * 3.14)))), int(50 + 120 * a), (80, 200, 255), -1)
        elif sc == 1:
            q = cv2.boxPoints(((320, 180), (220 + 200 * a, 220 + 200 * a), T * 90)); cv2.fillPoly(im, [q.astype(int)], (220, 120, 255)); cv2.circle(im, (320, 180), 40, (20, 20, 40), -1)
        else:
            cv2.circle(im, (320, 90), 45, (240, 230, 120), -1); o = int(40 * np.sin(ph * 6.28)); cv2.line(im, (320, 135), (320, 240), (240, 230, 120), 26); cv2.line(im, (320, 160), (210, 110 + o), (240, 230, 120), 20); cv2.line(im, (320, 160), (430, 110 - o), (240, 230, 120), 20); cv2.line(im, (320, 240), (260 + o, 340), (240, 230, 120), 22); cv2.line(im, (320, 240), (380 + o, 340), (240, 230, 120), 22)
        v.write(im)
    v.release()
except Exception as e: print("no video:", e)
