"""After the last bend of the octagon: what the program makes of the pictures.  RL=rl7 python memrep.py <pi> run t0 t1 side"""
import sys,json,types,math,csv,cv2,numpy as np
cv2.setNumThreads(1)
import frames as fr
sys.path.insert(0,sys.argv[1]); import linevision as m, line
f=640/(2*math.tan(math.radians(69/2))); K=[f,f,320,240]; run=sys.argv[2]; t0,t1=float(sys.argv[3]),float(sys.argv[4]); side=int(sys.argv[5])
cfg=json.load(open(f'{fr.D}/{run}/settings.json')); L=m.LineVision(cfg); c=dict(line.DEFAULTS); c.update(cfg); c['line_map']=False
R=[r for r in csv.DictReader(open(f'{fr.D}/{run}/run.csv',encoding='utf-8',errors='replace')) if r['travel'] and r['yaw']]
T=np.array([float(r['t']) for r in R]); tv=np.array([float(r['travel']) for r in R]); h=-np.rad2deg(np.unwrap(np.deg2rad([float(r['yaw']) for r in R])))
ds=np.diff(tv,prepend=tv[0]); x=np.cumsum(ds*np.sin(np.deg2rad(h))); y=np.cumsum(ds*np.cos(np.deg2rad(h)))
P=types.SimpleNamespace(cfg={'line':c},last_tel={'imu':{'ok':1,'yaw':0}},vision=types.SimpleNamespace(line=L),info=None)
r=line.LineRunner(P); r.yaw_known=True; r.yaw_sign=1; r._yaw=lambda:0.0; init=False
pq=lambda q:tuple(float(np.interp(q,T,w)) for w in (x,y,h))
for k,(t,j) in enumerate(fr.frames(run)):
    if not t0-1<=t<=t1: continue
    o=L.process(cv2.imdecode(np.frombuffer(j,np.uint8),1)[:,:640],None,K,t,k); o['t']=t
    if t<t0: L.reset_track(0); continue
    r.pose=pq(t); r.travel=float(np.interp(t,T,tv)); s=t-.2; r.poses=[(q,)+pq(q) for q in (s,s+.05,s+.1,s+.13,s+.15,t)]
    if not init:
        init=True; px,py,hh=r.pose; sa,ca=math.sin(math.radians(hh)),math.cos(math.radians(hh))
        r.mem=[(px+d*sa,py+d*ca) for d in range(0,171,12)]; r.mem_on,r.mem_side,r.mem_tr=True,side,r.travel; r.bend_at=(r.travel,45*side)
    ok=r._mem_update(o); q=o.get('path') or []
    print(f"{t:.2f} tr {r.travel:.0f} line {o['line']} entry {o['entry']} ex {o.get('entry_x')} sol {o.get('solid')} ok {ok} leaves {o.get('leaves')} side {r.mem_side} path",' '.join(f'{a:.0f},{b:.0f}' for a,b in q[::3]),'| mem',r._mem_target() and tuple(round(v) for v in r._mem_target()[0])+(round(r._mem_target()[1]),))
