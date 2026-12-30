import cv2,numpy as np,sys,json
a=[]
for q in sys.argv[2:]:
    i=cv2.imread(f'out/many/{q}_real.jpg'); h=700; i=cv2.resize(i,(int(i.shape[1]*h/i.shape[0]),h)); cv2.putText(i,q,(5,20),0,.55,(0,0,255),2); a.append(i)
cv2.imwrite(sys.argv[1],np.hstack(a))
