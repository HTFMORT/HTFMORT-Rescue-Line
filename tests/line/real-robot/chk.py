import re,sys,cv2,numpy as np,csv,glob
d=sys.argv[1].rstrip('/\\'); B=open(d+'/rec.mjpg','rb').read(); p=0;F=[]
while p<len(B):
    e=B.find(b'\r\n\r\n',p); h=B[p:e].decode(); n=int(re.search(r'Length: (\d+)',h)[1]); F.append((float(re.search(r'X-T: ([-\d.]+)',h)[1]),B[e+4:e+4+n])); p=e+4+n+2
t=[f[0] for f in F]; dt=np.diff(t); print('pictures',len(F),'from %.1f to %.1f s'%(t[0],t[-1]),'fps %.1f'%(1/np.median(dt)),'worst gap %.2f'%dt.max(),'KB each %.0f'%(len(B)/len(F)/1024))
im=cv2.imdecode(np.frombuffer(F[len(F)//3][1],np.uint8),1); print(im.shape); cv2.imwrite('rec_frame.jpg',im)
R=[float(r['t']) for r in csv.DictReader(open(d+'.csv')) if r['event']=='follow']; x=np.diff(R); print('control step median %.0f ms p95 %.0f'%(np.median(x)*1000,np.percentile(x,95)*1000)); print(open(d+'.csv').readlines()[5][:200])
