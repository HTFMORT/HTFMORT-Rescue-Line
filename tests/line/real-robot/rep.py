"""python rep.py <pi> <case> <fields> <n> <workers> [OVER json ...]: every field n times, one line per field: finished, worst off, mean of mean"""
import subprocess,sys,os,json,concurrent.futures as cf
pi,case,fields,n,w=sys.argv[1:6]; overs=sys.argv[6:] or ['{}']
def one(a):
    o,f,i=a; tag=''.join(c for c in o if c.isalnum()); out=f'out/rep/{os.path.basename(pi)}_{tag}_{i}'
    r=subprocess.run([sys.executable,'runf.py',pi,f,case,out],capture_output=True,text=True,timeout=200,env=dict(os.environ,OVER=o))
    L=[x for x in r.stdout.splitlines() if x.startswith('{"field')]; return o,f,(json.loads(L[-1]) if L else dict(state='CRASH',msg=r.stderr[-200:],max_off=0,mean=0,t=0,cpu=0,counts={}))
jobs=[(o,f,i) for o in overs for f in fields.split(',') for i in range(int(n))]
R={}
with cf.ThreadPoolExecutor(int(w)) as ex:
    for o,f,d in ex.map(one,jobs): R.setdefault((o,f),[]).append(d)
for (o,f),v in R.items():
    print(f"{pi:4} {case:4} {o:44} {f:14} ok {sum(d['state']=='finished' for d in v)}/{len(v)} max {[d['max_off'] for d in v]} mean {[round(d['mean']) for d in v]} t {[round(d['t']) for d in v]} lost {[d['counts'].get('lost') for d in v]} touch {[d.get('touch') for d in v]} cpu {max(d['cpu'] for d in v)}",[d['msg'][:40] for d in v if d['state']!='finished'])
