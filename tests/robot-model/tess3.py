"""v18 = chassis and electronics of v14, arm v15 as printed files say (Dec 27) on the old base that stays on the robot, camera support v15 of Dec 29, speaker box, side plates of the chassis."""
import pickle, sys, numpy as np
sys.path.insert(0,'/path/to/cad/armguide')
from robot import *           # P = arm parts (arm frame), CK = camera support, B14 = old arm base, to_chassis
import lib
from OCP.BRepTools import BRepTools; from OCP.BRep import BRep_Builder; from OCP.TopoDS import TopoDS_Shape
def rd(f): sh=TopoDS_Shape(); BRepTools.Read_s(sh,f,BRep_Builder()); return cq.Workplane(obj=cq.Shape.cast(sh))
T=[t for t in pickle.load(open('/path/to/work/tess16.pkl','rb')) if not t[0].startswith(('v15_','cam_','REF_cam','REF_oakd'))]; print('kept',len(T))
i=9500
def add(n,w,tol=.08):
    global i
    s=w.val(); b=s.BoundingBox(); v,t=s.tessellate(tol,.3); T.append((n,i,[b.xmin,b.ymin,b.zmin,b.xmax,b.ymax,b.zmax],s.Volume(),np.array([p.toTuple() for p in v],np.float32),np.array(t,np.int32))); print(n,len(t),[round(x,1) for x in T[-1][2]]); i+=1
for n,w in P.items():
    if n!='arm_base': add('v15_'+n,to_chassis(w))
add('v15_arm_base',B14)
for n in ('cam_frame','cam_tray','hinge_sleeve','REF_camera_servo','REF_servo_horn'): add('c15_'+n,CK.placed(n,50))
a=lambda s: s.rotate(cq.Vector(0,0,0),cq.Vector(1,0,0),50-90).translate(cq.Vector(0,-94.89,178.85))
add('c15_REF_oak',cq.Workplane(obj=a(rd('/path/to/cad/cam/oak_real.brep').val())),.15)
plug=CK.parts['REF_camera'].cut(cq.Workplane('XY').box(200,60,60).translate((66,-43.07,0))); add('c15_REF_plug',cq.Workplane(obj=a(plug.val())))
xs=26.5-CK.vals['sleeve_play']-1.6
add('c15_REF_screw',cq.Workplane(obj=cq.Solid.makeCylinder(3.5,4,cq.Vector(xs,-94.89,178.85),cq.Vector(-1,0,0))))
pickle.dump(T,open('/path/to/work/tess18.pkl','wb')); print(len(T))
