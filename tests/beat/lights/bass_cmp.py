# cmp.py <script> <name> <out.png> [from ms] [to ms]: time runs to the right; old strip, new strip, whole light, bass hits
import sys,numpy as np
from PIL import Image,ImageDraw,ImageFont
s,nm,out=sys.argv[1:4]; a,b=(float(v) for v in sys.argv[4:6]); F=ImageFont.truetype("C:/Windows/Fonts/seguisb.ttf",15); Wd=1500; X=lambda t:int(90+(t-a)/(b-a)*(Wd-100))
im=Image.new("RGB",(Wd,470),(18,18,22)); d=ImageDraw.Draw(im)
for k,v in enumerate(("old","new")):
    p=np.fromfile(f"{nm}_{v}.rgb",np.uint8).reshape(-1,120,3); T=np.loadtxt(f"{nm}_{v}.t"); xs=np.linspace(a,b,Wd-100); q=p[np.clip(np.searchsorted(T,xs)-1,0,len(p)-1)]
    im.paste(Image.fromarray((255*np.clip(q/200.,0,1)**.55).astype(np.uint8).transpose(1,0,2)).resize((Wd-100,150),0),(90,30+k*165)); d.text((10,95+k*165),v.upper(),font=F,fill=(255,255,255))
    y=q.sum((1,2))/(120*3*255); d.line([(90+i,455-int(y[i]*160)) for i in range(len(y))],fill=((120,120,130),(255,210,60))[k],width=1+k)
d.text((10,410),"light",font=F,fill=(255,210,60))
for l in open(s):
    if l[0] in "BH":
        t=float(l.split()[1])
        if a<t<b:
            if l[0]=="H": d.polygon([(X(t)-6,2),(X(t)+6,2),(X(t),24)],fill=(255,60,70) if l.split()[2]!="100" else (255,255,255))
            else: d.line((X(t),24,X(t),29),fill=(90,200,255),width=3)
im.save(out)
