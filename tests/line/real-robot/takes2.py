"""As takes.py, with the way driven since the last turned bend and the side of that bend."""
import csv,glob
W=lambda a:(a+180)%360-180
def go(dirs,f):
    for d in dirs:
        A=list(csv.DictReader(open(f(d),encoding='utf-8',errors='replace'))); last=None; i=0
        k=[c for c in A[0] if c in('travel','trav','way')]; k=k[0] if k else list(A[0])[3]
        while i<len(A):
            r=A[i]
            if r['event']=='turned':
                q=[z for z in A[:i] if z['event']=='turn']
                last=(float(r[k] or 0),W(float(r['yaw'])-float(q[-1]['yaw'])) if q else 0)
            if r['event']=='corner' and 'sharp bend' in (r['msg'] or ''):
                j=i
                while j+1<len(A) and A[j+1]['event'] not in('follow','search','gap','turn','lost','obs','marker'): j+=1
                C=[z for z in A[i:j+1] if z['event']=='corner' and z['yaw']]; n=A[j+1] if j+1<len(A) else C[-1]
                if len(C)>2:
                    t=W(float(C[-1]['yaw'])-float(C[0]['yaw'])); s=-1 if t>0 else 1; x=next((z['entry_x'] for z in (C[-1:]+A[j+1:j+3]) if z['entry_x']),None)
                    tr=float(C[0][k] or 0)
                    if last and 0<=tr-last[0]<300 and abs(last[1])>20:
                        print(f"{d[-14:]} {float(C[0]['t']):6.1f} {tr-last[0]:4.0f} mm after a {'R' if last[1]<0 else 'L'}{abs(last[1]):.0f} bend: turned {'R' if s>0 else 'L'}{abs(t):.0f} x*side {None if x is None else round(float(x)*s)} ex {C[-1]['exits'] or n['exits']}")
                i=j
            i+=1
go(sorted(glob.glob('rl[4567]/*')),lambda d:d+'/run.csv')
