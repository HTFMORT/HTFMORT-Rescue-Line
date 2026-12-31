"""Near misses in recorded runs: turning left and right on the same place, long stretches without a line, long stops."""
import csv,sys,os
def F(x):
    try: return float(x)
    except: return None
for spec in sys.argv[1:]:
    D,r=spec.split('/'); R=list(csv.DictReader(open(f'{D}/{r}/run.csv',encoding='utf-8',errors='replace')))
    for q in R: q['t']=F(q['t']); q['mm']=F(q['travel']) or 0; q['L']=F(q['l']) or 0; q['Rr']=F(q['r']) or 0; q['y']=F(q['yaw'])
    print('==',spec,'%.0fs %.1fm'%(R[-1]['t'],R[-1]['mm']/1000)); out=[]
    # flips of on-the-spot turning
    fl=[]; last=0
    for q in R:
        s=0
        if q['L']*q['Rr']<0 and min(abs(q['L']),abs(q['Rr']))>=20: s=1 if q['L']>0 else -1
        if s and last and s!=last: fl.append((q['t'],q['mm']))
        if s: last=s
    i=0
    while i<len(fl):
        j=i
        while j+1<len(fl) and fl[j+1][0]-fl[j][0]<1.5: j+=1
        if j-i>=2: out.append((fl[i][0],f"dither {j-i+1} flips until {fl[j][0]:.1f}, {fl[j][1]-fl[i][1]:.0f} mm"))
        i=j+1
    # no line
    st=None
    for q in R+[None]:
        no=q is not None and q['state']=='follow' and not q['tx'] and not q['solid'] and q['event'] in('follow','hold','corner','search','')
        if no and st is None: st=q
        if not no and st is not None:
            e=q or R[-1]
            if e['mm']-st['mm']>60 or e['t']-st['t']>1.2: out.append((st['t'],f"no line {e['t']-st['t']:.1f}s {e['mm']-st['mm']:.0f} mm yaw {st['y']}->{e['y']} then {e['event']}/{e['state']} target={e['tx']},{e['ty']}"))
            st=None
    # stand still
    st=R[0]
    for q in R:
        if abs(q['mm']-st['mm'])>12 or abs((q['y'] or 0)-(st['y'] or 0))>6:
            if q['t']-st['t']>1.5: out.append((st['t'],f"stands {q['t']-st['t']:.1f}s {st['state']} {st['event']} {st['msg'][:50]}"))
            st=q
    for q in R:
        if q['event'] in('corner_plan','marker','look','back','found','own_way','goal','unstick','stall','gap','turned','zigzag') or 'sharp' in (q['msg'] or ''):
            m=f"   {q['event']}|{q['state']} yaw {q['y']} {q['deg']} {q['res']} {q['msg'][:110]}"
            if not out or not (out[-1][1][:25]==m[:25] and q['t']-out[-1][0]<1.0) : out.append((q['t'],m))
    out.sort(key=lambda a:a[0]); lt=''
    for t,m in out:
        if 'sharp' in m and lt=='s': continue
        lt='s' if 'sharp' in m else ''
        print(f"{t:7.1f} {m}")
