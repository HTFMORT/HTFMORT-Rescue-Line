import re,sys
def rd(f):
    R={}
    for l in open(f,encoding='utf-8',errors='replace'):
        m=re.match(r'(\S+)\s+(\S+)\s+(\S+)\s+t (\S+) off max (\S+) p95 (\S+) mean (\S+) goal (\S+) hits (\S+) (\{.*?\}) (.*)',l)
        if m: R[(m[1],m[2])]=(m[3],float(m[4]),int(m[5]),float(m[7]),int(m[8]),int(m[9]),eval(m[10]),m[11][:36])
    return R
a,b=rd(sys.argv[1]),rd(sys.argv[2])
for k in a:
    if k not in b: print(k,'-'); continue
    x,y=a[k],b[k]; w=''
    if x[0]=='finished'!=y[0]: w='WORSE'
    elif y[2]>x[2]+15 or y[3]>x[3]+8: w='worse?'
    elif y[0]=='finished'!=x[0]: w='FIXED'
    elif y[2]<x[2]-15: w='better'
    print(f"{k[0]:4} {k[1]:14} {x[0]:9} max {x[2]:3} mean {x[3]:5} g {x[4]:4} lost {x[6]['lost']} h {x[5]:4} | {y[0]:9} t {y[1]:5} max {y[2]:3} mean {y[3]:5} g {y[4]:4} lost {y[6]['lost']} h {y[5]:4} {w}", '' if y[0]=='finished' else y[7])
