# the light show of the simulator against the light in the video: which dance and colours, and how far off in time
import numpy as np, sys, subprocess, os, random
from concurrent.futures import ThreadPoolExecutor
PI="/path/to/repo/pi"; sys.path.insert(0,PI); import beats
W=os.path.abspath("..").replace("\\","/"); EXE=W+"/v4/t/show_new.exe"
d0=beats.load("songs/phonk.npz")
def make(dance,pal,a,n,out,vol=84,exe=EXE):
    os.makedirs(out,exist_ok=True); 
    if os.path.exists(out+"/times.txt"): return
    d=dict(d0); d["dance"],d["palette"]=dance,pal; D=beats.Dancer(); random.seed(3); t=.3
    with open(out+"/l.txt","w") as f:
        while t<n:
            for l in D.lines(1+t,"k",d,a+t,1,vol): f.write(f"L {t*1000:.2f} {l}\n")
            t+=.05+random.uniform(0,.004)
    subprocess.run([exe,"l.txt","o.rgb","120","150","-1"],cwd=out,stdout=subprocess.DEVNULL)
def sig(out,a):                      # light of 6 parts of the strip, every ms
    T=np.loadtxt(out+"/times.txt"); P=np.fromfile(out+"/o.rgb",np.uint8).reshape(-1,120,3).astype(np.float32)/255; Z=P.reshape(len(P),6,20,3).mean(2).reshape(len(P),18)
    k=np.searchsorted(T,np.arange(int(T[-1])),"right")-1; return Z[np.maximum(k,0)], a
def cam(Z,a,t,ex=.030):              # what a camera with an open time of ex sees at the song times t
    c=np.concatenate([[Z[0]*0],np.cumsum(Z,0)]); i=np.clip(((t-a)*1000).astype(int),0,len(Z)-1); j=np.clip(i+int(ex*1000),1,len(Z)); return (c[j]-c[i])/(j-i)[:,None]
if __name__=="__main__":
    V=[("a",56.3871,40),("b",146.8758,131)]
    with ThreadPoolExecutor(8) as ex: list(ex.map(lambda q:make(*q),[(dn,pl,a,30,f"sim2/{v}_{dn}_{pl}") for v,_,a in V for dn in range(10) for pl in range(12)]))
    for v,off,a in V:
        t=np.loadtxt(f"vid/{v}.pts")+off; Y=np.hstack([np.load(f"vid/{v}_{q}.npy") for q in("left","right","low")]).astype(float); Y=Y-Y.mean(0); Y/=Y.std(0); R=[]
        for dn in range(10):
            for pl in range(12):
                Z,_=sig(f"sim2/{v}_{dn}_{pl}",a)
                for L in np.arange(-.3,.31,.01):
                    X=cam(Z**.6,a,t-L); X=X-X.mean(0); w=np.linalg.solve(X.T@X+.05*len(X)*np.eye(18)*X.var(0).mean(),X.T@Y); R.append((1-((Y-X@w)**2).mean(),dn,pl,round(float(L),3)))
        R.sort(reverse=True); print(v,[(round(float(r),3),beats.DANCES[dn],pl,L) for r,dn,pl,L in R[:12]])
