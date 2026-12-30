# script for the face simulator: the lines the Pi would send for a song. mkscript.py <wav|npy> <start s> <seconds> <dance|-> <palette|-> <leds> <out> [title]
import sys, os, numpy as np
R=r"<robot folder>\pi"; sys.path.insert(0,R); sys.dont_write_bytecode=True
import beats, wave
f,t0,sec,dance,pal,leds,out=sys.argv[1:8]; title=sys.argv[8] if len(sys.argv)>8 else "My song"
z=f+".npz"
if not os.path.exists(z):
    with wave.open(f) as w: x=np.frombuffer(w.readframes(w.getnframes()),"<i2")
    beats.save(z,beats.analyse(x))
d=beats.load(z); s=beats.scores(d["meta"]); d["dance"]=int(dance) if dance!="-" else max(range(10),key=lambda i:s[beats.DANCES[i]]); d["palette"]=int(pal) if pal!="-" else d["meta"]["seed"]%12
D=beats.Dancer(); L=[f"0 SONG {title}"]; t=0.0
while t<float(sec):
    for l in D.lines(1+t,"k",d,float(t0)+t,int(leds)): L.append(f"{round(t*1000)+200} {l}")
    t+=.055
L.append(f"{round(t*1000)+260} FM -1"); L.append(f"{round(t*1000)+1400} FM -1"); open(out,"w").write("\n".join(L)+"\n")
