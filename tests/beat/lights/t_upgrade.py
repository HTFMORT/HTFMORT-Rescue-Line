# the robot's songs were examined by the older version: are they used until the new data is there, and does it stop during a run? t_upgrade.py <pi> <old pi> <wav>...
import sys, pathlib, shutil, time, json, tempfile; P,O=sys.argv[1:3]; import importlib.util
def mod(p,n): s=importlib.util.spec_from_file_location(n,p+"/beats.py"); m=importlib.util.module_from_spec(s); sys.modules[n]=m; s.loader.exec_module(m); return m
new,old=mod(P,"bnew"),mod(O,"bold"); import numpy as np
D=pathlib.Path(tempfile.mkdtemp(dir=".")); S=[]
for w in sys.argv[3:]: shutil.copy(w,D/pathlib.Path(w).name); S.append(D/pathlib.Path(w).name)
b=old.Beats(D); b.library(S,[]); t=time.time()
while b.missing(): time.sleep(.1)
print("old version: %d songs in %.1f s"%(len(S),time.time()-t)); K=[b.file_key(s) for s in S]; look={k:b.look(k,b.get(k)["meta"]) for k in K}; b.close()
run=[False]; n=new.Beats(D,lambda: not run[0]); n.library(S,[]); a={k:n.get(k) for k in K}
print("at once after the update: every song has its beats:",all(a.values()),"| hits so far:",[len(v["hits"]) for v in a.values()]); L=new.Dancer().lines(1,"k",a[K[0]],5.0,1,70); print("lines without the new field:",all(len(l.split())==2 for l in L if l[:2]=="FV"))
run[0]=True; time.sleep(1.5); m=len(n.missing()); time.sleep(4); print("during a run nothing is examined:",m==len(n.missing())); run[0]=False; t=time.time()
while n.missing() and time.time()-t<120: time.sleep(.1)
c={k:n.get(k) for k in K}; print("new version: done in %.1f s, hits"%(time.time()-t),[len(v["hits"]) for v in c.values()],"| failed:",n.bad)
print("same dance and colours:",all((c[k]["dance"],c[k]["palette"])==tuple(look[k]) for k in K),"| same beats:",all(np.array_equal(a[k]["beats"],c[k]["beats"]) for k in K)); n.close(); time.sleep(.3); shutil.rmtree(D,ignore_errors=True)
