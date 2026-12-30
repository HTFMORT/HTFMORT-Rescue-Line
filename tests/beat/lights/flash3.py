# flash3.py <name>... : rule for people with photosensitivity: at most 3 flashes in any second. A flash = up by 10 % of full white and down again.
import sys,numpy as np
def ups(y,T,th=.1):
    lo=hi=y[0]; d=0; out=[]
    for t,v in zip(T,y):
        hi=max(hi,v); lo=min(lo,v)
        if d<=0 and v>lo+th: d=1; out.append(t); hi=v
        elif d>=0 and v<hi-th: d=-1; lo=v
    return np.array(out)
if __name__=="__main__":
    for nm in sys.argv[1:]:
        a=np.fromfile(f"{nm}.rgb",np.uint8).reshape(-1,120,3)/255.; T=np.loadtxt(f"{nm}.t")/1000; m=T>1; lum=(a@np.array([.2126,.7152,.0722]))[m]; T=T[m]; r=[]
        for y in [lum.mean(1)]+[lum[:,k:k+30].mean(1) for k in(0,30,60,90)]:
            w=ups(y,T); r.append((max([((w>=t)&(w<t+1)).sum() for t in w],default=0),sum(((w>=t)&(w<t+1)).sum()>3 for t in w)))
        print(f"{nm:14s} whole strip: busiest second {r[0][0]} (more than 3: {r[0][1]} x)   a quarter: busiest {max(v[0] for v in r[1:])} (more than 3: {max(v[1] for v in r[1:])} x)")
