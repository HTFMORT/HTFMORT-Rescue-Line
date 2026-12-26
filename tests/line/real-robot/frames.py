import re,sys,cv2,numpy as np
import os
D=os.environ.get('RL','rl3')
def frames(run):
    b=open(f'{D}/{run}/rec.mjpg','rb').read(); F=[]
    i=0
    while True:
        a=b.find(b'\xff\xd8\xff',i)
        if a<0: break
        h=b[max(0,a-200):a]; m=re.findall(rb'(?i)x-?t\w*:\s*([\d.]+)',h)
        n=re.findall(rb'(?i)content-length:\s*(\d+)',h); n=int(n[-1])
        F.append((float(m[-1]) if m else -1,b[a:a+n])); i=a+n
    return F
if __name__=='__main__':
    run,t0,t1,k,out=sys.argv[1],float(sys.argv[2]),float(sys.argv[3]),int(sys.argv[4]),sys.argv[5]
    F=frames(run); print(len(F),F[0][0],F[-1][0])
    G=[f for f in F if t0<=f[0]<=t1][::k]; I=[]
    for t,j in G[:12]:
        im=cv2.imdecode(np.frombuffer(j,np.uint8),1); cv2.putText(im,f'{t:.2f}',(8,30),0,1,(0,0,255),2); I.append(im)
    h=max(i.shape[0] for i in I); w=I[0].shape[1]; print(I[0].shape,[round(g[0],2) for g in G[:12]])
    c=3
    while len(I)%c: I.append(np.zeros_like(I[0]))
    M=np.vstack([np.hstack(I[i:i+c]) for i in range(0,len(I),c)]); s=min(1,1900/M.shape[1]); cv2.imwrite(out,cv2.resize(M,None,fx=s,fy=s,interpolation=cv2.INTER_AREA))
