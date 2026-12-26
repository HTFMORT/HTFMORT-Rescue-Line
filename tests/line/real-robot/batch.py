"""python batch.py <pi folder> <out> <cases> [fields] [workers]"""
import subprocess, sys, os, concurrent.futures as cf, json
pi, out, cases = sys.argv[1], sys.argv[2], sys.argv[3].split(",")
sys.path.insert(0, pi)
import simfield
F = sys.argv[4].split(",") if len(sys.argv) > 4 and sys.argv[4] else simfield.COURSES
n = int(sys.argv[5]) if len(sys.argv) > 5 else 7
def one(a):
    f, c = a
    r = subprocess.run([sys.executable, "runf.py", pi, f, c, out], capture_output=True, text=True, timeout=200)
    L = [x for x in r.stdout.splitlines() if x.startswith("{")]
    return L[-1] if L else json.dumps(dict(field=f, case=c, state="CRASH", msg=r.stderr[-300:]))
with cf.ThreadPoolExecutor(n) as ex:
    for l in ex.map(one, [(f, c) for c in cases for f in F]):
        d = json.loads(l); print(f"{d['case']:5}{d['field']:14}{d['state']:10} t {d.get('t')} off max {d.get('max_off')} p95 {d.get('p95')} mean {d.get('mean')} goal {d.get('goal_d')} hits {d.get('hits')} {d.get('counts')} {d['msg'][:60]} cpu {d.get('cpu')}", flush=True)
