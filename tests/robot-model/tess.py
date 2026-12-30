import json, numpy as np, pickle, collections
import cadquery as cq
from OCP.BRepTools import BRepTools; from OCP.BRep import BRep_Builder; from OCP.TopoDS import TopoDS_Shape
L=json.load(open('/tmp/v14/solids.json')); out=[]; n=collections.Counter()
for d in L:
    s=TopoDS_Shape(); BRepTools.Read_s(s,f"/tmp/v14/parts/p{d['i']}.brep",BRep_Builder()); sh=cq.Shape.cast(s)
    name=d['path'].split('/')[0]; b=d['bb']; size=max(b[3]-b[0],b[4]-b[1],b[5]-b[2])
    tol=0.12 if name.startswith(('panel','arm_','cam_')) else 0.25 if size>30 else 0.4
    v,f=sh.tessellate(tol,0.35 if size>30 else 0.6)
    v=np.array([p.toTuple() for p in v],np.float32); f=np.array(f,np.int32); out.append((name,d['i'],b,d['vol'],v,f)); n[name]+=len(f)
pickle.dump(out,open('/path/to/work/tess.pkl','wb'))
print(sum(n.values()),n.most_common(14))
c=sorted([o for o in out if o[0]=='chassis'],key=lambda o:-len(o[5]))
for o in c[:14]: print(o[1],[round(x) for x in o[2]],round(o[3]),len(o[5]))
