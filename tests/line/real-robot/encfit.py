# mm per count of the left track, from the logs: how far a marker / corner comes closer in the pictures against the counts
import csv,re,math,sys,os
import numpy as np
tot=[]
for lag in (0.04,0.07,0.1):
  S=[]
  for run in sys.argv[2:]:
    R=[r for r in csv.DictReader(open(f'{sys.argv[1]}/{run}/run.csv',encoding='utf-8')) if r['enc'] and r['yaw']]
    T=np.array([float(r['t']) for r in R]); C=np.array([-int(r['enc'].split('/')[0]) for r in R],float); Y=np.unwrap(np.radians([float(r['yaw']) for r in R]))
    c=0
    for i in range(1,len(C)):
        if C[i]<C[i-1]-30000: C[i:]+=65536
        if C[i]>C[i-1]+30000: C[i:]-=65536
    tr=[]                                    # tracks of features: list of (t,y)
    for r in R:
        t=float(r['t']); fs=[('m'+k,0,float(y)) for k,y in re.findall(r'([LR][ab])(\d+)',r['markers'] or '')]
        fs+=[('b',float(x),float(y)) for a,x,y,q in re.findall(r'([+-]?\d+)@(-?\d+),(\d+)(\??)',r['bends'] or '') if abs(float(a))>70 and not q]
        for k,x,y in fs:
            for q in tr:
                if q['k']==k and 0<t-q['p'][-1][0]<.25 and -8<q['p'][-1][1]-y<30: q['p'].append((t,y)); break
            else: tr.append(dict(k=k,p=[(t,y)]))
    for q in tr:
        P=np.array(q['p'])
        if len(P)<8 or P[0,1]-P[-1,1]<60: continue
        t=P[:,0]-lag; cnt=np.interp(t,T,C); yw=np.interp(t,T,Y)
        if np.ptp(yw)>math.radians(6): continue
        # left track = way + half*turn right (yaw counts down when turning right)
        half=105; s=cnt*0.0859+half*(yw-yw[0])
        b=np.polyfit(s,P[:,1],1); res=P[:,1]-np.polyval(b,s)
        S.append((run,round(P[0,0],1),q['k'],len(P),round(P[0,1]-P[-1,1]),round(-b[0],3),round(res.std(),1)))
  if lag==0.07: print(*S,sep='\n')
  w=np.array([x[4]**2 for x in S]); v=np.array([x[5] for x in S]); print('lag',lag,'n',len(S),'weighted',round((w*v).sum()/w.sum(),3),'median',np.median(v),'-> enc_mm',round(0.0859*(w*v).sum()/w.sum(),4))
