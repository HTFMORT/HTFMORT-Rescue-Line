"""python train.py <epochs> <out.pt>   (BallNet on real + computer-made pictures, on the processor)"""
import sys, glob, time, math, multiprocessing as mp, cv2, numpy as np, torch, torch.nn.functional as F
from net import BallNet
W, H, S = 320, 240, 8
EP, OUT = int(sys.argv[1]), sys.argv[2]
torch.set_num_threads(3); cv2.setNumThreads(1); torch.manual_seed(1)
R = np.load("/tmp/w/real.npz"); TI, TL, VI, VL = R["ti"], R["tl"], R["vi"], R["vl"]
z = np.load("/tmp/w/assets.npz")
ARM = [(cv2.resize(a, (W, H), interpolation=cv2.INTER_AREA) * 255, cv2.resize(m, (W, H))) for a, m in zip(z["arms_i"], z["arms_m"])]
SI, SL = [], []
for f in sorted(glob.glob("/tmp/w/syn/*.npz")):
    d = np.load(f); l = d["L"].copy(); l[:, 0] += sum(map(len, SI)); SI.append(d["I"]); SL.append(l)
SI, SL = np.concatenate(SI), np.concatenate(SL)
by = lambda L, n: [L[L[:, 0] == i, 1:] for i in range(n)] if n < 1 else np.split(L[:, 1:], np.searchsorted(L[:, 0], np.arange(1, n)))
TB, SB = by(TL, len(TI)), by(SL, len(SI))
SB = [np.array([(x, y, r, c, 1 if v > 0.35 else 0) for x, y, r, c, v in b if v > 0.08], np.float32).reshape(-1, 5) for b in SB]
print("real", len(TI), "computer-made", len(SI), flush=True)

def look(rng, im, strong):
    x = im.astype(np.float32)
    g = rng.uniform(0.12, 1.35) if rng.random() < strong else rng.uniform(0.7, 1.2)
    x *= g * (1 + (rng.random(3) - 0.5) * 0.3).astype(np.float32)
    x = np.clip(x, 0, 255) / 255
    x = x ** rng.uniform(0.7, 1.4) * 255
    if rng.random() < 0.3: x = cv2.GaussianBlur(x, (0, 0), rng.uniform(0.3, 1.3))
    if rng.random() < 0.15:
        k = int(rng.integers(3, 9)); x = cv2.blur(x, (k, 1) if rng.random() < 0.7 else (1, k))
    x += rng.normal(0, rng.uniform(0, 7), x.shape).astype(np.float32)
    return np.clip(x, 0, 255).astype(np.uint8)

def warp(im, b, M, w=W, h=H, mode=cv2.BORDER_REPLICATE):
    o = cv2.warpAffine(im, M, (w, h), flags=cv2.INTER_AREA if 0 else cv2.INTER_LINEAR, borderMode=mode)
    k = math.sqrt(abs(np.linalg.det(M[:, :2]))); b = b.copy()
    if len(b): b[:, :2] = b[:, :2] @ M[:, :2].T + M[:, 2]; b[:, 2] *= k
    return o, b

def real(rng, i=None):
    i = int(rng.integers(len(TI))) if i is None else i
    im, b, k = TI[i], TB[i], rng.random()
    if rng.random() < 0.5:
        im, b = im[:, ::-1], b.copy()
        if len(b): b[:, 0] = 640 - b[:, 0]
    if k < 0.5:                                        # a cut-out, balls look nearer
        hh = rng.uniform(120, 264); ww = hh * 4 / 3
        x0, y0 = rng.uniform(0, 640 - ww), rng.uniform(0, 264 - hh)
        s, a = W / ww, math.radians(rng.normal(0, 4))
        c, n = math.cos(a) * s, math.sin(a) * s
        mx, my = x0 + ww / 2, y0 + hh / 2
        if s < 0.8: im = cv2.GaussianBlur(im, (3, 3), 0)
        return warp(im, b, np.array([[c, -n, W / 2 - c * mx + n * my], [n, c, H / 2 - n * mx - c * my]], np.float32))
    s = rng.uniform(0.45, 0.75)
    small = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA); b = b.copy()
    if len(b): b[:, :3] *= small.shape[1] / 640
    h, w = small.shape[:2]
    if k < 0.75: base, bb = (lambda j: (SI[j].copy(), SB[j].copy()))(int(rng.integers(len(SI))))
    else:
        j = int(rng.integers(len(TI))); q = cv2.resize(TI[j], (W, 132), interpolation=cv2.INTER_AREA)
        y = int(rng.integers(0, H - 131)); base = np.zeros((H, W, 3), np.uint8); base[:] = q[-1:].mean(axis=1).astype(np.uint8)[:, None]
        base[:y] = q[0].mean(0); base[y:y + 132] = q; bb = TB[j].copy()
        if len(bb): bb[:, :3] /= 2; bb[:, 1] += y
    x0, y0 = int(rng.integers(min(0, W - w), max(0, W - w) + 1)), int(rng.integers(-h // 4, H - h // 2))
    xa, xb, ya, yb = max(0, x0), min(W, x0 + w), max(0, y0), min(H, y0 + h)
    base[ya:yb, xa:xb] = small[ya - y0:yb - y0, xa - x0:xb - x0]
    if len(b): b[:, 0] += x0; b[:, 1] += y0
    # balls that the edge of the pasted piece cuts through: unsure
    def cut(c, inside):
        for v in c:
            x, y, r = v[:3]; ov = x + r > xa and x - r < xb and y + r > ya and y - r < yb
            full = x - r >= xa - 1 and x + r <= xb + 1 and y - r >= ya - 1 and y + r <= yb + 1
            edge = (xa > 0 and x - r < xa) or (xb < W and x + r > xb) or (ya > 0 and y - r < ya) or (yb < H and y + r > yb)
            if inside and edge: v[4] = 0
            if not inside and ov: v[4] = -1 if full else 0
        return c[c[:, 4] >= 0] if len(c) else c
    return base, np.concatenate([cut(b, True), cut(bb, False)])

def synth(rng):
    j = int(rng.integers(len(SI))); im, b = SI[j], SB[j]
    if rng.random() < 0.5:
        im, b = im[:, ::-1].copy(), b.copy()
        if len(b): b[:, 0] = W - b[:, 0]
    if rng.random() < 0.4:
        s = rng.uniform(1, 1.6); mx, my = rng.uniform(W / 2 / s, W - W / 2 / s), rng.uniform(H / 2 / s, H - H / 2 / s)
        im, b = warp(im, b, np.array([[s, 0, W / 2 - s * mx], [0, s, H / 2 - s * my]], np.float32))
    return im, b

def target(b):
    heat = np.zeros((2, H // S, W // S), np.float32); mask = np.ones_like(heat)
    reg = np.zeros((3, H // S, W // S), np.float32); wt = np.zeros((H // S, W // S), np.float32)
    yy, xx = np.mgrid[0:H // S, 0:W // S].astype(np.float32); near = np.full_like(wt, 1e9)
    for x, y, r, c, sure in b:
        gx, gy = x / S - 0.5, y / S - 0.5; ix, iy = round(gx), round(gy)
        if x < -r or y < -r or x > W + r or y > H + r: continue
        d2 = (xx - gx) ** 2 + (yy - gy) ** 2
        vis = max(0, min(W, x + r) - max(0, x - r)) * max(0, min(H, y + r) - max(0, y - r)) / (4 * r * r)
        if not (0 <= ix < W // S and 0 <= iy < H // S) or sure < 1 or r < 2.2 or vis < 0.4:
            mask[:, d2 < (r / S + 1) ** 2] = 0; continue
        sg = max(0.55, r / S * 0.28); g = np.exp(-((xx - ix) ** 2 + (yy - iy) ** 2) / (2 * sg * sg))
        heat[int(c)] = np.maximum(heat[int(c)], g)
        m = ((np.abs(xx - ix) <= 1) & (np.abs(yy - iy) <= 1)) & (d2 < near); near[m] = d2[m]
        reg[0][m], reg[1][m], reg[2][m] = (gx - xx)[m], (gy - yy)[m], math.log(max(r, 1) / S)
        wt[m] = 0.3; wt[iy, ix] = 1.0
    return heat, mask, reg, wt

BS = 48
def batch(rng):
    X = np.zeros((BS, H, W, 3), np.uint8); T = []
    for k in range(BS):
        im, b = real(rng) if rng.random() < 0.6 else synth(rng)
        im = look(rng, im, 0.45)
        if rng.random() < 0.15:                        # the robot's arm in front
            a, m = ARM[rng.integers(len(ARM))]; M = np.array([[1, 0, rng.uniform(-35, 30)], [0, 1, rng.uniform(-30, 45)]], np.float32)
            a = cv2.warpAffine(a, M, (W, H), borderMode=cv2.BORDER_REPLICATE); m = cv2.warpAffine(m, M, (W, H), borderMode=cv2.BORDER_REPLICATE)
            im = np.clip(im * (1 - m[..., None]) + a * m[..., None] * rng.uniform(0.7, 3), 0, 255).astype(np.uint8); b = b.copy()
            yy, xx = np.mgrid[0:H, 0:W]
            for v in b:
                d = (xx - v[0]) ** 2 + (yy - v[1]) ** 2 < v[2] ** 2
                if d.any() and m[d].mean() > 0.6: v[4] = 0
        X[k] = im; T.append(target(b))
    return torch.from_numpy(X).permute(0, 3, 1, 2).float() / 255, *[torch.from_numpy(np.stack(t)) for t in zip(*T)]

N = 9600 // BS
def feeder(seed, Q):
    torch.set_num_threads(1)
    rng = np.random.default_rng(seed)
    while True: Q.put([t.numpy() for t in batch(rng)])
if __name__ == "__main__":
    c = mp.get_context("fork"); Q = c.Queue(8)
    for s in range(2): c.Process(target=feeder, args=(s, Q), daemon=True).start()
    net = BallNet(); print("numbers in the network:", sum(p.numel() for p in net.parameters()), flush=True)
    LR = 4e-3
    if len(sys.argv) > 3: net.load_state_dict(torch.load(sys.argv[3])); LR = 1.2e-3     # go on from an earlier training
    ema = {k: v.clone() for k, v in net.state_dict().items()}
    opt = torch.optim.AdamW(net.parameters(), 1e-3, weight_decay=1e-3)
    sch = torch.optim.lr_scheduler.OneCycleLR(opt, LR, total_steps=EP * N, pct_start=0.15)
    st = 0 if len(sys.argv) < 4 else 2000
    for e in range(EP):
        t0, a, c = time.time(), 0, 0; net.train()
        for _ in range(N):
            x, heat, mask, reg, wt = [torch.from_numpy(t) for t in Q.get()]
            with torch.autocast("cpu", dtype=torch.bfloat16): o = net(x)
            o = o.float(); p = torch.sigmoid(o[:, :2]).clamp(1e-5, 1 - 1e-5); pos = (heat > 0.999).float()
            lh = -(pos * (1 - p) ** 2 * p.log() + (1 - pos) * (1 - heat) ** 4 * p ** 2 * (1 - p).log()) * mask
            n = pos.sum().clamp(min=1); lh = lh.sum() / n
            lr = (F.smooth_l1_loss(o[:, 2:], reg, reduction="none", beta=0.1).sum(1) * wt).sum() / wt.sum().clamp(min=1)
            (lh + 1.5 * lr).backward(); torch.nn.utils.clip_grad_norm_(net.parameters(), 5)
            opt.step(); sch.step(); opt.zero_grad(); a += lh.item(); c += lr.item(); st += 1
            k = min(0.998, st / (st + 50))
            for q, v in net.state_dict().items():
                ema[q] = ema[q] * k + v * (1 - k) if v.dtype.is_floating_point else v
        torch.save(ema, OUT); print(f"epoch {e + 1}/{EP}  find {a / N:.3f}  place {c / N:.4f}  {time.time() - t0:.0f} s", flush=True)
