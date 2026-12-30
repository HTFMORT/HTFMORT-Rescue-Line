"""python measure.py <pi folder> <finder> [ai_min]   -> how many balls are found, how many false ones
 1. 215 real pictures of silver + black balls (never used for training)
 2. 55 pictures of HTFMORT's own camera: dark blue ball on the carpet, with depth"""
import sys, json, math, time, glob, os, numpy as np, cv2, logging
sys.path.insert(0, sys.argv[1]); import vision
logging.disable(50)
P = dict(vision.DEFAULTS)
P["finder"] = sys.argv[2]
if len(sys.argv) > 3: P["ai_min"] = float(sys.argv[3])
d = np.load("/tmp/w/real.npz"); I, L = d["vi"], d["vl"]
def score(found, truth, tol=0.5):
    """-> hits, right colour, false, missed; truth: x, y, r, class, sure"""
    used, hit, col, false, err = set(), 0, 0, 0, []
    for f in found:
        q = [(math.hypot(f["x"] - t[0], f["y"] - t[1]) / t[2], k) for k, t in enumerate(truth) if k not in used]
        q = [x for x in q if x[0] < tol and 0.6 < f["r"] / truth[x[1]][2] < 1.65]
        if q:
            k = min(q)[1]; used.add(k)
            if truth[k][4]: hit += 1; col += f["color"] == ("silver", "black")[int(truth[k][3])]; err.append((min(q)[0], f["r"] / truth[k][2]))
        elif not any(not t[4] and math.hypot(f["x"] - t[0], f["y"] - t[1]) < 1.3 * t[2] for t in truth): false += 1
    return hit, col, false, sum(1 for t in truth if t[4]), err
R = np.zeros(4); E = []; ms = []; by = {}
det = vision.Detector(P)
for i in range(len(I)):
    tr = [list(x[1:]) for x in L[L[:, 0] == i]]
    for t in tr:
        if t[2] < 5: t[4] = 0
    t0 = time.time(); c = [x for x in det.detect(I[i], None, (330, 330, 320, 132))[0] if x["ok"]]; ms.append(time.time() - t0)
    h, k, f, n, e = score(c, tr); R += (h, k, f, n); E += e
print(f"real balls: found {R[0]:.0f} of {R[3]:.0f} ({R[0]/R[3]:.1%}), colour right {R[1]:.0f}, false {R[2]:.0f} in {len(I)} pictures, {1000*np.median(ms):.0f} ms")
if E: E = np.array(E); print("   centre off by %.3f r (median), %.3f r (worst 5 %%), size x%.2f" % (np.median(E[:, 0]), np.percentile(E[:, 0], 95), np.median(E[:, 1])))
T = {"180938": {120: (353, 287), 130: (353, 287), 140: (353, 287), 150: (425, 285), 160: (445, 317), 170: (489, 317), 180: (489, 317), 190: (489, 317), 200: (486, 314), 210: None, 220: (338, 335)},
     "181132": {0: (128, 220), 10: (141, 218), 20: (123, 218), 30: (125, 215), 40: (143, 215), 50: (128, 215), 60: (141, 215), 70: (141, 215), 80: (146, 215), 90: None, 100: None, 110: (412, 238), 120: (476, 353), 130: (458, 376), 140: (458, 404), 150: (343, 353), 160: (466, 371), 170: (461, 384)},
     "181237": {0: (284, 174), 15: (335, 174), 30: (317, 174), 45: (338, 174), 60: (307, 174), 75: (315, 174), 90: (307, 174), 105: (317, 174), 120: (289, 174), 135: (317, 174), 150: (317, 174), 165: (338, 174), 180: (315, 174), 195: (317, 174)}}
B = "/mnt/user-data/uploads/HTFMORT_hwtest/pi/snapshots/"; tiles = []; hit = false = n = 0; ms = []; miss = []
for rec, tr in T.items():
    det = vision.Detector(P); K = json.load(open(B + "rec_20261215_180938/meta.json"))["K"]
    for f in sorted(glob.glob(B + f"rec_20261215_{rec}/*_raw.jpg")):
        i = int(os.path.basename(f)[:4]); im = cv2.imread(f); dp = cv2.imread(f.replace("_raw.jpg", "_depth.png"), -1)
        t0 = time.time(); c = det.detect(im, dp, K)[0]; ms.append(time.time() - t0)
        ok = [x for x in c if x["ok"]]; t = tr.get(i, 0)
        if t is not None:
            near = [x for x in ok if t and math.hypot(x["x"] - t[0], x["y"] - t[1]) < 28]
            false += len(ok) - min(1, len(near))
            if t: n += 1; hit += bool(near); miss += [] if near else [f"{rec[-4:]}/{i}"]
        for x in c: cv2.circle(im, (int(x["x"]), int(x["y"])), int(x["r"]), (0, 255, 0) if x["ok"] else (120, 120, 255), 2); (x["ok"] or cv2.putText(im, x["why"], (int(x["x"]) - 40, int(x["y"])), 0, .7, (120, 120, 255), 2))
        cv2.putText(im, f"{rec[-4:]}/{i}", (8, 28), 0, .9, (0, 255, 255), 2); tiles.append(cv2.resize(im, (320, 240)))
print(f"own camera: found {hit} of {n}, false {false}, {1000*np.median(ms):.0f} ms, missed {miss}")
while len(tiles) % 8: tiles.append(tiles[0] * 0)
cv2.imwrite(f"/tmp/w/out/own_{P['finder']}.jpg", np.vstack([np.hstack(tiles[k:k + 8]) for k in range(0, len(tiles), 8)]))
