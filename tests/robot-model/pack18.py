"""CAD triangles -> small binary replica for the page. Frame: X right, Y up, Z backwards, mm, origin = turning centre on the floor."""
import pickle, json, struct, collections, numpy as np, trimesh, fast_simplification as fs
T=pickle.load(open('/path/to/work/tess18.pkl','rb'))
CX,CY,CZ=9.0,19.0,5.8
def conv(v): return np.column_stack([CX-v[:,0],v[:,2]-CZ,v[:,1]-CY]).astype(np.float64)
WHITE={'panel_base','panel_face','arm_spine','arm_cover','arm_base','arm_rail_side','arm_rail_rear','pi_rail_front','pi_pedestal_rear_left','pi_pedestal_rear_right','relay_rail_front','relay_rail_rear','pca9685_beam_left','pca9685_beam_right','driver_rail_front','driver_rail_rear'}
NAVY={'shelf_L','shelf_R','stm32_plate','stm32_rail_front','stm32_rail_rear','cam_mast','cam_tray','cam_lid','cam_rail_side','cam_rail_rear'}
MAT={'REF_shield':'blue','REF_nucleo':'pcbw','REF_pi5':'green','REF_yahboom':'black','REF_pca9685':'blue','REF_relay':'relay','REF_oakd':'dark','REF_shoulder_servo':'dark','REF_shoulder_horn':'steel','REF_cam_servo':'servo','REF_cam_horn':'white',
 'arm_actuator':'steel','arm_bracket_rear':'steel','arm_bracket_front':'steel','arm_carriage':'white','arm_shell_L':'black','arm_shell_R':'black','arm_claw_servo_L':'servo','arm_claw_servo_R':'servo','arm_claw_horn_L':'white','arm_claw_horn_R':'white'}
GRP={'arm_spine':'arm','arm_cover':'arm','arm_bracket_rear':'arm','arm_actuator':'arm','REF_shoulder_horn':'arm','arm_bracket_front':'slide','arm_carriage':'slide','arm_claw_servo_L':'slide','arm_claw_servo_R':'slide','arm_shell_L':'clawL','arm_claw_horn_L':'clawL','arm_shell_R':'clawR','arm_claw_horn_R':'clawR'}
WHITE|={'v15_arm_1_spine','v15_arm_2_cover','v15_arm_3_carriage','v15_arm_3b_slide_rail','v15_arm_base','spk_speaker_box','spk_speaker_cover','spk_nut_bar'}
MAT.update({'v15_REF_shoulder_servo_40kg':'dark','v15_REF_shoulder_horn':'steel','v15_REF_piston_IP60WR':'steel','v15_REF_bracket_front':'steel','v15_REF_bracket_rear':'steel','v15_REF_claw_servo_left':'dark','v15_REF_claw_servo_right':'dark','v15_REF_claw_horn_left':'white','v15_REF_claw_horn_right':'white','v15_arm_4_shell_left':'claw','v15_arm_5_shell_right':'claw',
 'spk_REF_speaker_BF32':'dark','spk_REF_amplifier_MAX98357A':'blue','spk_REF_plugs':'black','spk_amp_washer_left':'white','spk_amp_washer_right':'white'})
GRP.update({'v15_arm_1_spine':'arm','v15_arm_2_cover':'arm','v15_REF_shoulder_horn':'arm','v15_REF_bracket_rear':'arm','v15_REF_piston_IP60WR':'arm','v15_REF_bracket_front':'slide','v15_arm_3_carriage':'slide','v15_arm_3b_slide_rail':'slide','v15_REF_claw_servo_left':'slide','v15_REF_claw_servo_right':'slide','v15_arm_4_shell_left':'clawL','v15_REF_claw_horn_left':'clawL','v15_arm_5_shell_right':'clawR','v15_REF_claw_horn_right':'clawR'})
NAVY|={'c15_cam_frame','c15_cam_tray'}
MAT.update({'front_face':'black','c15_hinge_sleeve':'navy','c15_REF_camera_servo':'dark','c15_REF_servo_horn':'white','c15_REF_oak':'dark','c15_REF_plug':'black','c15_REF_screw':'steel'})
for n in ('c15_cam_tray','c15_REF_oak','c15_REF_plug','c15_REF_servo_horn'): GRP[n]='cam'
def chassis_mat(b,vol):
    dx,dy,dz=b[3]-b[0],b[4]-b[1],b[5]-b[2]; side=b[0]>60 or b[3]<-42
    if side and dx>38 and max(dy,dz)<20: return 'track'
    if abs(vol-430)<2: return 'steel'                       # springs
    if vol>30000: return 'plate' if b[2]>120 else 'metal'   # top deck black, lower body bare metal
    return 'track' if side and vol>1500 else 'metal' if vol<900 else 'plate'
B=collections.defaultdict(list); drop=0; tot=0; LINKS=[]
for name,i,b,vol,v,f in T:
    if name.startswith('REF_rail'): 
        # power-rail boards on the side shelves: the CAD has only their envelope; drawn as board + terminal blocks (as in the photos)
        x0,x1,y0,y1,z0=b[0],b[3],b[1],b[4],b[2]
        for lo,hi,m in [((x0,y0,z0),(x1,y1,z0+1.6),'blue')]+[((x0+4,y0+8+k*25,z0+1.6),(x0+12,y0+26+k*25,z0+11.6),'relay') for k in range(4)]:
            q=trimesh.creation.box(bounds=[lo,hi]); B[('body',m)].append((conv(np.array(q.vertices)),np.array(q.faces)))
        continue
    if name=='chassis' and abs(vol-1301)<30: LINKS.append((b,v,f)); continue
    size=max(b[3]-b[0],b[4]-b[1],b[5]-b[2])
    m=trimesh.Trimesh(v,f,process=True); 
    if name=='chassis' and (size<6.5): drop+=1; continue
    n=len(m.faces); area=m.area
    if name=='chassis': tgt=int(np.clip(area/ (16 if size<45 else 45),48,1400)); tgt=560 if abs(vol-430)<2 else tgt
    elif name=='REF_shoulder_servo': tgt=1500
    elif name=='panel_face': tgt=4200
    elif name in('spk_speaker_cover','spk_speaker_box','v15_arm_1_spine','v15_arm_3_carriage','v15_arm_base','c15_cam_frame','c15_cam_tray'): tgt=n
    elif name=='c15_REF_oak': tgt=3000
    elif name=='front_face': tgt=n
    else: tgt=min(n,1600)
    if n>tgt: vv,ff=fs.simplify(m.vertices.astype(np.float32),m.faces.astype(np.int32),target_count=tgt,agg=5); 
    else: vv,ff=m.vertices,m.faces
    mat=chassis_mat(b,vol) if name=='chassis' else 'white' if name in WHITE else 'navy' if name in NAVY else MAT[name]
    B[(GRP.get(name,'cam' if name in('cam_tray','cam_lid','REF_oakd','REF_cam_horn') else 'body'),mat)].append((conv(np.asarray(vv,float)),np.asarray(ff)))
for x0,x1,s_ in ((-41.8,-39.8,1),(57.8,59.8,-1)):
    for lo,hi in (((x0,-120,39.6),(x1,117,96.1)),)+tuple(((min(x0,x0+s_*10+(0 if s_>0 else 0)),-120,z),(max(x1,x1+s_*10),117,z+2)) for z in (39.6,94.1)):
        q=trimesh.creation.box(bounds=[lo,hi]); B[('body','metal')].append((conv(np.array(q.vertices)),np.array(q.faces)))
SC=0.0125; head={'scale':SC,'meshes':[]}; blob=b''; 
def crease(v,f,ang=38):
    """split vertices where the angle between faces is sharp -> smooth curved parts, crisp edges"""
    m=trimesh.Trimesh(v,f,process=True); fn=m.face_normals; ar=m.area_faces; cos=np.cos(np.radians(ang))
    F=m.faces; vf=collections.defaultdict(list)
    for t,tri in enumerate(F):
        for c in range(3): vf[tri[c]].append((t,c))
    P,N=[],[]; idx=np.zeros_like(F)
    for vi,lst in vf.items():
        ts=np.array([t for t,_ in lst]); nn=fn[ts]; ok=nn@nn.T>cos; keys={}
        for a,(t,c) in enumerate(lst):
            s=(nn[ok[a]]*ar[ts[ok[a]],None]).sum(0); s/=np.linalg.norm(s)+1e-12; k=tuple(np.round(s*24).astype(int))
            if k not in keys: keys[k]=len(P); P.append(m.vertices[vi]); N.append(s)
            idx[t,c]=keys[k]
    return np.array(P),np.array(N),idx
allv=[]
for (g,mat),lst in sorted(B.items()):
    Ps,Ns,Is=[],[],[]; o=0
    for v,f in lst:
        p,nn,ix=crease(v,f)
        if not len(p): continue
        Ps.append(p); Ns.append(nn); Is.append(ix+o); o+=len(p)
    p=np.vstack(Ps); nn=np.vstack(Ns); ix=np.vstack(Is); allv.append(p); tot+=len(ix)
    a=np.round(p/SC).astype(np.int16); nb=np.clip(np.round(nn*127),-127,127).astype(np.int8)
    pa=np.zeros((len(a),4),np.int16); pa[:,:3]=a; na=np.zeros((len(a),4),np.int8); na[:,:3]=nb
    ib=ix.astype(np.uint16 if o<65536 else np.uint32).ravel()
    e={'g':g,'m':mat,'nv':len(a),'ni':len(ib),'p':len(blob)}; blob+=pa.tobytes(); e['n']=len(blob); blob+=na.tobytes(); e['i']=len(blob); blob+=ib.tobytes(); blob+=b'\0'*(-len(blob)%4); e['w']=32 if o>=65536 else 16
    head['meshes'].append(e)
# ---- track links: one simplified link + where every link sits (so the page can roll the tracks)
base=min(LINKS,key=lambda l:abs((l[0][1]+l[0][4])/2-19)+l[0][2]*10); bv=conv(base[1]); c0=bv.mean(0)
G=2.4; loc=bv-c0; q=np.round(loc/G).astype(int); uq,inv=np.unique(q,axis=0,return_inverse=True); inv=inv.ravel()
cen=np.array([loc[inv==k].mean(0) for k in range(len(uq))]); F=inv[base[2]]; F=F[(F[:,0]!=F[:,1])&(F[:,1]!=F[:,2])&(F[:,0]!=F[:,2])]
_,ui=np.unique(np.sort(F,1),axis=0,return_index=True); F=F[ui]; print('link',len(base[2]),'->',len(F))
poses={'L':[],'R':[]}
for b,v,f in LINKS:
    w=conv(v); 
    if len(w)!=len(bv): print('odd link',len(w)); continue
    H=loc.T@(w-w.mean(0)); U,S,Vt=np.linalg.svd(H); D=np.diag([1,1,np.sign(np.linalg.det(Vt.T@U.T))]); R=Vt.T@D@U.T; err=np.abs((loc@R.T)+w.mean(0)-w).max()
    if err>2: continue                          # the other side's link is its mirror image: taken from this side below
    Q=trimesh.transformations.quaternion_from_matrix(np.vstack([np.hstack([R,[[0],[0],[0]]]),[0,0,0,1]])); poses['R' if w[:,0].mean()>0 else 'L'].append((w.mean(0),[Q[1],Q[2],Q[3],Q[0]]))
    allv.append(w)
def chain(P):
    P=P[:]; cur=P.pop(int(np.argmin([p[0][1]*10+abs(p[0][2]) for p in P]))); out=[cur]
    k=int(np.argmin([np.linalg.norm(p[0]-cur[0])+(1e3 if p[0][2]>cur[0][2] else 0) for p in P])); cur=P.pop(k); out.append(cur)   # bottom row runs to the front (-Z)
    while P:
        k=int(np.argmin([np.linalg.norm(p[0]-cur[0]) for p in P])); cur=P.pop(k); out.append(cur)
    d=[np.linalg.norm(out[i][0]-out[i-1][0]) for i in range(len(out))]; print('links',len(out),'step',round(min(d),1),round(max(d),1)); return [[*np.round(p,2).tolist(),*np.round(q,4).tolist()] for p,q in out]
ok='L' if len(poses['L'])>len(poses['R']) else 'R'; ch=chain(poses[ok]); mir=[[-c[0]]+c[1:] for c in ch]; head['links']={ok:ch,('R' if ok=='L' else 'L'):mir}
p,nn,ix=crease(cen,F); e={'g':'link','m':'track','nv':len(p),'ni':ix.size,'p':len(blob)}; pa=np.zeros((len(p),4),np.int16); pa[:,:3]=np.round(p/SC); na=np.zeros((len(p),4),np.int8); na[:,:3]=np.round(nn*127)
blob+=pa.tobytes(); e['n']=len(blob); blob+=na.tobytes(); e['i']=len(blob); blob+=ix.astype(np.uint16).ravel().tobytes(); blob+=b'\0'*(-len(blob)%4); e['w']=16; head['meshes'].append(e)
V=np.vstack(allv); print('box',V.min(0).round(1),V.max(0).round(1)); print('dropped',drop,'tris',tot)
body=np.vstack([p for (g,_),l in B.items() if g in('body','cam') for p,_ in l]+[conv(l[1]) for l in LINKS]); print('without arm',body.min(0).round(1),body.max(0).round(1))
tr=np.vstack([conv(l[1]) for l in LINKS]); print('tracks',tr.min(0).round(1),tr.max(0).round(1))
piv=lambda x,y,z:[round(CX-x,2),round(z-CZ,2),round(y-CY,2)]
head['pivots']={'shoulder':piv(-16.85,-125,176.2),'clawL':piv(-11.05,-277,180),'clawR':piv(8.95,-277,180),'cam':piv(73.9,-94.9,178.8),'lens':piv(66.5,-117,196)}
head['screen']={'c':piv(8.96,122.32,186.02),'w':71,'h':49.5}
h=json.dumps(head,separators=(',',':')).encode(); h+=b' '*(-(len(h)+4)%4)
open('/path/to/work/robot18.bin','wb').write(struct.pack('<I',len(h))+h+blob); print('bytes',4+len(h)+len(blob),head['pivots'])
for e in head['meshes']: print(e['g'],e['m'],e['nv'],e['ni']//3)
