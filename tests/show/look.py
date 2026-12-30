# every scene for itself, with a word card: look.py <out.png>
import sys, base64, numpy as np
sys.path.insert(0, r"<robot folder>\pi"); sys.dont_write_bytecode = True
import beats, wave; from PIL import Image, ImageDraw, ImageFont; from core import Core
w = wave.open("mat/song.wav"); d = beats.analyse(np.frombuffer(w.readframes(w.getnframes()), "<i2")); d["dance"] = 9; d["palette"] = 0
print(d["meta"], d["beats"][:6])
f = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 26)
def card(words, big=False):
    ff = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 72) if big else f; x = 0; box = []
    for q in words: l = int(ff.getlength(q)) + 1; box.append((x, 0, l, 84 if big else 34)); x += l + 8
    W = x - 8; H = box[0][3]; im = Image.new("L", (W, H)); dr = ImageDraw.Draw(im)
    for q, b in zip(words, box): dr.text((b[0], -12 if big else -2), q, 255, ff)
    a = (np.asarray(im).astype(int) * 3 + 127) // 255; a = np.pad(a, ((0, 0), (0, -W % 4))).reshape(H, -1, 4); return W, H, box, (a[..., 0] << 6 | a[..., 1] << 4 | a[..., 2] << 2 | a[..., 3]).astype(np.uint8).tobytes()
def send(c, no, big, ms, ln, words):
    W, H, box, px = card(words, big); c.line(f"FY {no} {int(big)} {ms} {ln} {W} {H} {len(box)} " + " ".join(f"{x} {y} {w} {h} {i*45}" for i, (x, y, w, h) in enumerate(box)))
    for k in range(0, len(px), 900): c.line(f"FZ {no} {k} {base64.b64encode(px[k:k+900]).decode()}")
rows = []
COL = [("3fe6d4", "ff6fa8"), ("ff6fa8", "3fe6d4"), ("ff6fa8", "9d7bff"), ("3fe6d4", "9d7bff"), ("ffb81f", "5aa9ff"), ("5aa9ff", "ff6fa8")]
import cv2; cap = cv2.VideoCapture("mat/clip.webm"); vid = []
while True:
    ok, im = cap.read()
    if not ok: break
    vid.append(cv2.resize(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)[:, 80:560], (64, 48), interpolation=cv2.INTER_AREA))
c = Core(); D = beats.Dancer(); t = 0.0; T0 = 21.0
def step(sc, k):
    global t
    for l in D.lines(1 + t, "k", d, T0 + t, True, 70): c.line(l)
    if int(t * 20) % 10 == 0: c.line(f"FP {sc*10+k} -5 {sc} -1 {COL[sc][0]} {COL[sc][1]} {k}")
    if sc == 1 and int(t * 20) % 2 == 0:
        v = vid[int((T0 + t) * 25)]; v = np.clip(v / 14, 0, 15).astype(np.uint8); b = (v[:, ::2] << 4 | v[:, 1::2]).tobytes()
        for p in (0, 1): c.line(f"FI {int(t*20)} {p} 0 {base64.b64encode(b[p*768:p*768+768]).decode()}")
    c.run(50); t += .05
worst = 0
for sc in range(6):
    pics = []
    for k in range(3):
        for i in range(40):
            if i == 12: send(c, sc * 10 + k + 1, k == 1, 0, 1300, ["GO!"] if k == 1 else ["Dance", "on", "the", "grid"])
            step(sc, k); 
            if i > 9: worst = max(worst, c.d.check())
            if i in (3, 24): pics.append(c.rgb())
    rows.append(np.hstack(pics))
print("leftover pixels", worst, "info", [c.info(k) for k in range(8)])
Image.fromarray(np.vstack(rows)).save(sys.argv[1])
