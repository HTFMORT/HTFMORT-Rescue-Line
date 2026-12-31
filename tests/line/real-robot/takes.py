"""Every "sharp bend: turning" on the real robot: how far it had turned and where the line lay when it took it.  python takes.py rl4/run ..."""
import csv,sys,glob
W=lambda a:(a+180)%360-180
for d in sys.argv[1:]:
    try: A=list(csv.DictReader(open(d+'/run.csv',encoding='utf-8',errors='replace')))
    except Exception: continue
    i=0
    while i<len(A):
        if A[i]['event']=='corner' and 'sharp bend' in (A[i]['msg'] or ''):
            j=i
            while j+1<len(A) and (A[j+1]['event']=='corner' or A[j+1]['event'] not in('follow','search','gap','turn','lost','obs','marker')): j+=1
            C=[r for r in A[i:j+1] if r['event']=='corner' and r['yaw']]
            if len(C)>2:
                l=C[-1]; t=W(float(l['yaw'])-float(C[0]['yaw'])); s=-1 if t>0 else 1
                n=A[j+1:j+26]; ev=[r['event'] for r in A[j+1:j+80]]
                x=l['entry_x']; xs=round(float(x)*s) if x else None
                print(f"{d} {float(C[0]['t']):6.1f} turned {'R' if s>0 else 'L'}{abs(t):4.0f} x*side {xs} ex {l['exits']} end {l['end']} next {n[0]['event'] if n else '-'} later {'search' if 'search' in ev else 'gap' if 'gap' in ev else 'ok'}")
            i=j
        i+=1
