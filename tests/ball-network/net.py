"""
BallNet: HTFMORT's own small ball finder, made like YOLO: one look at the whole picture.

Picture 320 x 240 -> grid of 40 x 30 cells. Every cell answers: silver ball here? black ball here?
where exactly is its centre (dx, dy), how big is it (log r)?
"""
import torch, torch.nn as nn, torch.nn.functional as F

def cbr(a, b, s=1, d=1, k=3):
    return nn.Sequential(nn.Conv2d(a, b, k, s, d * (k // 2), d, bias=False), nn.BatchNorm2d(b), nn.ReLU(inplace=True))

class Res(nn.Module):
    def __init__(s, c, d=1):
        super().__init__(); s.a = cbr(c, c, 1, d)
        s.b = nn.Sequential(nn.Conv2d(c, c, 3, 1, 1, bias=False), nn.BatchNorm2d(c))
    def forward(s, x): return F.relu(x + s.b(s.a(x)))

class BallNet(nn.Module):
    def __init__(s):
        super().__init__()
        s.s4 = nn.Sequential(cbr(3, 12, 2), cbr(12, 24, 2), cbr(24, 24))      # 80 x 60: edges
        s.s8 = nn.Sequential(cbr(24, 48, 2), Res(48))                         # 40 x 30: small balls
        s.s16 = nn.Sequential(cbr(48, 80, 2), Res(80, 2), Res(80, 4))         # 20 x 15: big balls and what is around
        s.lat, s.up = cbr(48, 48, k=1), cbr(80, 48, k=1)
        s.neck = cbr(48, 48)
        s.head = nn.Conv2d(48, 5, 1)
        nn.init.constant_(s.head.bias, 0); s.head.bias.data[:2] = -4.0
    def forward(s, x):
        a = s.s8(s.s4(x)); b = s.s16(a)
        return s.head(s.neck(s.lat(a) + F.interpolate(s.up(b), scale_factor=2.0, mode="nearest")))
