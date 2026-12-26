import sys,json,glob,importlib,math
import numpy as np,cv2
cfg=json.load(open('robot_config.json'))['line']
f=640/(2*math.tan(math.radians(69/2))); K=[f,f,320,240]
out=[]
for v in ('new5','new6'):
    sys.path.insert(0,v); sys.modules.pop('linevision',None); m=importlib.import_module('linevision'); sys.path.pop(0)
    cls=[c for n,c in vars(m).items() if isinstance(c,type) and hasattr(c,'process')][0]
    for p in sorted(glob.glob('rl2/*goal.jpg')+glob.glob('rl2/*start.jpg')+glob.glob('rl2/*corner.jpg')):
        i=cv2.imread(p); h=i.shape[0]; cam=cv2.resize(i[:,:h*4//3],(640,480),interpolation=cv2.INTER_CUBIC)
        try: L=cls(cfg)
        except TypeError: L=cls()
        L.set_cfg(cfg); o=None
        for k in range(3): o=L.process(cam,None,K,k*.1,k)
        print(v,p[4:],i.shape,'line',o['entry'],'x',o['entry_x'] and round(o['entry_x']),'red',o['red'])
        if v=='new6':
            r=cv2.resize(L.render(scale=3),None,fx=480/ (L.render(scale=3).shape[0]),fy=480/(L.render(scale=3).shape[0])); out.append(np.hstack([cam,r]))
W=max(o.shape[1] for o in out); cv2.imwrite('realred.jpg',cv2.resize(np.vstack([np.hstack([o,np.zeros((480,W-o.shape[1],3),np.uint8)]) for o in out]),None,fx=.6,fy=.6))
