import subprocess,sys; sys.path.insert(0,"../pi"); import beats,numpy as np
from PIL import Image,ImageDraw,ImageFont
F=ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf",15); P=[("phonk",54.0,0,5),("gangnam",None,3,2)]; out=[]
def pic(p): p=p.astype(np.uint32); return Image.fromarray(np.stack([(p>>11&31)*255//31,(p>>5&63)*255//63,(p&31)*255//31],-1).astype(np.uint8))
for n,a,dn,pl in P:
    z=f"../../v5/songs/{n}_3.npz"; d=beats.load(z); H=[float(t) for t,q in d["hits"] if q==100]; a=a or H[-1]-2.6; L=6.4
    subprocess.run([sys.executable,"song.py",z,str(a-2),str(L+2.4),str(dn),str(pl),"g.txt","My song"],check=True); R=[]
    for v in ("old","new"): subprocess.run([f"./fsim_{v}.exe",f"g_{v}.raw","script","g.txt"],capture_output=True); R.append(np.fromfile(f"g_{v}.raw","<u2").reshape(-1,240,320))
    for k in range(int(L*15)):
        i=int(round((2.2+k/15)*30)); t=a+k/15; W=Image.new("RGB",(660,284),(14,14,18)); g=ImageDraw.Draw(W); W.paste(pic(R[0][i]),(5,26)); W.paste(pic(R[1][i]),(335,26)); g.text((7,3),"before",font=F,fill=(170,170,180)); g.text((337,3),"now",font=F,fill=(255,255,255))
        x=lambda q:5+int((q-t+1.2)/3.6*650)
        for b in d["beats"]:
            if 0<=x(b)<=655: g.line((x(b),272,x(b),280),fill=(110,110,125),width=2)
        for q,p in d["hits"]:
            if 0<=x(q)<=655: g.line((x(q),268,x(q),282),fill=(255,60,80) if p==100 else (255,185,40),width=5 if p==100 else 3)
        g.line((x(t),266,x(t),284),fill=(255,255,255),width=2); out.append(W)
q=out[40].quantize(200); out=[o.quantize(200,method=Image.Quantize.MEDIANCUT,dither=Image.Dither.NONE) for o in out]; out[0].save("face_beat.gif",save_all=True,append_images=out[1:],duration=66,loop=0,optimize=True); print(len(out))
