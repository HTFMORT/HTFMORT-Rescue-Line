# lines of a song for the face simulator. song.py <npz> <from s> <seconds> <dance> <palette> <out> [title]
import sys; sys.path.insert(0,"../pi"); import beats
z,a,n,dn,pl,out=sys.argv[1:7]; a,n=float(a),float(n); d=beats.load(z); d["dance"],d["palette"]=int(dn),int(pl); D=beats.Dancer(); L=["0 SONG "+(sys.argv[7] if len(sys.argv)>7 else "My song")]; t=0
while t<n:
    L+= [f"{round(t*1000)+200} {l}" for l in D.lines(1+t,"k",d,a+t,1)]; t+=.052
open(out,"w").write("\n".join(L)+"\n")
