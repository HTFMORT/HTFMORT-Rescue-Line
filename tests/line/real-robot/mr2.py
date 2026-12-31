"""The new map on the recorded pictures of the real robot: which bends does it find while the old program drives?  RL=rl6 python mapreplay.py <pi> run [t0 t1]"""
import sys,json,types,math,csv,os,cv2,numpy as np
cv2.setNumThreads(1)
import frames as fr
sys.path.insert(0,sys.argv[1]); import linevision as m, line
f=640/(2*math.tan(math.radians(69/2))); K=[f,f,320,240]; run=sys.argv[2]; t0,t1=(float(x) for x in (sys.argv[3:5] or (0,1e9)))
cfg=json.load(open(f'{fr.D}/{run}/settings.json')); L=m.LineVision(cfg); c=dict(line.DEFAULTS); c.update(cfg)
A=[r for r in csv.DictReader(open(f'{fr.D}/{run}/run.csv',encoding='utf-8',errors='replace'))]
R=[r for r in A if r['travel'] and r['yaw']]
T=np.array([float(r['t']) for r in R]); tv=np.array([float(r['travel']) for r in R]); h=-np.rad2deg(np.unwrap(np.deg2rad([float(r['yaw']) for r in R])))
ds=np.diff(tv,prepend=tv[0]); x=np.cumsum(ds*np.sin(np.deg2rad(h))); y=np.cumsum(ds*np.cos(np.deg2rad(h)))
P=types.SimpleNamespace(cfg={'line':c},last_tel={'imu':{'ok':1,'yaw':0}},vision=types.SimpleNamespace(line=L),info=None)
r=line.LineRunner(P); r.yaw_known=True; r.yaw_sign=1; r._yaw=lambda:0.0
ev=[z for z in A if z['event'] in('bend','turned','corner_plan','marker','goal','found','own_way','gap','back')]; last=-9
for k,(t,j) in enumerate(fr.frames(run)):
    if t<T[0] or t>T[-1] or not t0<=t<=t1: continue
    while ev and float(ev[0]['t'])<t:
        z=ev.pop(0)
        if float(z['t'])>=t0: print(f"      robot {z['t']} {z['event']} {z['msg'][:70]}")
        if z['event']=='turned' and abs(float(z['deg'] or 0))>150: r._mem_reset()
    o=L.process(cv2.imdecode(np.frombuffer(j,np.uint8),1)[:,:640],None,K,t,k); o['t']=t
    pq=lambda q:tuple(float(np.interp(q,T,w)) for w in (x,y,h))
    r.pose=pq(t); r.travel=float(np.interp(t,T,tv)); s=t-.2; r.poses=[(q,)+pq(q) for q in (s,s+.05,s+.1,s+.13,s+.15,t)]
    st=R[int(np.searchsorted(T,t,'right'))-1]['state']
    if st=='intersection': r.way=[]; continue
    ok=r._way_update(o)
    while len(r.way)>2:
        W=r._way_robot(); (x0,y0),(x1,y1)=W[:2]; n=math.hypot(x1-x0,y1-y0) or 1
        if (x1*(x1-x0)+y1*(y1-y0))/n>0: break
        d=line.wrap(math.degrees(math.atan2(W[2][0]-x1,W[2][1]-y1)-math.atan2(x1-x0,y1-y0))); r.way.pop(0)
        if abs(d)>=20: print(f"{t:.2f} MAP bend {d:+.0f} deg, {math.hypot(x1,y1):.0f} mm from the robot's middle")
    if t-last>.05 and os.environ.get('V'):
        last=t; print(f"{t:.2f} {st} {'other' if ok is False else ''} sol {o.get('solid')} map",' '.join(f'{a:.0f},{b:.0f}' for a,b in r._way_robot()))
