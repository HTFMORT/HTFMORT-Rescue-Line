import numpy as np, subprocess, sys
from PIL import Image,ImageDraw
def go(scene,out,per=8,marks=None,cell=240,extra=0):
    o=subprocess.run(['./fsim','n1.raw',scene],capture_output=True,text=True).stdout.splitlines(); end=int([l for l in o if l.startswith('END')][0].split()[1])
    r=np.memmap('n1.raw',dtype='<u2',mode='r').reshape(-1,240,320); M=marks or [(scene,0,end-1)]
    h=cell*3//4; W=Image.new('RGB',(per*(cell+2),len(M)*(h+4)),(60,60,60)); d=ImageDraw.Draw(W)
    for j,(n,a,b) in enumerate(M):
        for k,i in enumerate(np.linspace(a,min(b,len(r)-1),per).astype(int)):
            c=r[i].astype(np.uint32); rgb=np.stack([(c>>11&31)*255//31,(c>>5&63)*255//63,(c&31)*255//31],-1).astype(np.uint8); W.paste(Image.fromarray(rgb).resize((cell,h)),(k*(cell+2),j*(h+4)))
        d.text((4,j*(h+4)+3),n,fill=(255,255,0))
    W.save(out,quality=88); return end,[l for l in o if l.startswith('EVT')]
if __name__=='__main__':
    L="happy 2300,scared 1500,curious 2400,smug 2600,love 2400,sad 2500,laugh 2200,content 2200,money 2300,angry 1800,calm 5000,surprised 1800,smug 3500,sleepy 2600,whee 2000".split(',')
    M=[];t=0
    for l in L: n,ms=l.split(); T=int(ms)/1000+.8; M.append((l,int(t*30)+2,int((t+int(ms)/1000)*30))); t+=T
    print(go('show','/tmp/show.jpg',7,M)[0]); print(go('see','/tmp/see.jpg',10)[0]); e,ev=go('mood','/tmp/mood.jpg',10,[('good',5,410),('bad',440,830)]); print(ev[:8]); e,ev=go('tired','/tmp/tired.jpg',10,[('tired',900,2800),('tired2',2900,4500),('tired3',4500,5330)]); print(ev)
