import sys,glob
from PIL import Image
f=sorted(glob.glob(sys.argv[1])); a,b=int(sys.argv[3]),int(sys.argv[4]); f=f[a:b]; c=int(sys.argv[5]) if len(sys.argv)>5 else 3; k=int(sys.argv[6]) if len(sys.argv)>6 else 2
W=Image.new('RGB',(c*(320*k+8),((len(f)+c-1)//c)*(240*k+8)),(90,90,90))
for i,p in enumerate(f): W.paste(Image.open(p).resize((320*k,240*k),0),(i%c*(320*k+8),i//c*(240*k+8)))
W.save(sys.argv[2])
