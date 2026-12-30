# lines.py <pi folder> <npz> <start s> <length s> <out> [volume]: what the Pi sends in this part of the song (time 0 = start)
import sys, random; sys.path.insert(0,sys.argv[1]); import beats, numpy as np
npz,a,n,out=sys.argv[2],float(sys.argv[3]),float(sys.argv[4]),sys.argv[5]; vol=int(sys.argv[6]) if len(sys.argv)>6 else 84
d=beats.load(npz); s=beats.scores(d["meta"]); d["dance"]=max(range(10),key=lambda i:s[beats.DANCES[i]]); d["palette"]=d["meta"]["seed"]%12
D=beats.Dancer(); random.seed(3); L=[]; t=.3
while t<n:
    for l in D.lines(1+t,"k",d,a+t,1,vol): L.append((t,l))
    t+=.05+random.uniform(0,.004)
one=d["meta"]["one"]
with open(out,"w") as f:
    for t,l in L: f.write(f"L {t*1000:.2f} {l}\n")
    for i,b in enumerate(d["beats"]):
        if .3<b-a<n: f.write(f"B {(b-a)*1000:.2f} {i-one+4} {int(d['strong'][i])}\n")
    for q,p in d["hits"]:
        if .3<q-a<n: f.write(f"H {(q-a)*1000:.2f} {int(p)}\n")
