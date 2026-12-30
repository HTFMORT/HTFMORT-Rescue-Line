"""python gen.py <out> <first seed> <count>: computer-made pictures as 320 x 240, labels in pixels of that size."""
import sys, cv2, numpy as np, makeballs as M
cv2.setNumThreads(1)
if len(sys.argv) > 4: M.MATT, M.NEAR = 0.55, 0.4      # second set: matt silver balls, near ones
out, a, n = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
z = np.load("/tmp/w/assets.npz")
A = {"carpets": z["carpets"], "backs": z["backs"], "arms": list(zip(z["arms_i"], z["arms_m"]))}
I, L = np.zeros((n, 240, 320, 3), np.uint8), []
for i in range(n):
    im, b = M.make(np.random.default_rng(a + i), A)
    I[i] = cv2.resize(im, (320, 240), interpolation=cv2.INTER_AREA)
    L += [(i, x / 2, y / 2, r / 2, c, v) for x, y, r, c, v in b]
np.savez(f"{out}/syn_{a}.npz", I=I, L=np.array(L, np.float32))
