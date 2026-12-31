import re,sys
def rd(f):
    D={}
    for l in open(f,encoding='utf-8',errors='replace'):
        m=re.match(r'\S+\s+\S+\s+(f_\w+)\s+ok (\d+)/(\d+) max (\[.*?\]) t (\[.*?\]) lost (\[.*?\]) back (\[.*?\]) cpu \S+ (.*)',l)
        if m: D[m[1]]=(int(m[2]),int(m[3]),eval(m[4]),eval(m[5]),eval(m[6]),m[8])
    return D
for a,b in zip(sys.argv[1::2],sys.argv[2::2]):
    A,B=rd(a),rd(b); print('##',a,b,len(A),len(B),'finished',sum(x[0] for x in A.values()),sum(x[0] for x in B.values()),'lost',sum(sum(x[4]) for x in A.values()),sum(sum(x[4]) for x in B.values()))
    for f in A:
        x,y=A[f],B[f]; ma,mb=max(x[2]),max(y[2])
        if x[0]!=y[0] or abs(ma-mb)>30 or abs(sum(x[3])-sum(y[3]))>5*x[1] or x[1]>5: print(f"  {f:13} old {x[0]}/{x[1]} off {x[2]} t{x[3]} lost {sum(x[4])}\n                new {y[0]}/{y[1]} off {y[2]} t{y[3]} lost {sum(y[4])} {y[5] if y[0]<y[1] else ''}"[:520])
