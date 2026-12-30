"""Real pictures (YOLO labels) -> one file with pictures 640 x 264 and circles x, y, r, class, sure."""
import glob, sys, cv2, numpy as np
src, out = sys.argv[1], sys.argv[2]
def load(part):
    I, L, T = [], [], []
    for f in sorted(glob.glob(f"{src}/{part}/images/*.jpg")):
        im = cv2.imread(f); h, w = im.shape[:2]; i = len(I); I.append(im)
        T.append(cv2.resize(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), (40, 16), interpolation=cv2.INTER_AREA).astype(np.float32).ravel())
        for row in open(f.replace("/images/", "/labels/")[:-3] + "txt"):
            c, x, y, a, b = [float(v) for v in row.split()[:5]]
            x0, x1, y0, y1 = (x - a / 2) * w, (x + a / 2) * w, (y - b / 2) * h, (y + b / 2) * h
            bw, bh = x1 - x0, y1 - y0
            sx = -1 if x0 < 3 else 1 if x1 > w - 3 else 0          # cut off left / right
            sy = -1 if y0 < 3 else 1 if y1 > h - 3 else 0
            r, cx, cy, sure = (bw + bh) / 4, (x0 + x1) / 2, (y0 + y1) / 2, 1
            if sx and not sy and bw < 0.92 * bh:
                r = bh / 2; cx = x1 - r if sx < 0 else x0 + r
            elif sy and not sx and bh < 0.92 * bw:
                r = bw / 2; cy = y1 - r if sy < 0 else y0 + r
            elif sx and sy or max(bw, bh) > 1.45 * min(bw, bh):
                sure = 0; r = max(bw, bh) / 2                      # size unknown: don't learn it, don't punish it
            L.append((i, cx, cy, r, 1 - c, sure))                  # their 0 = black, ours 0 = silver
    T = np.array(T); T -= T.mean(1, keepdims=True); T /= np.linalg.norm(T, axis=1, keepdims=True)
    return np.array(I), np.array(L, np.float32), T
vi, vl, vt = load("valid"); ti, tl, tt = load("train")
s = (tt @ vt.T).max(1)
print("similar to a test picture:", [(q, int((s > q).sum())) for q in (0.9, 0.95, 0.97, 0.98, 0.99)])
keep = s < 0.97                                                    # almost the same picture as a test one: out
new = np.cumsum(keep) - 1
tl = tl[keep[tl[:, 0].astype(int)]]; tl[:, 0] = new[tl[:, 0].astype(int)]
print("train", keep.sum(), len(tl), "test", len(vi), len(vl))
np.savez(out, ti=ti[keep], tl=tl, vi=vi, vl=vl)
