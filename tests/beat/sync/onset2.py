import numpy as np, wave, sys
from scipy.signal import butter, sosfiltfilt, sosfilt
sys.path.insert(0,"/path/to/repo/pi"); import beats
def amp(x,sr,lo,hi):
    y=sosfilt(butter(2,[lo,hi],"band",fs=sr,output="sos"),x); n=int(len(y)/sr*1000)-1; i=(np.arange(n+1)*sr/1000).astype(int); c=np.concatenate([[0],np.cumsum(y*y)]); return np.sqrt(np.maximum((c[i[1:]]-c[i[:-1]])/(i[1:]-i[:-1]),0))
def step(e,a):                       # mean of the next a ms minus mean of the last a ms, at every ms
    c=np.concatenate([[0],np.cumsum(e)]); n=len(e); t=np.arange(a,n-a); s=np.zeros(n); s[a:n-a]=(c[t+a]-2*c[t]+c[t-a])/a; return s
if __name__=="__main__":
  for q in sys.argv[1:]:
    w=wave.open(f"../v4/songs/{q}.wav"); sr=w.getframerate(); x=np.frombuffer(w.readframes(1<<30),np.int16)/32768.; d=beats.load(f"../v4/songs/{q}_2.npz"); h=d["hits"][:,0]
    B={"bass":(amp(x,sr,40,140),20),"mid":(amp(x,sr,200,1500),15),"high":(amp(x,sr,2500,9000),10)}; out=[]
    for nm,(e,a) in B.items():
        s=step(e,a); 
        for lab,T in(("hits",h),("beats",d["beats"][d["strong"]>75])):
            r=[]
            for t in T:
                i=int(round(t*1000)); 
                if i<200 or i>len(s)-200: continue
                k=s[i-90:i+91]; j=int(np.argmax(k)); 
                if k[j]>.5*np.percentile(s,99.5): r.append(j-90)
            r=np.array(r) if r else np.array([0]); out.append((lab,nm,len(r),len(T),"%+4.0f  10%% %+4.0f 90%% %+4.0f  within 15 ms of the middle: %3.0f %%"%(np.median(r),*np.percentile(r,[10,90]),(abs(r-np.median(r))<=15).mean()*100)))
    print(q); [print("   %-6s%-5s %3d of %3d  %s"%o) for o in sorted(out)]
