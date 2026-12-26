import sys,json,math,types,cv2,numpy as np
import frames as fr
sys.path.insert(0,sys.argv[1]); import linevision as m, line
run=sys.argv[2]; a,b=map(float,sys.argv[3:5])
f=640/(2*math.tan(math.radians(69/2))); K=[f,f,320,240]
cfg=json.load(open(f'{fr.D}/{run}/settings.json')); L=m.LineVision(cfg)
c=dict(line.DEFAULTS); c.update(cfg)
P=types.SimpleNamespace(cfg={'line':c},last_tel={'imu':{'ok':1,'yaw':0}},vision=types.SimpleNamespace(line=L))
r=line.LineRunner(P); r.yaw_known=True; r.corner_ignore_until=-1e9; r.mk=[]
try: r.c
except Exception: r.c=c
for k,(t,j) in enumerate(fr.frames(run)):
    if a-.5<t<b:
        o=L.process(cv2.imdecode(np.frombuffer(j,np.uint8),1)[:,:640],None,K,t,k)
        q=[]
        for rp in (False,True):
            try: p=r._corner_check(o,replan=rp)
            except Exception as e: p=repr(e)
            q.append([(round(l['dist']),round(l['deg'])) for l in p['legs']]+(['aim'] if p.get('aim') else []) if isinstance(p,dict) else p)
        nb=r._bend_ahead(o) if hasattr(r,'_bend_ahead') else '-'
        print(round(t,2),'plan',q[0],'| replan',q[1],'| ahead',nb and nb!='-' and {k:round(v) for k,v in nb.items()})
