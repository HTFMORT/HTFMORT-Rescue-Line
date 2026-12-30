# the moment the old rule took the dashed line: what the new rule says to the same recorded pictures
import sys,json,cv2,numpy as np,frames,csv,math
sys.path.insert(0,sys.argv[1]); import linevision
C=[c for n,c in vars(linevision).items() if isinstance(c,type) and hasattr(c,'process')][0]
f=640/(2*math.tan(math.radians(69/2))); K=[f,f,320,240]
for run,a,b in (('235328',33.2,34.0),('235328',75.6,76.4),('235550',52.4,53.1),('235550',99.4,100.7)):
    cfg=json.load(open(f'{frames.D}/{run}/settings.json')); L=C(cfg); L.set_cfg(cfg)
    for k,(t,j) in enumerate(frames.frames(run)):
        if not a<=t<=b: continue
        o=L.process(cv2.imdecode(np.frombuffer(j,np.uint8),1)[:,:640],None,K,t,k); L.reset_track(0) if not o['entry'] else None
        n=o.get('near'); print(run,round(t,2),'entry' if o['entry'] else '-','y_near',o['y_near'],n and (round(n['x']),round(n['y']),round(n['d']),round(n['len'])),'old takes it:',bool(n and n['d']<260 and n['len']>30 and n['x']>=-25),'new:',bool(n and n['d']<260 and n['len']>30 and n['x']>=-25 and n['y']<o['y_near']+60))
