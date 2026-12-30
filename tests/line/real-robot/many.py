"""python many.py <pi> <n> <workers> <fields> [name:ENV=val;ENV=val ...]: every field n times in every situation"""
import subprocess,sys,os,json,concurrent.futures as cf,time
pi,n,w,fields=sys.argv[1:5]; sit=[(a.split(':',1)[0],dict(x.split('=',1) for x in a.split(':',1)[1].split(';') if x)) for a in sys.argv[5:]] or [('plain',{})]
O='{"move_min":0,"speed":%s,"look_mm":150}'
def one(a):
    (nm,env),f,i=a; env=dict(env); sp=env.pop('SPEED','15'); case=env.pop('CASE','real'); out=f'out/many/{os.path.basename(pi)}_{nm}_{i}'
    e=dict(os.environ,OVER=env.pop('OVER',O%sp)); e.setdefault('TLIM','75'); e.update(env)
    try: r=subprocess.run([sys.executable,'runf.py',pi,f,case,out],capture_output=True,text=True,timeout=200,env=e)
    except subprocess.TimeoutExpired: return nm,f,dict(state='CRASH',msg='hangs',max_off=0,mean=0,t=0,cpu=0,counts={},back=0)
    L=[x for x in r.stdout.splitlines() if x.startswith('{"field')]; return nm,f,(json.loads(L[-1]) if L else dict(state='CRASH',msg=r.stderr[-200:],max_off=0,mean=0,t=0,cpu=0,counts={},back=0))
jobs=[(s,f,i) for s in sit for f in fields.split(',') for i in range(int(n))]
R={}; T={}
with cf.ThreadPoolExecutor(int(w)) as ex:
    for nm,f,d in ex.map(one,jobs): R.setdefault((nm,f),[]).append(d)
for (nm,f),v in R.items():
    ok=sum(d['state']=='finished' for d in v); T.setdefault(nm,[0,0,0,0]); q=T[nm]; q[0]+=ok; q[1]+=len(v); q[2]+=sum(d['counts'].get('lost') or 0 for d in v); q[3]+=sum((d.get('back') or 0)>120 for d in v)
    print(f"{os.path.basename(pi):6} {nm:10} {f:13} ok {ok}/{len(v)} max {[d['max_off'] for d in v]} t {[round(d['t']) for d in v]} lost {[d['counts'].get('lost') for d in v]} back {[d.get('back') for d in v]} cpu {max(d['cpu'] for d in v)}",[f"{i}:{d['msg'][:32]}" for i,d in enumerate(v) if d['state']!='finished'],flush=True)
for nm,q in T.items(): print(f"== {os.path.basename(pi)} {nm}: finished {q[0]}/{q[1]}, lost {q[2]}x, drove back along its own way in {q[3]} runs")
