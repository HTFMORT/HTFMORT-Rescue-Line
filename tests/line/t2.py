import sys, math
sys.path.insert(0, "/path/to/repo/pi")
import numpy as np, cv2
import simfield, linevision
w, h = 640, 480
fx = (w/2)/math.tan(math.radians(69/2)); K = (fx, fx, w/2, h/2)
cam = (0.07, 0.03, 0.22); th = math.radians(55)
f = simfield.Field("f_obst")
bgr, depth = f.render((0,0.4,0), w, h, K, th, cam)
lv = linevision.LineVision({})
g = lv.geometry(K, (w,h))
X,Y,H,ok = g.depth_points(depth,4)
print(depth.dtype, depth.max(), (depth>0).mean())
tall = ok & (H>90)
print("tall", tall.sum(), "Y range", Y[tall].min() if tall.any() else None, Y[tall].max() if tall.any() else None)
print("floor heights", np.percentile(H[ok & ~tall], [5,50,95]))
i = np.argwhere(tall)[:5]; print(i, X[tall][:5], Y[tall][:5], H[tall][:5], depth[::4,::4][tall][:5])
hit, free = lv._obstacle(depth, g)
print(hit, free)
c=lv.cfg; front=120
corr = tall & (np.abs(X) < 100) & (Y > front - 30) & (Y < front + 110)
m = cv2.morphologyEx(corr.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
print(corr.sum(), m.sum(), m.shape, Y.shape, Y[m>0][:5])
