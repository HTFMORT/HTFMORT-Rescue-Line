"""What the vision sees at a place in a simulated field:  at.py <pi> <field> <x> <y> <deg right> [x y deg ...] -> at_<n>.jpg + the result"""
import sys,os,re
src=open('runf.py',encoding='utf-8').read()
a=src.index('async def main():'); b=src.index('import logging; logging.disable')
pi,field=sys.argv[1:3]; P0=[float(v) for v in sys.argv[3:]]
sys.argv=['runf.py',pi,field,'real','out/at']
os.environ.setdefault('OVER','{"move_min":0,"speed":15,"look_mm":150}')
main='''async def main():
    args = types.SimpleNamespace(port="", baud=0, host="", http=0, sim=True, no_camera=False, sim_spin_min=0.0, fake_camera=False, config=str(cp))
    p = server.Panel(args); await p.start_link({})
    for _ in range(80):
        await asyncio.sleep(.1)
        if p.vision and p.vision.snapshot() and time.time() - p.last_tel_time < 1: break
    p.world.reset(field); w = p.world
    await p.link.request(f"SERVO 3 {servo}"); await asyncio.sleep(.6)
    v = p.vision; v.line.set_cfg(p.cfg["line"]); v.line.reset_track(0); v.line.learn_self(6); v.mode = "line"; await asyncio.sleep(.5)
    for n in range(0, len(P0), 3):
        w.x, w.y, w.yaw = P0[n] / 1000, P0[n+1] / 1000, -math.radians(P0[n+2]); await asyncio.sleep(.2); v.line.reset_track(0); await asyncio.sleep(.6)
        s = v.snapshot(); o = s["line"]
        print(P0[n:n+3], {k: q for k, q in o.items() if k not in ("bev", "dbg", "path", "map") and not isinstance(q, np.ndarray)})
        print("   path", [[round(float(c)) for c in q] for q in (o.get("path") or [])[:40]])
        cv2.imwrite(f"at_{n//3}.jpg", s["bgr"])
    sys.stdout.flush(); os._exit(0)
'''
exec(compile(src[:a]+main+src[b:],'runf.py','exec'),{'__name__':'__main__','__file__':os.path.abspath('runf.py'),'P0':P0})
