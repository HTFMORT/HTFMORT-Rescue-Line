"""Every corner plan of the recorded runs: would the new program have called it a half square, or left it for green squares?"""
import sys,json,types,math,csv,cv2,numpy as np
cv2.setNumThreads(1)
import frames as fr
sys.path.insert(0,sys.argv[1]); import linevision as m, line
f=640/(2*math.tan(math.radians(69/2))); K=[f,f,320,240]
import re
for d in sys.argv[2:]:
    fr.D,run=d.split('/'); cfg=json.load(open(f'{d}/settings.json')); L=m.LineVision(cfg); c=dict(line.DEFAULTS); c.update(cfg)
    A=[r for r in csv.DictReader(open(f'{d}/run.csv',encoding='utf-8',errors='replace')) if r['travel']]
    T=np.array([float(r['t']) for r in A]); tv=np.array([float(r['travel']) for r in A]); F=fr.frames(run)
    P=types.SimpleNamespace(cfg={'line':c},last_tel={},vision=None,info=None); r=line.LineRunner(P); r.green_ignore_until=-1e9
    for i,z in enumerate(A):
        if z['event']!='corner_plan' or 'ahead' not in z['msg'] : continue
        t0=float(z['t']); y=float(re.search(r'corner (\d+) mm ahead',z['msg']).group(1)); s=1 if 'corner: right' in z['msg'] else -1
        t1=next((float(q['t']) for q in A[i:] if q['event']=='turn'),t0+3); n=z['msg'].count('then'); w=[];g=[]
        for k,(t,j) in enumerate(F):
            if not t0-.05<=t<=t1: continue
            o=L.process(cv2.imdecode(np.frombuffer(j,np.uint8),1)[:,:640],None,K,t,k); left=y-(np.interp(t-.07,T,tv)-np.interp(t0-.1,T,tv)); r._travel_at=lambda q:0.0
            if r._half_square(o,{'deg':s},left): w.append(round(t,1))
            if any(abs(q['cross_y']-left)<60 for q in r._squares(o)): g.append(round(t,1))
        got=next((q['deg'] for q in A[i:] if q['event']=='turned'),'?')
        print(d,t0,z['msg'][:58].encode('ascii','replace').decode(),'| turned',got,'| legs',n+1,'half square',w,'green',g,flush=True)
