"""The way driven, reckoned again from a recorded run (encoder counts, commands, gyro, pictures).  RL=rl7 python odorep.py <pi> run [count length at the start]"""
import sys,json,types,math,csv,cv2,numpy as np
cv2.setNumThreads(1)
import frames as fr
sys.path.insert(0,sys.argv[1]); import linevision as m, line
f=640/(2*math.tan(math.radians(69/2))); K=[f,f,320,240]; run=sys.argv[2]
cfg=json.load(open(f'{fr.D}/{run}/settings.json')); L=m.LineVision(cfg); c=dict(line.DEFAULTS); c.update(cfg)
A=[r for r in csv.DictReader(open(f'{fr.D}/{run}/run.csv',encoding='utf-8',errors='replace')) if r['enc'] and r['yaw']]
clk=[0.0]; tm=types.SimpleNamespace(time=lambda:clk[0]); line.time=tm
P=types.SimpleNamespace(cfg={'line':c},last_tel={},vision=types.SimpleNamespace(line=L),info=None)
r=line.LineRunner(P); r.yaw_known=True; r.yaw_sign=-1; r.speed_k=float(c['speed_mm_s'])/100; r.enc_f=1.0; r.slip_s=1.0; r.fm_last=0.0
if len(sys.argv)>3: r.enc_k=float(sys.argv[3])
F=fr.frames(run); fi=0; out=[]; T0=float(A[0]['t']); seq=0
def tel(q):
    P.last_tel={'enc':[int(x) for x in q['enc'].split('/')],'ms':int(float(q['t'])*1000),'imu':{'ok':1,'yaw':float(q['yaw'])*10},'mot':{'mv':int(float(q['vb'] or 11.5)*1000)}}
hi=-1e9; drops=[]; tu=-9; seg=[]
for q in A:
    t=float(q['t']); clk[0]=1000+t
    while fi<len(F) and F[fi][0]<=t:
        ft,j=F[fi]; fi+=1; seq+=1
        if q['state'] in('turn',): continue
        o=L.process(cv2.imdecode(np.frombuffer(j,np.uint8),1)[:,:640],None,K,1000+ft,seq); o['t']=1000+ft; r.state=q['state']; r._floor_motion(o)
    if q['event']=='turned':
        tel(q); r._odo_t=clk[0]; r._tgt,r._act,r._real=[0,0],[0.,0.],(0.,0.); r.pose=r.pose[:2]+(-float(q['yaw']),); r.poses=[(clk[0],)+r.pose]; r._floor_reset(); r._enc_reset(); tu=t; hi=r.travel
        st=r.travel; e0=int(q['enc'].split('/')[0]); seg=[t,st,e0,float(q['yaw']),0]; continue
    if q['event'] in('turn','enc_half','look','turn_learn'): seg=[]; tel(q); r._tgt=[0,0]; r._odo(); hi=r.travel; continue
    tel(q); r._odo(); r._tgt=[float(q['l'] or 0),float(q['r'] or 0)]; r.bst=float(q['boost'] or 0)
    if min(r._tgt)<0: hi=r.travel; seg=[]
    hi=max(hi,r.travel)
    if hi-r.travel>=12: drops.append((round(t,1),round(hi-r.travel))); hi=r.travel
    if seg and abs(float(q['yaw'])-seg[3])>6: seg=[]
    if seg and t-seg[0]>=.9: out.append((seg[0],round(r.travel-seg[1]),round((seg[2]-int(q['enc'].split('/')[0]))*.0877))); seg=[]
print(run,'way %.0f'%r.travel,'count length x %.2f'%r.enc_k,'jumps back',drops,'| 0.9 s after turns, reckoned/true:',' '.join(f'{a}/{b}' for _,a,b in out))
