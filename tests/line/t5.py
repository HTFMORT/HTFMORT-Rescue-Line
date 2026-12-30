import sys, math
sys.path.insert(0, "/path/to/repo/pi")
import numpy as np
import simfield, linevision
w, h = 640, 480
fx = (w/2)/math.tan(math.radians(69/2)); K = (fx, fx, w/2, h/2)
cam = (0.07, 0.03, 0.22)
f = simfield.Field("f_gap")
for actual in (45, 55, 62):
    bgr, depth = f.render((0, 0.0, 0), w, h, K, math.radians(actual), cam)
    for start in ({"pitch_deg": 50, "cam_x_mm": 60, "yaw_deg": 3}, {"pitch_deg": 60, "cam_x_mm": 80, "yaw_deg": -4}):
        lv = linevision.LineVision(start)
        ok, why, res = lv.calibrate_straight(bgr, K, None)
        print(actual, start, ok, why, res)
    # robot slightly off-centre & rotated: what does calibration give
    bgr, depth = f.render((0.01, 0.0, math.radians(3)), w, h, K, math.radians(actual), cam)
    ok, why, res = linevision.LineVision({"pitch_deg": 50}).calibrate_straight(bgr, K, 19)
    print("  off 10mm/3deg ->", res)
