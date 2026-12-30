# sheet.py <raw> <first> <step> <n> <cols> <out> <song second of picture 0>
import sys,numpy as np; from PIL import Image,ImageDraw
r=np.memmap(sys.argv[1],"<u2","r").reshape(-1,240,320); a,s,n,c=map(int,sys.argv[2:6]); z=float(sys.argv[7]); W=Image.new("RGB",(c*204,-(-n//c)*154),(80,80,80)); d=ImageDraw.Draw(W)
for k in range(n):
    p=r[min(a+k*s,len(r)-1)].astype(np.uint32); im=Image.fromarray(np.stack([(p>>11&31)*255//31,(p>>5&63)*255//63,(p&31)*255//31],-1).astype(np.uint8)).resize((200,150)); W.paste(im,(k%c*204,k//c*154)); d.text((k%c*204+4,k//c*154+2),"%.2f"%(z+(a+k*s)/30),fill=(255,255,0))
W.save(sys.argv[6])
