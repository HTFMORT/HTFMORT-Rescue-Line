"""ruler.py <pi folder> [folder for pictures]: the length drawn on the line (linevision.ruler) against the true length on a simulated floor"""
import sys,math,json,time,pathlib
pi=sys.argv[1]; sys.path.insert(0,pi)
import numpy as np,cv2,simfield as sf,linevision as lv
from simfield import Course,Field
cam=(-0.0636,0.136,0.1873); pitch=48.7
rc=json.loads((pathlib.Path(__file__).resolve().parent.parent/'line'/'real-robot'/'robot_config.json').read_text(encoding='utf-8'))['line']
base=dict(rc,yaw_deg=0,roll_deg=0,pitch_deg=pitch); f=640/(2*math.tan(math.radians(69/2))); K=[f,f,320,240]
def shot(c,pose,cfg={},name=None,box=None):
    F=Field.__new__(Field); F.name='x'; F.c=c; F.cache_key=None; F.hits=0; F.k=0
    rng=np.random.default_rng(1); F.noise=[rng.normal(0,3.0,(480,640,3)).astype(np.float32) for _ in range(3)]
    im,d=F.render((pose[0]/1000,pose[1]/1000,math.radians(pose[2])),640,480,K,math.radians(pitch),cam)
    L=lv.LineVision(dict(base,**cfg)); L.process(im,d,K,0,1); L._rul_next=0; t=time.time(); r=L.ruler(im,K,1); t=time.time()-t
    if name and len(sys.argv)>2:
        a=im.copy(); info=dict(ruler=r,hud="line view (not running)"); L.draw_overlay(a,info); m=L.render(dict(info,colours=True))
        h=max(a.shape[0],m.shape[0]); a,m=[cv2.copyMakeBorder(q,0,h-q.shape[0],0,8,0) for q in (a,m)]; cv2.imwrite(f'{sys.argv[2]}/ruler_{name}.png',np.hstack([a,m]))
    return r,L,t
def near(L,pose,fn=None):
    return L._rul[2]
def C(): return Course(-900,-300,900,1600)
Y0=None
g=lv.Geometry(dict(base,mm_px=2.0,map_x_mm=260,map_y1_mm=640),K,(640,480)); 
def y_near(x):      # where the picture (or the hidden part) begins at robot x
    j=int((x-g.xs[0])/g.s); return float(g.ys[np.flatnonzero(g.valid[:,j])[-1]])-1
print('picture begins at',y_near(0),'ends',float(g.ys[np.flatnonzero(g.valid[:,130])[0]]), 'mask_y',base.get('mask_y_mm'))
W=sf.LINE_W; out=[]
def say(n,r,true,to,t):
    e=None if r is None else r['mm']-true
    ok=r is not None and r['to']==to and abs(e)<=max(6,0.025*true); out.append(ok)
    print(f"{'ok ' if ok else 'BAD'} {n:34} true {true:6.1f} {to:9} measured "+("nothing" if r is None else f"{r['mm']:6.1f} {r['to']:9} off {e:+5.1f}")+f"  {t*1000:.0f} ms")
def run(n,c,pose,true,to,cfg={}):
    r,L,t=shot(c,pose,cfg,n.replace(' ','_')); say(n,r,true,to,t); return r
# crossings and T straight ahead
for d in (300,400,500):
    c=C(); c.line([(0,-200),(0,1200)]); c.line([(-600,d),(600,d)]); run(f'cross {d}',c,(0,0,0),d-y_near(0),'crossing')
    c=C(); c.line([(0,-200),(0,d)]); c.line([(-600,d),(600,d)]); c.marker(0,d,1,-1); c.marker(0,d,-1,-1); run(f'T green {d}',c,(0,0,0),d-y_near(0),'crossing')
# single pieces: both ends in view
for L_ in (100,200,300):
    c=C(); c.line([(0,220),(0,220+L_)]); run(f'piece {L_}',c,(0,0,0),L_+W,'end')
    c=C(); a=math.radians(30); c.line([(-60,220),(-60+L_*math.sin(a),220+L_*math.cos(a))]); run(f'slanted {L_}',c,(0,0,0),L_+W,'end')
c=C(); c.line([(-60,220),(-60,360),(60,360)]); run('corner 90 (140+120)',c,(0,0,0),260+W,'end')
c=C(); c.line([(-20,220),(40,300),(-20,380),(40,460)]); run('zigzag 3x100',c,(0,0,0),300+W,'end')
c=C(); c.line(c.arc(70,230,150,180,90)); run('quarter arc r150',c,(0,0,0),math.pi*75+W,'end')
c=C(); c.line([(0,-200),(0,1400)]); c.text(110,330,'Robocup',120); yf=float(g.ys[np.flatnonzero(g.valid[:,130])[0]])+1; run('straight, text beside',c,(0,0,0),yf-y_near(0),'view')
c=C(); c.line([(0,-200),(0,420)]); run('line stops (gap)',c,(0,0,0),420+W/2-y_near(0),'end')
c=C(); run2=shot(c,(0,0,0)); print('empty floor:',run2[0])
c=C(); c.line([(0,-200),(0,400)]); c.line([(-600,400),(600,400)])
print('camera height set 10 % too big:'); r,L,t=shot(c,(0,0,0),dict(cam_h_mm=206.0)); print('  true',400-y_near(0),'shows',None if r is None else round(r['mm'],1))
print(sum(out),'of',len(out),'ok')
