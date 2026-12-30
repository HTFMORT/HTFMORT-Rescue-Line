# python sheet.py out.jpg run:t run:t ... (RL=dir)
import sys,cv2,numpy as np,frames as fr
C=[]
want={}
for a in sys.argv[2:]:
    r,t=a.split(':'); want.setdefault(r,[]).append(float(t))
for r,ts in want.items():
    F=[(t,j) for t,j in fr.frames(r)]
    for w in ts:
        t,j=min(F,key=lambda x:abs(x[0]-w)); im=cv2.imdecode(np.frombuffer(j,np.uint8),1); im=cv2.resize(im,(int(im.shape[1]*300/im.shape[0]),300))
        cv2.putText(im,f'{r} {t:.1f}',(5,20),0,.6,(0,0,255),2); C.append(im)
w=max(c.shape[1] for c in C); C=[cv2.copyMakeBorder(c,2,2,0,w-c.shape[1]+4,cv2.BORDER_CONSTANT) for c in C]
n=max(1,min(4,1900//w)); 
while len(C)%n: C.append(np.zeros_like(C[0]))
cv2.imwrite(sys.argv[1],np.vstack([np.hstack(C[i:i+n]) for i in range(0,len(C),n)]))
