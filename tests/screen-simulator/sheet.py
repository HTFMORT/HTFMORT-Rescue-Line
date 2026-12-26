
import sys,numpy as np
from PIL import Image,ImageDraw
raw=np.memmap(sys.argv[1],dtype='<u2',mode='r').reshape(-1,240,320); a,b,n=int(sys.argv[2]),int(sys.argv[3]),int(sys.argv[4]); cols=int(sys.argv[5]) if len(sys.argv)>5 else 5
b=min(b,len(raw)-1) if b>0 else len(raw)-1
idx=np.linspace(a,b,n).astype(int); rows=(n+cols-1)//cols; W=Image.new('RGB',(cols*324,rows*244),(60,60,60)); d=ImageDraw.Draw(W)
for k,i in enumerate(idx):
    c=raw[i].astype(np.uint32); rgb=np.stack([(c>>11&31)*255//31,(c>>5&63)*255//63,(c&31)*255//31],-1).astype(np.uint8)
    W.paste(Image.fromarray(rgb),((k%cols)*324+2,(k//cols)*244+2)); d.text(((k%cols)*324+6,(k//cols)*244+4),str(i),fill=(255,255,255))
W.save(sys.argv[6] if len(sys.argv)>6 else 'sheet.png')
