"""v16 = v14 robot, new arm v15, speaker box. Same format as tess.pkl."""
import pickle, glob, os, sys, numpy as np
sys.path.insert(0,'/path/to/cad/work')
from lib import *
T=[t for t in pickle.load(open('/path/to/work/tess.pkl','rb')) if not ((t[0].startswith('arm_') and 'rail' not in t[0]) or t[0].startswith('REF_shoulder'))]
print('kept from v14',len(T))
def rd(f): sh=TopoDS_Shape(); BRepTools.Read_s(sh,f,BRep_Builder()); return cq.Workplane(obj=cq.Shape.cast(sh))
i=9000
for d,loc in (('out2',True),('outs',False)):
    for f in sorted(glob.glob(f'/path/to/cad/work/{d}/*.brep')):
        n=os.path.basename(f)[:-5]
        if n=='REF_plugs': n='REF_plugs'
        w=rd(f); w=to_chassis(w) if loc else w; s=w.val(); b=s.BoundingBox(); v,t=s.tessellate(0.1,0.35)
        T.append((('v15_' if loc else 'spk_')+n,i,[b.xmin,b.ymin,b.zmin,b.xmax,b.ymax,b.zmax],s.Volume(),np.array([p.toTuple() for p in v],np.float32),np.array(t,np.int32))); print(T[-1][0],len(t),[round(x,1) for x in T[-1][2]]); i+=1
pickle.dump(T,open('/path/to/work/tess16.pkl','wb'))
