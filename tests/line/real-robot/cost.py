import sys,time,json,math,cv2,numpy as np
sys.path.insert(0,'new6'); import linevision as m
cv2.setNumThreads(1)
cfg=json.load(open('robot_config.json'))['line']; f=640/(2*math.tan(math.radians(34.5))); K=[f,f,320,240]
i=cv2.imread('rl2/174454_01_1.1s_start.jpg'); cam=cv2.resize(i[:,:170],(640,480),interpolation=cv2.INTER_CUBIC)
L=[c for c in vars(m).values() if isinstance(c,type) and hasattr(c,'process')][0](cfg); L.set_cfg(cfg)
t=time.perf_counter(); [L.process(cam,None,K,k*.1,k) for k in range(40)]; a=(time.perf_counter()-t)/40
t=time.perf_counter()
for k in range(40):
    r=L.render(scale=3); r=cv2.resize(r,(int(r.shape[1]*480/r.shape[0]),480)); j=cv2.imencode('.jpg',np.hstack([cam,r]),[1,70])[1]
b=(time.perf_counter()-t)/40
print(f'seeing the line {a*1000:.1f} ms per picture, recording {b*1000:.1f} ms per picture, {len(j)/1024:.0f} KB; at 20 and 8 a second: {a*2000:.1f} % and {b*800:.1f} % of one core')
