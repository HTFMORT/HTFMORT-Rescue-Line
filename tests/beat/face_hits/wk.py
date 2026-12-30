import re,sys
S=[(int(m[1])/30,m[2].split(",")) for m in re.finditer(r"ST (\d+) \[([^\]]*)\]",open(sys.argv[1]).read())]; was=None; o=[]
for t,s in S:
    if s[1]!=was: o.append((t,int(s[1]))); was=s[1]
N="calm happy laugh content love stars focus brave angry sad worried surprised scared dizzy sleepy asleep bored smug curious effort whee money dead ouch green glad down".split()
print("falls asleep",sum(n==15 for _,n in o),"times;"," ".join("%.1f:%s"%(t,N[n]) for t,n in o if t>float(sys.argv[2]))[:700])
