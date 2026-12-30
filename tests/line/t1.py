import sys, math, time
sys.path.insert(0, "/path/to/repo/pi")
import numpy as np, cv2
import simfield, linevision
w, h = 640, 480
fx = (w/2)/math.tan(math.radians(69/2)); K = (fx, fx, w/2, h/2)
cam = (0.07, 0.03, 0.22)
th = math.radians(55)
for name, pose in [("f_curves", (0, 0.0, 0)), ("f_cross_L", (0, 0.20, 0)), ("f_cross_L", (0, 0.33, 0)), ("f_curves",(0.0,0.2,0.0)), ("f_silver",(0,0.45,0)), ("f_obst",(0,0.4,0)), ("f_gap",(0,0.25,0))]:
    f = simfield.Field(name)
    bgr, depth = f.render(pose, w, h, K, th, cam)
    lv = linevision.LineVision({})
    t0=time.time()
    for _ in range(5): obs = lv.process(bgr, depth, K)
    dt=(time.time()-t0)/5*1000
    print(name, pose, f"{dt:.1f} ms", "line", obs["line"], "entry_x", obs["entry_x"] and round(obs["entry_x"]), "ynear", round(obs["y_near"]),
          "exits", [(e["side"], round(e["x"]), round(e["y"]), round(e["ang"])) for e in obs["exits"]],
          "end", obs["end"] and (round(obs["end"]["x"]), round(obs["end"]["y"])), "gap", obs["gap"],
          "markers", [(m["side"], m["pos"], m["cross_y"] and round(m["cross_y"])) for m in obs["markers"]],
          "red", obs["red"], "silver", obs["silver"], "obst", obs["obstacle"], "floor", obs.get("floor_v"))
    cv2.imwrite(f"{name}_{pose[1]}.jpg", np.hstack([cv2.resize(bgr,(400,300)), cv2.resize(lv.render({}),(400,300))]))
