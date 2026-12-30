import sys,json,math,time
pi,field,x,y,deg,cfgf=sys.argv[1:7]
sys.path.insert(0,pi)
import numpy as np,cv2,camera,linevision,simfield
camera.SimWorld.CAM_POS=(-0.0636,0.136,0.1873)
cfg=json.load(open(cfgf))['line']
w,h=640,480; f=w/(2*math.tan(math.radians(69/2))); K=[f,f,w/2,h/2]
F=simfield.Field(field); C=[c for n,c in vars(linevision).items() if isinstance(c,type) and hasattr(c,'process')][0]
im=[]
for d in [float(v) for v in deg.split(',')]:
    r=F.render((float(x)/1000,float(y)/1000,math.radians(d)),w,h,K,math.radians(48.7),camera.SimWorld.CAM_POS)
    r=r[0] if isinstance(r,tuple) else r
    L=C(cfg); L.set_cfg(cfg); o=L.process(np.ascontiguousarray(r[:,:,:3]),None,K,0,0)
    print(d,{k:o.get(k) for k in('entry','entry_x','solid','target','near','y_near')} if not o.get('near') else dict(near={k:v for k,v in o['near'].items() if k!='pts'}),flush=True); im.append(np.hstack([r[:,:,:3],cv2.resize(L.render(scale=4),(500,480))]))
cv2.imwrite('pose.jpg',np.vstack(im))
