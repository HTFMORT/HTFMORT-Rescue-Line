# runs (csv files) that drive back along their own way without a U-turn: python backs.py <glob>...
import csv,sys,math,glob
n=0
for f in sorted(x for g in sys.argv[1:] for x in glob.glob(g,recursive=True)):
    R=[r for r in csv.DictReader(open(f,encoding='utf-8',errors='replace')) if r['travel'] and r['yaw']]
    if not R: continue
    n+=1; x=y=0; P=[]; last=None; run=0; best=0; u=-1; where=None; k0=0
    for r in R:
        tr=float(r['travel']); h=-float(r['yaw'])
        ds=0 if last is None else tr-last
        x+=ds*math.sin(math.radians(h)); y+=ds*math.cos(math.radians(h)); last=tr
        if r['event']=='turn' and r['deg'] and abs(float(r['deg']))>150: P=[]
        hit=ds>0 and any(tr-q[2]>80 and math.hypot(x-q[0],y-q[1])<45 and abs((h-q[3]+180)%360-180)>145 for q in P[-400::3])
        if hit: run+=ds
        elif ds>0: run=max(0,run-ds)
        if run>best: best,where=run,r['t']
        P.append((x,y,tr,h))
    if best>80: print(f, 'drove back',round(best),'mm at',where,'| end',R[-1]['t'],R[-1]['msg'][:60])
print(n,'runs')
