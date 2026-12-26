import numpy as np
from PIL import Image,ImageDraw
D=["bounce","headbang","cool","sway","robot","stars","gym","hands","singer","party"]; W=Image.new("RGB",(5*250,2*330),(70,70,70)); d=ImageDraw.Draw(W)
for k in range(10):
    a=np.fromfile(f"L{k}.rgb",np.uint8).reshape(-1,120,3)[6:106]; a=(255*(a/255.0)**.55).astype(np.uint8)
    W.paste(Image.fromarray(a).resize((240,300),0),((k%5)*250+4,(k//5)*330+22)); d.text(((k%5)*250+6,(k//5)*330+5),D[k],fill=(255,255,0))
W.save("leds.png")
