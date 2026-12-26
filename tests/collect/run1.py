import sys, json, cv2, numpy as np, time
sys.path.insert(0, "/path/to/repo/pi")
import vision
base = "/path/to/repo/pi/snapshots/rec_20261215_180938"
meta = json.load(open(base + "/meta.json"))
K = meta["K"]; pi_params = meta["detector"]
for name, params in (("PI", pi_params), ("DEFAULT", dict(vision.DEFAULTS))):
    det = vision.Detector(params)
    for i in (156, 160, 164, 168, 176, 180):
        bgr = cv2.imread(f"{base}/{i:04d}_raw.jpg"); depth = cv2.imread(f"{base}/{i:04d}_depth.png", cv2.IMREAD_UNCHANGED)
        for _ in range(3): cands, _ = det.detect(bgr, depth, K)     # warm the floor plane
        good = [(round(c["x"]), round(c["y"]), round(c["r"]), c["src"]) for c in cands if c["ok"]]
        bad = [(round(c["x"]), round(c["y"]), round(c["r"]), c["why"]) for c in cands if not c["ok"]][:4]
        print(name, i, "OK:", good, " rejected:", bad)
print("depth dtype", depth.dtype, depth.shape, "valid share", round(float((depth > 0).mean()), 2), "floor", det.floor_info)
