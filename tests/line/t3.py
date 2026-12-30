import sys, math
sys.path.insert(0, "/path/to/repo/pi")
import numpy as np, cv2
import simfield, linevision
w, h = 640, 480
fx = (w/2)/math.tan(math.radians(69/2)); K = (fx, fx, w/2, h/2)
cam = (0.07, 0.03, 0.22); th = math.radians(55)
f = simfield.Field("f_curves")
lv = linevision.LineVision({})
imgs=[]
for d in (250, 200, 150, 120, 100, 80):
    pose = ((400-d)/1000, 0.5, -math.pi/2)
    bgr, depth = f.render(pose, w, h, K, th, cam)
    obs = lv.process(bgr, depth, K)
    print(d, "exits", [(e["side"], round(e["x"]), round(e["y"]), round(e["tx"]), round(e["ty"])) for e in obs["exits"]], "end", obs["end"], "target", obs["target"])
    imgs.append(cv2.resize(lv.render({}), (300, 255)))
cv2.imwrite("corner.jpg", np.vstack([np.hstack(imgs[:3]), np.hstack(imgs[3:])]))
