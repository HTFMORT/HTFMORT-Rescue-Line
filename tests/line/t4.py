import sys, math
sys.path.insert(0, "/path/to/repo/pi")
import numpy as np, cv2
import simfield, linevision
w, h = 640, 480
fx = (w/2)/math.tan(math.radians(69/2)); K = (fx, fx, w/2, h/2)
cam = (0.07, 0.03, 0.22); th = math.radians(55)
f = simfield.Field("f_silver")
lv = linevision.LineVision({})
imgs=[]
for y in (0.50, 0.58, 0.62, 0.66):
    bgr, depth = f.render((0, y, 0), w, h, K, th, cam)
    obs = lv.process(bgr, depth, K)
    g = lv.geo
    bird = cv2.remap(bgr, g.mapx, g.mapy, cv2.INTER_LINEAR)
    hsv = cv2.cvtColor(bird, cv2.COLOR_BGR2HSV)
    r = int((g.ys[0] - (775 - y*1000)) / g.s)
    print(y, "silver", obs["silver"], "end", obs["end"], "floor", obs["floor_v"], "row", r, "V at strip", hsv[max(0,r-2):r+3, 45:55, 2].mean() if 0<=r<g.H else None, "S", hsv[max(0,r-2):r+3, 45:55, 1].mean() if 0<=r<g.H else None)
    imgs.append(cv2.resize(lv.render({}), (300, 255)))
cv2.imwrite("silver.jpg", np.hstack(imgs))
