import random,sys; r=random.Random(int(sys.argv[1])); o=[]; NUM=["-1","0","99999999999","-99999","2147483647","2","1e9","x","","100"]
for i,l in enumerate(open("a40.txt")):
    t,q=l.rstrip("\n").split(" ",1); k=r.random()
    if q[0]=="F" and k<.3:
        w=q.split(" "); w[r.randrange(1,len(w))]=r.choice(NUM); q=" ".join(w)
    elif q[0]=="F" and k<.36: q=q[:r.randrange(2,len(q)+1)]
    elif q[0]=="F" and k<.4: q=q[:3]+"".join(chr(r.randrange(33,127)) for _ in range(r.randrange(1,40)))
    if k>.985: q=r.choice(["FM -1","FX rage 900 b","FG 40 50 90","FA bench","FC run","FC idle","FM 3 3fe6d4 ff6fa8 75 50 2 1 40"])
    o.append(t+" "+q)
o.append("%d FM -1"%(int(t)+100)); o.append("%d FC idle"%(int(t)+4000)); open("dmg.txt","w").write("\n".join(o)+"\n")
