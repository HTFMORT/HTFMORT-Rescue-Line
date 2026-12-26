# is the video on the screen the video of the show? check.py <pi> <music> <song> <out.raw> <picture.png>
import sys, pathlib, json; sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
import numpy as np, cv2
M = pathlib.Path(sys.argv[2])/"shows"; h = json.loads((M/f"{sys.argv[3]}.json").read_text("utf-8")); B = (M/h["bin"]).read_bytes(); sh = h["video"]["sharp"]; a = np.concatenate([[0], np.cumsum(sh["sizes"])]) + sh["at"]
J = [cv2.resize(cv2.imdecode(np.frombuffer(B[a[i]:a[i+1]], np.uint8), 1), (320, 240)).astype(np.float32) for i in range(min(len(a)-1, 140))]
r = np.fromfile(sys.argv[4], "<u2").reshape(-1, 240, 320); f = np.stack([(r & 31) * 8.2, (r >> 5 & 63) * 4.05, (r >> 11) * 8.2], -1).astype(np.float32)
bad = n = 0; W = 0; P = []
for i in range(25, len(f)):
    e = np.array([np.abs(f[i] - J[k]).mean(-1).reshape(24, 10, 320).mean((1, 2)) for k in range(max(0, i-4), min(len(J), i+3))]).min(0); n += 1; W = max(W, e.max()); bad += (e > 25).any(); P.append(e.max())
print(f"{n} pictures, {bad} with a broken strip, worst strip {W:.0f} of 255"); w = sorted(range(25, len(f)), key=lambda i: -P[i-25]); cv2.imwrite(sys.argv[5], np.hstack([f[w[0]], f[w[len(w)//4]], f[w[len(w)//2]]]).astype(np.uint8))
