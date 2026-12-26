import sys, json, cv2, numpy as np, math
sys.path.insert(0, "/path/to/repo/pi")
import vision
base = "/path/to/repo/pi/snapshots/" + (sys.argv[5] if len(sys.argv) > 5 else "rec_20261215_180938")
K = json.load(open(base + "/meta.json"))["K"]
params = dict(vision.DEFAULTS)
params.update(json.loads(sys.argv[1]) if len(sys.argv) > 1 else {})
frames = list(range(int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])))
det, trk, fol = vision.Detector(params), vision.Tracker(), vision.LockFollower()
lock, rows, tiles = None, [], []
lock_at = tuple(json.loads(sys.argv[6])) if len(sys.argv) > 6 else (352, 285)
for n, i in enumerate(frames):
    bgr = cv2.imread(f"{base}/{i:04d}_raw.jpg"); depth = cv2.imread(f"{base}/{i:04d}_depth.png", cv2.IMREAD_UNCHANGED)
    if bgr is None: continue
    now = n * 0.25 * int(sys.argv[4])
    cands, _ = det.detect(bgr, depth, K)
    trk.update([c for c in cands if c["ok"]], int(params["confirm"]), now)
    if lock is None:
        near = [t for t in trk.tracks.values() if t["conf"] and math.hypot(t["x"] - lock_at[0], t["y"] - lock_at[1]) < 60]
        if near: lock = near[0]["id"]
    if lock is not None and lock not in trk.tracks:
        rows.append((i, "LOST")); lock = None; lock_at = (0, 0)
    fol.update(bgr, depth, trk.tracks, lock, now, params)
    t = trk.tracks.get(lock) if lock is not None else None
    state = "-" if t is None else f"{t['src'] or '?'} miss{t['miss']} ({t['x']:.0f},{t['y']:.0f}) r{t['r']:.0f} score{fol.score}"
    rows.append((i, state))
    img = bgr.copy()
    for c in cands:
        cv2.circle(img, (int(c["x"]), int(c["y"])), int(c["r"]), (0, 255, 0) if c["ok"] else (0, 0, 255), 1)
    if t is not None:
        col = (255, 255, 0) if t["miss"] == 0 and t["src"] != "follow" else ((0, 200, 255) if t["miss"] == 0 else (128, 128, 128))
        cv2.circle(img, (int(t["x"]), int(t["y"])), int(t["r"]), col, 4)
        cv2.putText(img, f"{t['src']} {t['miss']}", (int(t["x"]) - 40, int(t["y"]) - int(t["r"]) - 8), 0, 0.8, col, 2)
    cv2.putText(img, str(i), (8, 30), 0, 1.0, (255, 255, 255), 2)
    tiles.append(cv2.resize(img, (256, 192)))
for r in rows: print(*r)
while len(tiles) % 7: tiles.append(np.zeros_like(tiles[0]))
sheet = np.vstack([np.hstack(tiles[k:k + 7]) for k in range(0, len(tiles), 7)])
cv2.imwrite("/tmp/det/replay.jpg", sheet, [cv2.IMWRITE_JPEG_QUALITY, 75])
