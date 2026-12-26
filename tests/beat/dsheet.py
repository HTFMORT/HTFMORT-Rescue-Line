import sys,numpy as np
from PIL import Image,ImageDraw
def pic(raw,i,s=240):
    c=raw[i].astype(np.uint32); return Image.fromarray(np.stack([(c>>11&31)*255//31,(c>>5&63)*255//63,(c&31)*255//31],-1).astype(np.uint8)).resize((s,s*3//4))
D=["bounce","headbang","cool","sway","robot","stars","gym","hands","singer","party"]; st,step,n=int(sys.argv[1]),int(sys.argv[2]),int(sys.argv[3]); ks=[int(x) for x in sys.argv[4].split(",")]
W=Image.new("RGB",(n*242,len(ks)*184),(70,70,70)); d=ImageDraw.Draw(W)
for r,k in enumerate(ks):
    raw=np.memmap(f"d{k}.raw",dtype="<u2",mode="r").reshape(-1,240,320)
    for j in range(n): W.paste(pic(raw,min(st+j*step,len(raw)-1)),(j*242,r*184))
    d.text((4,r*184+160),D[k],fill=(255,255,0))
W.save(sys.argv[5],quality=88)
