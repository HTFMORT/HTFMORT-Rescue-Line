"""Only the robot pictures: replaces ART_PAL, ART_OFF, ART_ROBOT, ART_TOP, ART_TOP_A inside an existing ui_art.c."""
import sys, re
import subprocess, re, io, os, numpy as np
from PIL import Image
# ---------------- robot turntable: 48 pictures, one palette, run-length coded
W,H,N=172,146,48
fr=[Image.open(f'f/{i:02d}.png').convert('RGB').resize((W,H),Image.LANCZOS) for i in range(N)]
sheet=Image.new('RGB',(W*8,H*6)); [sheet.paste(f,((i%8)*W,i//8*H)) for i,f in enumerate(fr)]
pal=sheet.quantize(256,method=Image.MEDIANCUT,dither=Image.NONE); P=np.array(pal.getpalette()[:768]).reshape(-1,3)
def rle(a):
    """PackBits: n<128 -> n+1 literal bytes, n>=128 -> next byte repeated n-126 times"""
    out=bytearray(); i=0; n=len(a); lit=bytearray()
    def flush():
        nonlocal lit
        while lit: c=lit[:128]; out.append(len(c)-1); out.extend(c); lit=lit[128:]
    while i<n:
        j=i
        while j+1<n and a[j+1]==a[i] and j-i<128: j+=1
        r=j-i+1
        if r>=3: flush(); out.append(r+126); out.append(a[i]); i=j+1
        else: lit.append(a[i]); i+=1
    flush(); return bytes(out)
data=b''; off=[0]
for f in fr:
    q=np.array(f.quantize(palette=pal,dither=Image.NONE)).ravel().tolist(); data+=rle(q); off.append(len(data))
print('turntable KB',len(data)//1024)
c565=lambda r,g,b:((int(r)&0xF8)<<8)|((int(g)&0xFC)<<3)|(int(b)>>3)
def arr(name,b,typ='uint8_t'): return f'const {typ} {name}[{len(b)}] = {{'+','.join(map(str,b))+'};\n'
# ---------------- robot from above, 0.35 px/mm, RGB565 + alpha
t=np.array(Image.open('top.png').convert('RGB')).astype(float)/255                      # 2x, on green
g=t[...,1]-np.maximum(t[...,0],t[...,2]); a=np.clip(1-g*1.25,0,1); a[a<0.12]=0
rgb=t.copy(); rgb[...,1]=np.minimum(rgb[...,1],np.maximum(rgb[...,0],rgb[...,2])*1.08+0.02)
im=np.dstack([rgb*a[...,None],a]); im=im.reshape(im.shape[0]//2,2,im.shape[1]//2,2,4).mean((1,3)); A=im[...,3]; C=np.where(A[...,None]>0,im[...,:3]/np.maximum(A[...,None],1e-6),0)
w=(A<0.99)&(np.arange(A.shape[0])[:,None]>87)&(np.arange(A.shape[0])[:,None]<108)&(np.abs(np.arange(A.shape[1])-49)<33); C=C*A[...,None]*w[...,None]+C*(~w)[...,None]; A=np.where(w,1,A)   # panel window: dark, not see-through
xs=np.where(A.max(0)>0.05)[0]; ys=np.where(A.max(1)>0.05)[0]; x0,x1,y0,y1=xs[0],xs[-1]+1,ys[0],ys[-1]+1; print('top sprite',x0,x1,y0,y1)
C=np.clip(C[y0:y1,x0:x1]*255*1.05,0,255); A=(A[y0:y1,x0:x1]*255).round().astype(int); tw,th=x1-x0,y1-y0
top=[c565(*p) for p in C.reshape(-1,3)]
f=sys.argv[1]; raw=open(f,'rb').read(); crlf=b'\r\n' in raw; s=raw.decode().replace('\r\n','\n')
print('size of top',tw,th,'front',10-y0,'mid',50-x0)
W0,H0,F0,M0=77,112,10,40; A2=np.zeros((H0,W0),int); T2=np.zeros((H0,W0),int); dx,dy=M0-(50-x0),F0-(10-y0); print('shift',dx,dy)
A2[dy:dy+th,dx:dx+tw]=A; T2[dy:dy+th,dx:dx+tw]=np.array(top).reshape(th,tw)
new={'ART_PAL':arr('ART_PAL',[c565(*p) for p in P],'uint16_t'),'ART_OFF':arr('ART_OFF',off,'uint32_t'),'ART_ROBOT':arr('ART_ROBOT',data),'ART_TOP':arr('ART_TOP',T2.ravel().tolist(),'uint16_t'),'ART_TOP_A':arr('ART_TOP_A',A2.ravel().tolist())}
for k,v in new.items():
    s,n=re.subn(rf'const \w+ {k}\[\d+\] = \{{.*?\}};\n',lambda m:v,s,flags=re.S); assert n==1,k
s=s.replace('// GENERATED from the robot CAD','// GENERATED from the robot CAD',1); open(sys.argv[2],'wb').write((s.replace('\n','\r\n') if crlf else s).encode()); print(len(s),'crlf',crlf)
