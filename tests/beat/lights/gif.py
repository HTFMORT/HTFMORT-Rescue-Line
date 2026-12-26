# moving preview: every effect as a strip of 120 LEDs, played for 4 beats, then the volume
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
N=120; NAMES=["Ball: there and back, hits the end on the beat","Twins: two meet in the middle","Rings","Paint","Chess","Disco squares","Tower: builds up over 4 beats","Bars","Train","Rainbow","Firework","Pump","Wave","Rave: only right after a drop"]
F=lambda s: ImageFont.truetype("C:/Windows/Fonts/seguisb.ttf",s)
beats=[float(l.split()[1]) for l in open("n1.txt") if l[0]=="B"]
W,H=760,14*44+64; fps=15
E=[np.fromfile(f"e{k}.rgb",np.uint8).reshape(-1,N,3).astype(float) for k in range(14)]
import json,sys
T=np.array([float(x) for x in open("times.txt").read().split()]) 
t0=beats[8]-20; t1=beats[17]-20; frames=[]
bg=Image.new("RGB",(W,H),(14,14,18)); d=ImageDraw.Draw(bg); d.text((16,10),"HTFMORT beat lights (simulator, 120 LEDs)",font=F(20),fill=(235,235,240))
for k in range(14): d.text((16,50+k*44),NAMES[k],font=F(13),fill=(165,165,175))
t=t0
while t<t1:
    im=bg.copy(); lay=np.zeros((H,W,3))
    i=np.searchsorted(T,t)-1
    for k in range(14):
        c=E[k][min(i,len(E[k])-1)]; c=255*np.clip(c/190,0,1)**.55; y=70+k*44
        for n in range(N): x=17+n*6; lay[y:y+14,x:x+5]=c[n]
    g=np.asarray(Image.fromarray(lay.astype(np.uint8)).filter(ImageFilter.GaussianBlur(5))).astype(float)
    a=np.asarray(im).astype(float)+lay+g*.55; im=Image.fromarray(np.clip(a,0,255).astype(np.uint8)); dd=ImageDraw.Draw(im)
    last=max(b for b in beats if b<=t+20) if t+20>=beats[0] else 0; q=max(0,1-(t+20-last)/180); r=8
    dd.ellipse((W-40-r,24-r,W-40+r,24+r),fill=(int(60+195*q),int(60+40*q),int(70+10*q))); dd.text((W-100,14),"beat",font=F(14),fill=(165,165,175))
    frames.append(im); t+=1000/fps
P=[f.quantize(96,dither=Image.Dither.NONE) for f in frames]; P[0].save("lights.gif",save_all=True,append_images=P[1:],duration=round(1000/fps/10)*10,loop=0,optimize=False)
frames[5].save("g1.png"); frames[len(frames)//2].save("g2.png"); print(len(frames))
