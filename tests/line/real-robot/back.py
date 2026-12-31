import csv,sys,glob,os
n=0;tot=0
for f in sorted(glob.glob('rl6/*/run.csv')+glob.glob('rl7/*/run.csv')):
    R=[r for r in csv.DictReader(open(f,encoding='utf-8',errors='replace'))]
    P=[(float(r['t']),float(r['travel'] or 0),float(r['l'] or 0),float(r['r'] or 0),int((r['enc'] or '0').split('/')[0] or 0),r['state'],float(r['yaw'] or 0),r['event']) for r in R]
    out=[]; hi=None; last=-9
    for i,p in enumerate(P):
        if p[2]<0 or p[3]<0 or p[2]+p[3]==0: hi=None; continue
        if hi is None or p[1]>=hi[1]: hi=p; continue
        if hi[1]-p[1]>=12 and p[0]-last>1:
            # total drop and encoder way in the following 0.3 s
            j=i
            while j+1<len(P) and P[j+1][0]-p[0]<0.35 and min(P[j+1][2:4])>=0: j+=1
            low=min(P[i:j+1],key=lambda q:q[1])
            tu=next((q for q in reversed(P[:i]) if q[7]=='turned'),None)
            out.append((round(p[0],1),round(hi[1]-low[1]),'enc mm %.0f'%(abs(low[4]-hi[4])*.0859),p[5],'%.1f s after turn'%(p[0]-tu[0]) if tu else '-', 'below start %.0f'%(tu[1]-low[1]) if tu and p[0]-tu[0]<1 else ''))
            last=p[0]
    tn=sum(q[7]=='turned' for q in P); print(f,'turns',tn,'drops',len(out)); [print('    ',*o) for o in out]
