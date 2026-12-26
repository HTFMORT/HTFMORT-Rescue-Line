# way driven, measured on the floor in a recording: python vo2.py <pi> <run> <from> <to> [print every s]
import sys,cv2,numpy as np,csv,math,json
import frames as fr
sys.path.insert(0,sys.argv[1]); import linevision as m
run,a,b=sys.argv[2],float(sys.argv[3]),float(sys.argv[4]); every=float(sys.argv[5]) if len(sys.argv)>5 else .5
f=640/(2*math.tan(math.radians(69/2))); K=[f,f,320,240]
cfg=json.load(open(f'{fr.D}/{run}/settings.json')); L=m.LineVision(cfg)
R=[r for r in csv.DictReader(open(f'{fr.D}/{run}/run.csv',encoding='utf-8',errors='replace')) if r['travel'] and r['yaw']]
T=[float(r['t']) for r in R]; tv=[float(r['travel']) for r in R]; yw=np.rad2deg(np.unwrap(np.deg2rad([float(r['yaw']) for r in R])))
M=m.FloorMotion(); tot=0; good=n=0; lastp=a; o0=None; lg=None
for k,(t,j) in enumerate(x for x in fr.frames(run) if a<=x[0]<=b):
    L.process(cv2.imdecode(np.frombuffer(j,np.uint8),1)[:,:640],None,K,t,k); _,img,mask=L.floors[-1]
    od=float(np.interp(t-.07,T,tv)); y=float(np.interp(t-.07,T,yw)); o0=od if o0 is None else o0
    if M.key is not None:
        rot=y0-y; mod=od-ok; n+=1; M.en=0
        d=M.match(L.geo,img,mask,rot,mod) if abs(rot)<12 else None; good+=d is not None
        if t-lastp>=every: lastp=t; print(f"{t:.2f} odo {od-o0:5.0f} vo {tot+(mod if d is None else d):5.0f} step {mod:5.1f} -> {'  -  ' if d is None else f'{d:5.1f}'} en {M.en:.2f} rot {rot:.1f}")
        if d is not None and abs(d)<24 and abs(rot)<6: continue
        tot+=mod if d is None else d
    M.key=(img,mask); y0,ok=y,od
print('==',run,a,b,'odo',round(od-o0),'vo',round(tot),'good',good,'/',n)
