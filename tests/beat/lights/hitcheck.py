# does every hit show? light of the whole strip before and after it, in time with the sound
import numpy as np,sys
for q in "phonk poker papa own1 own2 gangnam gimme espresso romance judas macarena chicago batido".split():
    H=np.array([[float(v) for v in l.split()[1:3]] for l in open(q+".txt") if l[0]=="H"]); r=[]
    for v in ("old","new"):
        a=np.fromfile(f"{q}_{v}.rgb",np.uint8).reshape(-1,120,3); T=np.loadtxt(f"{q}_{v}.t"); y=a.mean((1,2)); C=a.astype(float); s=[];w=[];dc=[]
        for i,(h,p) in enumerate(H):
            if h<1000 or h>T[-1]-400: continue
            b,f=np.searchsorted(T,h-25),np.searchsorted(T,h+110); dc.append(np.abs(C[f]-C[b]).sum()/(C[f]+C[b]).sum())
            if i and h-H[i-1,0]<500: continue
            z=y[np.searchsorted(T,h-15):np.searchsorted(T,h+200)]; s.append(z.max()/np.median(y)); k=np.searchsorted(T,h-15)+int(np.argmax(z>.6*z.max())); w.append(T[k]-h)
        r.append(f"{v}: peak {np.median(s):.1f} x normal, weakest {min(s):.1f}, there after {np.median(w):.0f} ms, picture changes {np.median(dc)*100:.0f} % (least {min(dc)*100:.0f})")
    print(f"{q:9s}",len(H),"hits |"," | ".join(r))
