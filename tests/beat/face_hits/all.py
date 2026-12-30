import subprocess,sys,glob,os,re; sys.path.insert(0,"../pi"); import beats,numpy as np
bad=0
for z in sorted(glob.glob("../../v5/songs/*_3.npz")):
    n=os.path.basename(z)[:-6]; d=beats.load(z); s=beats.scores(d["meta"]); dn=max(range(10),key=lambda i:s[beats.DANCES[i]]); H=d["hits"]; dr=[float(t) for t,p in H if p==100]; a=max(1,(dr[0] if dr else float(H[len(H)//2][0]) if len(H) else 40)-10); a=min(a,d["meta"]["len"]-41)
    subprocess.run([sys.executable,"song.py",z,str(a),"40",str(dn),str(d["meta"]["seed"]%12),"a.txt",n],check=True)
    out=subprocess.run(["./fsim_new.exe","a.raw","script","a.txt"],capture_output=True,text=True,env={**os.environ,"CHECK":"1","BYTES":"1"}).stdout
    left=[l for l in out.splitlines() if "eft" in l or "DIFF" in l or "FAIL" in l]; by=np.array([int(l.split()[2])/1024 for l in out.splitlines() if l.startswith("BY")][10:])
    f=subprocess.run([sys.executable,"flash.py","a.raw"],capture_output=True,text=True).stdout.strip(); m=re.search(r"whole (\d+) quarter (\d+)",f); w=int(m[1]),int(m[2]); bad+=max(w)>3
    nh=sum(a<t<a+40 for t,_ in H); nd=sum(a<t<a+40 for t in dr)
    print(f"{n:9s} dance {beats.DANCES[dn]:9s} from {a:5.0f} s, hits {nh:3d}, drops {nd}, KB/picture {by.mean():.0f} (95 % {np.percentile(by,95):.0f}) | {f[6:]} {'TOO MANY' if max(w)>3 else ''} | {out.strip().splitlines()[-1][:60]} {left[:2]}",flush=True)
os.remove("a.raw"); print("too many flashes in",bad)
