# most flashes in a second on the screen (whole, any quarter): up and down again by a tenth of full brightness, darker side below 0.8
import sys,numpy as np
for f in sys.argv[1:]:
    r=np.memmap(f,"<u2","r").reshape(-1,240,320); L=np.zeros((len(r),5))
    lin=lambda v: (v/255.)**2.2
    for i,p in enumerate(r):
        p=p[::2,::2].astype(np.uint32); y=.2126*lin((p>>11)*255/31)+.7152*lin((p>>5&63)*255/63)+.0722*lin((p&31)*255/31); L[i]=[y.mean(),y[:60,:80].mean(),y[:60,80:].mean(),y[60:,:80].mean(),y[60:,80:].mean()]
    o=[]
    for c in range(5):
        v=L[:,c]; ev=[]; lo=hi=v[0]; up=None
        for i,a in enumerate(v):
            if up is not True and a>lo+.1 and lo<.8: ev.append(i); up=True; hi=a
            elif up is True and a<hi-.1: up=False; lo=a
            hi=max(hi,a) if up else hi; lo=min(lo,a) if not up else lo
        ev=np.array(ev); o.append(max([((ev>=e)&(ev<e+30)).sum() for e in ev],default=0))
    print(f,"whole",o[0],"quarter",max(o[1:]),"brightness %.2f..%.2f"%(L[:,0].min(),L[:,0].max()))
