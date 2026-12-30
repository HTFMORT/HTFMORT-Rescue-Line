# gif2.py <script> <name> <from ms> <to ms> <second in the song at 0> <out.gif>: the strip as it is now and with the bass hits
import sys,numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageFilter
s,nm,a,b,off,out=sys.argv[1:7]; a,b,off=float(a),float(b),float(off); F=lambda n:ImageFont.truetype("C:/Windows/Fonts/seguisb.ttf",n); N=120; W,H=760,300; fps=25
R={v:(np.fromfile(f"{nm}_{v}.rgb",np.uint8).reshape(-1,N,3).astype(float),np.loadtxt(f"{nm}_{v}.t")) for v in("old","new")}
Hh=[(float(l.split()[1]),l.split()[2]) for l in open(s) if l[0]=="H"]; B=[float(l.split()[1]) for l in open(s) if l[0]=="B"]
bg=Image.new("RGB",(W,H),(14,14,18)); d=ImageDraw.Draw(bg); d.text((20,16),"now",font=F(17),fill=(165,165,175)); d.text((20,130),"new: reacts to the bass",font=F(17),fill=(235,235,240)); X=lambda t:20+(t-a)/(b-a)*(W-40)
d.line((20,268,W-20,268),fill=(70,70,80),width=2)
for h in B:
    if a<h<b: d.line((X(h),262,X(h),274),fill=(90,200,255),width=2)
for h,p in Hh:
    if a<h<b: d.polygon([(X(h)-6,246),(X(h)+6,246),(X(h),262)],fill=(255,60,70) if p!="100" else (255,255,255))
d.text((20,278),"blue: beat     red: bass hit",font=F(12),fill=(165,165,175)); fr=[]; t=a
while t<b:
    im=bg.copy(); lay=np.zeros((H,W,3))
    for v,y in(("old",46),("new",160)):
        q,T=R[v]; c=255*np.clip(q[max(0,np.searchsorted(T,t)-1)]/170,0,1)**.6
        for n in range(N): x=20+n*6; lay[y:y+26,x:x+5]=c[n]
    g=np.asarray(Image.fromarray(lay.astype(np.uint8)).filter(ImageFilter.GaussianBlur(14))).astype(float); im=Image.fromarray(np.clip(np.asarray(im)+lay+g*.8,0,255).astype(np.uint8)); dd=ImageDraw.Draw(im)
    dd.line((X(t),242,X(t),276),fill=(255,255,255),width=2); z=(off+t/1000); dd.text((W-130,16),"song %d:%04.1f"%(z//60,z%60),font=F(15),fill=(165,165,175))
    if any(0<=t-h<200 for h,_ in Hh): dd.text((W-130,130),"BASS!",font=F(20),fill=(255,60,70))
    fr.append(im); t+=1000/fps
P=[f.quantize(128,dither=Image.Dither.NONE) for f in fr]; P[0].save(out,save_all=True,append_images=P[1:],duration=40,loop=0); k=[int((h+d-a)/40) for h,d in((next(h for h,_ in Hh if h>a+500),110),)]; fr[k[0]].save(out.replace(".gif",".png")); print(len(fr),k)
