import sys,json,numpy as np,cv2,math
import frames as fr
f=640/(2*math.tan(math.radians(69/2))); K=[f,f,320,240]
sys.path.insert(0,'new12'); import linevision as m
C=[c for n,c in vars(m).items() if isinstance(c,type) and hasattr(c,'process')][0]; run=sys.argv[1]; a,b=map(float,sys.argv[2:4]); cfg=json.load(open(f'{fr.D}/{run}/settings.json'))
try: L=C(cfg)
except TypeError: L=C()
L.set_cfg(cfg)
for k,(t,j) in enumerate(fr.frames(run)):
    if a-.5<t<b:
        o=L.process(cv2.imdecode(np.frombuffer(j,np.uint8),1)[:,:640],None,K,t,k); r=o.get('route') or {}
        st=o.get('stem'); print(round(t,2),'near',round(o['y_near']),'mk',len(o.get('markers',[])),'st',st and (round(st['ang']),round(st['len'])),[{q:(round(v) if isinstance(v,(int,float)) and not isinstance(v,bool) else v) for q,v in B.items()} for B in r.get('bends',[])][:2])
