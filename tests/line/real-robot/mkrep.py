"""Green squares in recorded runs, old and new program: which ones does the new one leave out?  python mkrep.py old new"""
import sys,importlib.util,glob,json,math,cv2,numpy as np,os
cv2.setNumThreads(1)
def load(p,n):
    s=importlib.util.spec_from_file_location(n,f'{p}/linevision.py'); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
A,B=load(sys.argv[1],'a'),load(sys.argv[2],'b'); f=640/(2*math.tan(math.radians(69/2))); K=[f,f,320,240]
import frames as fr
for d in sys.argv[3:]:
    D,run=d.split('/'); fr.D=D; cfg=json.load(open(f'{d}/settings.json')); a,b=A.LineVision(cfg),B.LineVision(cfg); n=k=0; out=[]
    for i,(t,j) in enumerate(fr.frames(run)):
        im=cv2.imdecode(np.frombuffer(j,np.uint8),1)[:,:640]; x,y=a.process(im,None,K,t,i),b.process(im,None,K,t,i)
        mb=[(m['x'],m['y']) for m in y['markers']]; n+=sum(m['pos']=='before' for m in x['markers'])
        for m in x['markers']:
            if (m['x'],m['y']) not in mb and m['pos']=='before': k+=1; out.append(f"{t:.1f}:{m['side']}{m['x']:.0f},{m['y']:.0f}")
    print(d,'before-squares',n,'left out',k,' '.join(out)[:400],flush=True)
