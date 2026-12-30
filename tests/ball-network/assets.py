"""Pieces of real pictures used in the computer-made ones: carpet, room, the robot's own arm.
Only from the first recording, before the ball came (pictures 0 to 110)."""
import glob, sys, cv2, math, numpy as np
src, out = sys.argv[1], sys.argv[2]
carpets, backs, arms = [], [], []
K = (464.5, 464.5, 322, 245.7)
for f in sorted(glob.glob(src + "/rec_20261215_180938/*_raw.jpg"))[:12]:
    im = cv2.imread(f).astype(np.float32) / 255
    lin = im ** 1.3
    # look at the floor from above: 3 mm per pixel
    h, p = 190.0, math.radians(25)
    pts = []
    for X, Y in ((-240, 250), (130, 250), (130, 620), (-240, 620)):
        z = Y * math.cos(p) + h * math.sin(p); y = h * math.cos(p) - Y * math.sin(p)
        pts.append((K[2] + K[0] * X / z, K[3] + K[1] * y / z))
    M = cv2.getPerspectiveTransform(np.float32(pts), np.float32([(0, 123), (123, 123), (123, 0), (0, 0)]))
    t = cv2.warpPerspective(lin, M, (124, 124), flags=cv2.INTER_AREA)
    t = np.hstack([t, t[:, ::-1]]); t = np.vstack([t, t[::-1]])
    carpets.append(np.tile(t, (5, 5, 1))[:1024, :1024])
    backs.append(cv2.resize(lin[0:110, 0:400], (128, 60)))
    m = np.zeros(im.shape[:2], np.uint8)
    cv2.circle(m, (478, 62), 74, 1, -1)                      # dome
    cv2.fillPoly(m, [np.int32([(418, 122), (470, 160), (520, 162), (575, 195), (640, 215), (640, 0), (540, 0), (545, 70)])], 1)
    arms.append((lin, cv2.GaussianBlur(m.astype(np.float32), (5, 5), 0)))
np.savez_compressed(out, carpets=np.array(carpets), backs=np.array(backs), arms_i=np.array([a for a, _ in arms]), arms_m=np.array([m for _, m in arms]))
