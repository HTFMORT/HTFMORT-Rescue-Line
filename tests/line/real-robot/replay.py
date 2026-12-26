import sys,json,glob,importlib,math
import numpy as np,cv2
from frames import frames
f=640/(2*math.tan(math.radians(69/2))); K=[f,f,320,240]
M={}
for v in ('new10','new11'):
    sys.path.insert(0,v); sys.modules.pop('linevision',None); m=importlib.import_module('linevision'); sys.path.pop(0)
    M[v]=[c for n,c in vars(m).items() if isinstance(c,type) and hasattr(c,'process')][0]
sheet=[]
for run in sys.argv[1:]:
    cfg=json.load(open(f'{__import__("frames").D}/{run}/settings.json')); F=frames(run); L={}
    for v in M:
        try: L[v]=M[v](cfg)
        except TypeError: L[v]=M[v]()
        L[v].set_cfg(cfg)
    last=None; nd=0
    for k,(t,j) in enumerate(F):
        cam=cv2.imdecode(np.frombuffer(j,np.uint8),1)[:,:640]; o={v:L[v].process(cam,None,K,t,k) for v in M}
        q=[" ".join(f"{m['side']}{m['pos'][0]}{m['y']:.0f}/{m.get('cross_y') and round(m['cross_y'])}" for m in o[v].get('markers',[])) for v in M]
        e=[o[v]['entry'] and round(o[v]['entry_x']) for v in M]; d=e[0]!=e[1] and (None in e or False in e or abs(e[0]-e[1])>8)
        if q[0]!=q[1] or d:
            nd+=1; print(run,round(t,2),'old:',q[0] or '-','| new:',q[1] or '-','| entry',e if d else '')
            sheet.append((run,t,cam,L['new11'].render(scale=4)))
    print(run,len(F),'pictures',nd,'differ')
S=[]
for r,t,c,b in sheet[::max(1,len(sheet)//12)][:12]:
    b=cv2.resize(b,(int(b.shape[1]*480/b.shape[0]),480)); i=np.hstack([c,b]); cv2.putText(i,f'{r[-4:]} {t:.2f}',(8,40),0,1.2,(0,0,255),3); S.append(i)
while len(S)%3: S.append(np.zeros_like(S[0]))
W=np.vstack([np.hstack(S[i:i+3]) for i in range(0,len(S),3)]); cv2.imwrite('replay.jpg',cv2.resize(W,None,fx=1900/W.shape[1],fy=1900/W.shape[1],interpolation=cv2.INTER_AREA))
