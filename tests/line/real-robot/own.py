"""Would the program say "this is the line I came along" in the recordings?  python own.py <pi> [run ...]   (RL=folder with the runs)"""
import sys,json,types,math,csv,os,cv2,numpy as np
cv2.setNumThreads(1)
import frames as fr
sys.path.insert(0,sys.argv[1]); import linevision as m, line
f=640/(2*math.tan(math.radians(69/2))); K=[f,f,320,240]; tot=0
for run in sys.argv[2:] or sorted(os.listdir(fr.D)):
    if not os.path.exists(f'{fr.D}/{run}/run.csv'): continue
    cfg=json.load(open(f'{fr.D}/{run}/settings.json')); L=m.LineVision(cfg); c=dict(line.DEFAULTS); c.update(cfg)
    A=[r for r in csv.DictReader(open(f'{fr.D}/{run}/run.csv',encoding='utf-8',errors='replace'))]
    R=[r for r in A if r['travel'] and r['yaw']]
    T=np.array([float(r['t']) for r in R]); tv=np.array([float(r['travel']) for r in R]); h=-np.rad2deg(np.unwrap(np.deg2rad([float(r['yaw']) for r in R])))
    ds=np.diff(tv,prepend=tv[0]); x=np.cumsum(ds*np.sin(np.deg2rad(h))); y=np.cumsum(ds*np.cos(np.deg2rad(h)))
    U=[(float(r['t']),r['msg']) for r in A if r['event']=='turn' and r['deg'] and abs(float(r['deg']))>150]
    P=types.SimpleNamespace(cfg={'line':c},last_tel={'imu':{'ok':1,'yaw':0}},vision=types.SimpleNamespace(line=L),info=None)
    r=line.LineRunner(P); r.yaw_known=True; r.yaw_sign=1; n=own=row=alt=0; al=[]
    for k,(t,j) in enumerate(fr.frames(run)):
        if t<T[0] or t>T[-1]: continue
        o=L.process(cv2.imdecode(np.frombuffer(j,np.uint8),1)[:,:640],None,K,t,k); o['t']=t
        while U and U[0][0]<t:
            U.pop(0)
            if not os.environ.get('KEEP'): r.trail=[]; r.wrong=[]; r.back_at=[]      # KEEP=1: test of the test, a U-turn must give an alarm
        r.pose=tuple(float(np.interp(t,T,q)) for q in (x,y,h)); r.travel=float(np.interp(t,T,tv)); r.state=R[int(np.searchsorted(T,t,'right'))-1]['state']
        s=t-.2
        r.poses=[(q,)+tuple(float(np.interp(q,T,w)) for w in (x,y,h)) for q in (s,s+.05,s+.1,s+.13,s+.15,t)]
        if r.state!='follow': r._trail_add(); row=0; continue
        n+=1; p0=len(o.get('path') or []); e0=len(o.get('exits') or []); a=r._own_way(o); r._mem_update(o); r._trail_add()
        alt+=(not a) and len(o.get('exits') or [])!=e0
        own+=bool(a); row=row+1 if a else 0
        if row==3: al.append((round(t,2),[z['msg'][:50] for z in A if z['event'] not in ('follow','corner','stem') and t-6<float(z['t'])<t][-3:]))
    tot+=len(al); print(run,'pictures',n,'own way',own,'other exit taken',alt,'alarms',al,flush=True)
print('alarms in all',tot)
