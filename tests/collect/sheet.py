import json, cv2, numpy as np, sys
rec, start, stop, step, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
base = "/path/to/repo/pi/snapshots/" + rec
rows = {}
for l in open(base + "/frames.jsonl"):
    r = json.loads(l); rows[r["i"]] = r
tiles = []
for i in range(start, stop, step):
    img = cv2.imread(f"{base}/{i:04d}_raw.jpg")
    if img is None: continue
    for c in rows[i]["cands"] or []:
        col = (0, 255, 0) if c["ok"] else (0, 0, 255)
        cv2.circle(img, (int(c["x"]), int(c["y"])), int(c["r"]), col, 2)
        cv2.putText(img, c["why"] or c["src"], (int(c["x"]) - 30, int(c["y"]) - int(c["r"]) - 4), 0, 0.6, col, 2)
    for t in rows[i]["tracks"]:
        if t["conf"] and t["miss"] == 0:
            cv2.drawMarker(img, (int(t["x"]), int(t["y"])), (255, 255, 0), cv2.MARKER_CROSS, 30, 3)
    co = rows[i]["collect"]
    cv2.putText(img, f"{i} {co['state']}", (8, 28), 0, 0.9, (255, 255, 255), 2)
    tiles.append(cv2.resize(img, (320, 240)))
while len(tiles) % 5: tiles.append(np.zeros_like(tiles[0]))
sheet = np.vstack([np.hstack(tiles[r:r + 5]) for r in range(0, len(tiles), 5)])
cv2.imwrite(out, sheet, [cv2.IMWRITE_JPEG_QUALITY, 78])
