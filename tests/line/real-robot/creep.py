"""How far the middle of the robot moves during a turn on the spot: floor picture before and after each turn laid on top of each other.  RL=rl7 python creep.py <pi> runs..."""
import sys,json,math,csv,re,cv2,numpy as np
import frames as fr
sys.path.insert(0,sys.argv[1]); import linevision as m
cv2.setNumThreads(2)
f=640/(2*math.tan(math.radians(69/2))); K=[f,f,320,240]; P=4.0
X0,X1,Y0,Y1=-420,420,140,700; res=[]
for run in sys.argv[2:]:
    c=json.load(open(f'{fr.D}/{run}/settings.json')); g=m.Geometry(dict(c,mm_px=P,map_x_mm=X1,map_y0_mm=Y0,map_y1_mm=Y1),K,(640,480))
    A=[r for r in csv.DictReader(open(f'{fr.D}/{run}/run.csv',encoding='utf-8',errors='replace'))]; F=list(fr.frames(run)); T=np.array([t for t,_ in F])
    H,W=g.mapx.shape
    def bird(k):
        i=cv2.imdecode(np.frombuffer(F[k][1],np.uint8),1)[:,:640]; b=cv2.cvtColor(cv2.remap(i,g.mapx,g.mapy,cv2.INTER_LINEAR),cv2.COLOR_BGR2GRAY).astype(np.float32)
        return b
    for n,r in enumerate(A):
        if r['event']!='turned': continue
        q=[z for z in A[:n] if z['event']=='turn']
        if not q: continue
        a,b=float(q[-1]['t']),float(r['t']); d=-(float(r['yaw'])-float(q[-1]['yaw'])); d=(d+180)%360-180
        if not 25<abs(d)<75: continue
        i=int(np.searchsorted(T,a+.02,'right'))-1; j=int(np.searchsorted(T,b+.05)); 
        if j>=len(T) or T[j]-b>.6: continue
        # yaw of the pictures themselves (they are ~0.1 s old)
        t=np.array([float(z['t']) for z in A if z['yaw']]); y=np.unwrap(np.deg2rad([float(z['yaw']) for z in A if z['yaw']]))
        B0,B1=bird(i),bird(j); V=g.valid.astype(np.uint8)
        # new robot frame -> old: p_old = R p_new + s ; pixel (col,row): x=X0+col*P, y=Y1-row*P
        best=(-9,)
        def score(sx,sy,dd):
            w=math.radians(dd); C,S=math.cos(w),math.sin(w)       # turned right by dd: heading vector (S,C)
            # x_old = C x + S y + sx ; y_old = -S x + C y + sy ; for warp: dst(old pix) <- src(new pix): use inverse map flag
            M=np.array([[C,-S,0],[S,C,0]],np.float64)              # new pix -> old pix (row = (Y1-y)/P)
            xo=C*X0+S*Y1+sx; yo=-S*X0+C*Y1+sy; M[0,2]=(xo-X0)/P; M[1,2]=(Y1-yo)/P
            w1=cv2.warpAffine(B1,M,(W,H)); v=(cv2.warpAffine(V,M,(W,H),flags=cv2.INTER_NEAREST)>0)&(V>0)
            if v.sum()<1500: return -9
            p,q=B0[v],w1[v]; p=p-p.mean(); q=q-q.mean(); return float((p*q).sum()/math.sqrt((p*p).sum()*(q*q).sum()+1e-6))
        for dd in np.arange(d-6,d+6.1,3):
            for sx in range(-80,81,16):
                for sy in range(-80,81,16):
                    s=score(sx,sy,dd)
                    if s>best[0]: best=(s,sx,sy,dd)
        if best[0]<0: continue
        for st,sa in ((8,1.5),(4,.75),(2,.5)):
            b0=best
            for dd in (-sa,0,sa):
                for ex in (-st,0,st):
                    for ey in (-st,0,st):
                        s=score(b0[1]+ex,b0[2]+ey,b0[3]+dd)
                        if s>best[0]: best=(s,b0[1]+ex,b0[2]+ey,b0[3]+dd)
        s,sx,sy,dd=best; w=math.radians(dd)
        eh=[z['msg'] for z in A[n:n+3] if z['event']=='enc_half']; mm=re.search(r'ran (-?\d+) mm: (\d+)',eh[0]) if eh else None
        # creep c forward per rad: s = c*(1-cos w, sin w)*sign
        cr=(sx*math.copysign(1,w)*(1-math.cos(w))+sy*abs(math.sin(w)))/((1-math.cos(w))**2+math.sin(w)**2)/1
        print(f"{run} {b:6.1f} turn {d:+6.1f} (pictures {dd:+6.1f}) moved right {sx:+4d} ahead {sy:+4d} mm  match {s:.2f}  left track radius {mm.group(2) if mm else '-':>4}")
        if s>.75: res.append((run,d,sx,sy,s,float(mm.group(2)) if mm else np.nan))
R=np.array([r[1:] for r in res])
for nm,k in (('right',R[:,0]>0),('left',R[:,0]<0)):
    if k.any(): print(nm,int(k.sum()),'turns: right',R[k,1].mean().round(1),'ahead',R[k,2].mean().round(1),'mean angle',np.abs(R[k,0]).mean().round(),'left track radius',np.nanmean(R[k,4]).round(1))
