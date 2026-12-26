import sys,numpy as np
N=["ball","twins","rings","paint","chess","disco","tower","bars","train","rainbow","firework","pump","wave","rave","show"]; e=int(sys.argv[1])
a=np.fromfile(f"q{e}.rgb",np.uint8).reshape(-1,120,3)/255.; T=np.loadtxt("qt.txt")/1000; m=T>3; a=a[m];T=T[m]
def fl(y):
    top=np.percentile(y,99); lo=hi=y[0]; n=0; d=0
    for v in y:
        hi=max(hi,v); lo=min(lo,v)
        if d<=0 and v>lo+max(.1*top,.25*lo): d=1; n+=1; hi=v
        elif d>=0 and v<hi-max(.1*top,.2*hi): d=-1; lo=v
    return n/(T[-1]-T[0])
lum=a@np.array([.2126,.7152,.0722]); print(f"{N[e]:9s} whole strip {fl(lum.mean(1)):.1f} flashes/s, a quarter of it {max(fl(lum[:,k:k+30].mean(1)) for k in (0,30,60,90)):.1f}")
