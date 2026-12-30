import re,sys
def rd(*F):
    R={}
    for f in F:
        for l in open(f,encoding='utf-8'):
            m=re.match(r"(\S+)\s+(\S+)\s+(\S+)\s+ok (\d+)/(\d+) max \[(.*?)\] t \[(.*?)\] lost \[(.*?)\] back \[(.*?)\] cpu (\S+) (.*)",l)
            if m: R[(m[2],m[3])]=(int(m[4]),m[6],m[7],m[8],m[9],m[10],m[11])
    return R
A,B=rd(*sys.argv[1].split(',')),rd(*sys.argv[2].split(','))
for k,b in B.items():
    a=A.get(k)
    if a is None:
        if b[0]<1 or b[3] not in('0','None') or float(b[4])>120: print(k,'(no old run)',b)
        continue
    d=float(b[1])-float(a[1])
    if a[0]!=b[0] or abs(d)>25 or a[3]!=b[3] or a[4]!=b[4] and max(float(a[4]),float(b[4]))>60: print(k, 'ok',a[0],b[0],'max',a[1],b[1],'t',a[2],b[2],'lost',a[3],b[3],'back',a[4],b[4],'WORSE' if b[0]<a[0] else 'better' if b[0]>a[0] else '',b[6][:80])
