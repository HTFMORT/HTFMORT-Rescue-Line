"""HTFMORT_robot_v18: chassis + electronics (v14), chassis side plates, arm v15 on the base that is on the robot, camera support v15 as printed, speaker box, front face."""
import sys,time; sys.path.insert(0,'/path/to/cad/armguide'); from robot import *
import glob, os, pickle
from OCP.BRepTools import BRepTools; from OCP.BRep import BRep_Builder; from OCP.TopoDS import TopoDS_Shape
def rd(f): sh=TopoDS_Shape(); BRepTools.Read_s(sh,f,BRep_Builder()); return cq.Shape.cast(sh)
t=time.time(); C=lambda r,g,b: cq.Color(r,g,b); W=C(.93,.93,.95); G=C(.35,.36,.4); D_=C(.23,.20,.32); O='/path/to/work'; os.makedirs(O,exist_ok=True)
TI=50; a=lambda s: s.rotate(cq.Vector(0,0,0),cq.Vector(1,0,0),TI-90).translate(cq.Vector(0,-94.89,178.85))
R=cq.Assembly(name='HTFMORT_robot_v18'); groups={}
skip=lambda n: (n.startswith('arm_') and 'rail' not in n) or n.startswith(('REF_shoulder','cam_','REF_cam','REF_oakd'))
for s in S:
    n=s['path'].split('/')[0]
    if not skip(n): groups.setdefault(n,[]).append(part(s['i']).val())
v14=cq.Assembly(name='chassis_and_electronics')
for n,l in groups.items(): v14.add(cq.Compound.makeCompound(l) if len(l)>1 else l[0],name=n,color=C(.75,.77,.8) if n=='chassis' else G if n.startswith('REF') else W)
side=[]
for x0,x1,q in ((-41.8,-39.8,1),(57.8,59.8,-1)):
    b=cq.Workplane('XY').box(2,237,56.5,centered=False).translate((x0,-120,39.6))
    for z in (39.6,94.1): b=b.union(cq.Workplane('XY').box(12,237,2,centered=False).translate((x0 if q>0 else x1-12,-120,z)))
    side.append(b.val())
face=cq.importers.importStep('/path/to/repo/hardware/cad/11_front_face/STEP/face_complete.step').translate((-12.04,-107.60,98.12)); print('face',[round(v,1) for v in (lambda b:(b.xmin,b.ymin,b.zmin,b.xmax,b.ymax,b.zmax))(cq.Compound.makeCompound(face.vals()).BoundingBox())],len(face.vals()))
FACE=cq.Compound.makeCompound(face.vals())
v14.add(side[0],name='chassis_side_plate_left',color=C(.75,.77,.8)); v14.add(side[1],name='chassis_side_plate_right',color=C(.75,.77,.8)); v14.add(FACE,name='front_face',color=C(.1,.1,.12))
arm=cq.Assembly(name='arm_v15')
AP={n:to_chassis(w).val() for n,w in P.items() if n!='arm_base'}; AP['arm_base_v14_stays']=B14.val()
for n,s in AP.items(): arm.add(s,name=n,color=G if n.startswith('REF') else C(.08,.2,.78) if 'shell' in n else W)
cam=cq.Assembly(name='camera_support_v15'); plug=CK.parts['REF_camera'].cut(cq.Workplane('XY').box(200,60,60).translate((66,-43.07,0)))
CP={n:CK.placed(n,TI).val() for n in ('cam_frame','cam_tray','hinge_sleeve','REF_camera_servo','REF_servo_horn')}; CP['REF_OAK_D_Lite']=a(rd('/path/to/cad/cam/oak_real.brep')); CP['REF_USB_plug']=a(plug.val())
for n,s in CP.items(): cam.add(s,name=n,color=G if n.startswith('REF') else D_)
spk=cq.Assembly(name='speaker_box_v1'); SP={os.path.basename(f)[:-5]:rd(f) for f in sorted(glob.glob('/path/to/cad/work/outs/*.brep'))}
for n,s in SP.items(): spk.add(s,name=n,color=G if n.startswith('REF') else W)
for q in (v14,arm,spk,cam): R.add(q)
R.export(O+'/HTFMORT_robot_v18_full_assembly.step'); print('step',round(time.time()-t),os.path.getsize(O+'/HTFMORT_robot_v18_full_assembly.step')//10**6,'MB',flush=True)
# triangles for the page
T=pickle.load(open('/path/to/work/tess18.pkl','rb')); T=[q for q in T if q[0]!='front_face']; b=FACE.BoundingBox(); v,f=FACE.tessellate(.1,.35); T.append(('front_face',9900,[b.xmin,b.ymin,b.zmin,b.xmax,b.ymax,b.zmax],FACE.Volume(),np.array([p.toTuple() for p in v],np.float32),np.array(f,np.int32))); pickle.dump(T,open('/path/to/work/tess18.pkl','wb')); print('face tris',len(f))
# does anything touch that shouldn't? new parts against everything else
import trimesh; from trimesh.collision import CollisionManager
def M(s): v,f=s.tessellate(.05,.2); return trimesh.Trimesh([p.toTuple() for p in v],f)
new={**{'cam:'+n:M(s) for n,s in CP.items()},**{'arm:'+n:M(s) for n,s in AP.items()}}; oth={**{'spk:'+n:M(s) for n,s in SP.items()},'side0':M(side[0]),'side1':M(side[1]),'face':M(FACE)}
for n,l in groups.items():
    if n=='chassis': continue
    for i,s in enumerate(l): oth[f'{n}#{i}']=M(s)
A_=CollisionManager(); [A_.add_object(n,m) for n,m in new.items()]; B_=CollisionManager(); [B_.add_object(n,m) for n,m in oth.items()]
print('touching others:',sorted(A_.in_collision_other(B_,return_names=True)[1]))
c=A_.in_collision_internal(return_names=True)[1]; print('camera against arm:',[x for x in c if x[0][:3]!=x[1][:3]])
from view import scene
CH=(.72,.74,.78); DK=(.28,.29,.33); WH=(.9,.9,.92); PU=(.25,.22,.36); wp=lambda s: cq.Workplane(obj=s)
rob=[(wp(cq.Compound.makeCompound(l)),CH if n=='chassis' else DK if n.startswith('REF') else PU if n.startswith(('shelf','stm32')) else WH) for n,l in groups.items()]+[(wp(s),CH) for s in side]+[(wp(FACE),(.08,.08,.1))]
rob+=[(wp(s),DK if n.startswith('REF') else (.10,.24,.85) if 'shell' in n else WH) for n,s in AP.items()]+[(wp(s),DK if n.startswith('REF') else PU) for n,s in CP.items()]+[(wp(s),DK if n.startswith('REF') else WH) for n,s in SP.items()]
U=(0,0,1)
for n,d in (('front',(0.9,-1,0.55)),('front_left',(-0.9,-1,0.5)),('back',(0.8,1,0.6)),('top',(0,-0.02,1))): scene(rob,(d,U if n!='top' else (0,-1,0)),f'{O}/robot_v18_{n}.png',size=(1600,1200),line=False)
print('done',round(time.time()-t))
