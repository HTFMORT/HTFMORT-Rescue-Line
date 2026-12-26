# everything the Pi sends while a song plays, with the time it is written. lines.py <npz> <seconds> <out> [volume]
import sys, random; sys.path.insert(0,sys.argv[1]); import beats, numpy as np
npz,sec,out=sys.argv[2],float(sys.argv[3]),sys.argv[4]; vol=int(sys.argv[5]) if len(sys.argv)>5 else 70
d=beats.load(npz); s=beats.scores(d["meta"]); d["dance"]=max(range(10),key=lambda i:s[beats.DANCES[i]]); d["palette"]=d["meta"]["seed"]%12
import inspect; new="vol" in inspect.signature(beats.Dancer.lines).parameters
D=beats.Dancer(); random.seed(3); L=[]; t=.4; q=0
cs=lambda b: f"{b}*{__import__('functools').reduce(lambda a,c:a^ord(c),b,0):02X}"
due={"FC idle":[0,1.0],"VIS 3 idle 62 black 15 ":[.1,.5],"LN 0 0 0 1 0 0 0 0 0 0":[.2,.5],"PI 41 512 1461 8023 2310 -1":[.3,1.0],"MU S 1 12 29 70 3 1 Test song one":[.4,1.0],"NET wifi 192.168.1.20 home":[.5,3.0],"PING":[.25,.5]}
while t<sec:
    for k,v in due.items():
        if t>=v[0]:
            v[0]+=v[1]; q+=1; L.append((t,cs(f"@{q} PING") if k=="PING" else k))
    for l in D.lines(1+t,"k",d,t,1,*([vol] if new else [])): L.append((t,l))
    t+=.05+random.uniform(0,.004)
b=d["beats"]; one=d["meta"]["one"]
with open(out,"w") as f:
    for t,l in L: f.write(f"L {t*1000:.2f} {l}\n")
    for i in range(len(b)):
        if .6<b[i]<sec-.6: f.write(f"B {b[i]*1000:.2f} {i-one+4} {int(d['strong'][i])}\n")
