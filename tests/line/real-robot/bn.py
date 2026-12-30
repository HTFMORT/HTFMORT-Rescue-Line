import cv2,numpy as np
R=[('Half squares','f_half','fin30_off_0','new30_h2_1'),('Zigzag','f_zigzag','fin30_off_1','fin30_on_1'),('Corners','f_corners','fin30_off_0','fin30_on_0'),('Octagon + 90','f_octa90b','fin30_off_0','fin30_on_1')]
T=[]
for name,f,a,b in R:
    im=[]
    for t,q in (('before',a),('now',b)):
        i=cv2.imread(f'out/many/{q}/{f}_real.jpg'); h=620; g=(np.abs(i.astype(int)-np.array(i[5,5],int)).max(2)>60); xs=np.nonzero(g.any(0))[0]; i=i[:,max(0,xs.min()-60):xs.max()+60]
        i=cv2.resize(i,(int(i.shape[1]*h/i.shape[0]),h),interpolation=cv2.INTER_AREA)
        if i.shape[1]<250: i=cv2.copyMakeBorder(i,0,0,(250-i.shape[1])//2,(251-i.shape[1])//2,cv2.BORDER_REPLICATE)
        hd=np.full((44,i.shape[1],3),255,np.uint8); cv2.putText(hd,f'{name}: {t}',(8,30),cv2.FONT_HERSHEY_DUPLEX,.62,(30,30,30),1,cv2.LINE_AA); im+= [np.vstack([hd,i]),np.full((664,8,3),255,np.uint8)]
    T.append(np.hstack(im))
r1,r2=np.hstack(T[:2]),np.hstack(T[2:]); W=max(r1.shape[1],r2.shape[1]); f=lambda r:np.hstack([r,np.full((r.shape[0],W-r.shape[1],3),255,np.uint8)])
cv2.imwrite('line-map-before-now.png',np.vstack([f(r1),f(r2)])); print(W)
