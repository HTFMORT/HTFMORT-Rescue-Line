import subprocess,sys,glob,os; sys.path.insert(0,"../pi"); import beats,numpy as np
from PIL import Image,ImageDraw
T=[-.9,-.4,-.13,0,.07,.13,.27,.5,.9,1.3]; Z=[z for z in sorted(glob.glob("../../v5/songs/*_3.npz")) if any(k in z for k in sys.argv[1:])]
W=Image.new("RGB",(len(T)*164,len(Z)*124),(80,80,80)); g=ImageDraw.Draw(W)
for r,z in enumerate(Z):
    n=os.path.basename(z)[:-6]; d=beats.load(z); s=beats.scores(d["meta"]); dn=max(range(10),key=lambda i:s[beats.DANCES[i]]); H=d["hits"]; dr=[float(t) for t,p in H if p==100] or [float(H[len(H)//2][0])]; a=dr[-1]-4
    subprocess.run([sys.executable,"song.py",z,str(a),"6",str(dn if len(sys.argv)<9 else r),str(d["meta"]["seed"]%12),"a.txt",n],check=True); subprocess.run(["./fsim_new.exe","a.raw","script","a.txt"],capture_output=True)
    R=np.fromfile("a.raw","<u2").reshape(-1,240,320)
    for c,t in enumerate(T):
        p=R[min(int(round((4.2+t)*30)),len(R)-1)].astype(np.uint32); im=Image.fromarray(np.stack([(p>>11&31)*255//31,(p>>5&63)*255//63,(p&31)*255//31],-1).astype(np.uint8)).resize((160,120)); W.paste(im,(c*164,r*124)); g.text((c*164+4,r*124+106),"%s %+.2f"%(n,t),fill=(255,255,0))
W.save("drops.png"); os.remove("a.raw")
