# how far is the light of every big hit from the moment the ear hears it (sound file, 200..9000 Hz)? sync.py <song>...
import numpy as np, sys, wave
sys.path.insert(0,"../scr"); sys.path.insert(0,"../pi"); from onset2 import amp, step
allr={"old":[],"new":[]}
for q in sys.argv[1:]:
    w=wave.open(f"../songs/{q}.wav"); x=np.frombuffer(w.readframes(1<<30),np.int16)/32768.; s=step(amp(x,44100,200,9000),15); top=np.percentile(s,99.5); line=f"{q:9s}"
    for v in("old","new"):
        H=np.array([[float(a) for a in l.split()[1:3]] for l in open(f"{q}_{v}.txt") if l[0]=="H"]); P=np.fromfile(f"{q}_{v}.rgb",np.uint8).reshape(-1,120,3).mean((1,2)); T=np.loadtxt(f"{q}_{v}.t"); r=[]
        for i,(h,p) in enumerate(H):
            if h<1000 or h>T[-1]-500 or i and h-H[i-1,0]<500: continue
            k=int(h); z=s[k-90:k+91]; j=int(np.argmax(z)); 
            if z[j]<.5*top: continue
            ear=k-90+j; a,b=np.searchsorted(T,[h-60,h+160]); y=P[a:b]; m=y.max(); lo=int(np.argmin(y[:int(np.argmax(y))+1])); up=lo+int(np.argmax(y[lo:]>(m+y[lo])/2)); r.append(T[a+up]-ear)
        allr[v]+=r; r=np.array(r) if r else np.array([np.nan]); line+=f"  {v}: {np.median(r):+4.0f} ms ({np.percentile(r,10):+4.0f} .. {np.percentile(r,90):+4.0f})"
    d=[open(f"{q}_{v}.log").read().split("clear change ")[1].split()[0] for v in("old","new")]; print(line,"  beats without clear change old/new",d)
for v,r in allr.items(): r=np.array(r); print(v,"all: light half bright %+.0f ms after the sound, middle 80 %%: %+.0f .. %+.0f, within 30 ms: %.0f %%"%(np.median(r),*np.percentile(r,[10,90]),(abs(r)<=30).mean()*100),len(r))
