# real speed against track power, from the logs: how fast crossings, red strips and bends come closer
import csv,glob,re,collections,statistics as st
re_=lambda c:0 if abs(c)<.5 else 40+abs(c)*.6
P=[]
for f in sorted(glob.glob('rl/*.csv')+glob.glob('rl2/*.csv')):
    R=[r for r in csv.DictReader(open(f,encoding='utf-8',errors='replace')) if r['event'] in('follow','hold')]
    def feat(r):
        o={}
        if r.get('red'): o['red']=float(r['red'])
        m=re.findall(r'([LR])b(\d+)',r.get('markers') or '')
        for s,y in m[:1]: o['mk'+s]=float(y)
        m=re.match(r'([+-]\d+)@(-?\d+),(\d+)',r.get('bends') or '')
        if m and abs(int(m[2]))<40: o['bend'+m[1][0]]=float(m[3])
        return o
    i=0
    while i<len(R):
        a=R[i]; ta=float(a['t']); fa=feat(a); best=None
        for k in fa:
            seq=[(ta,fa[k])]; pw=[]; j=i+1
            while j<len(R) and float(R[j]['t'])-ta<0.7:
                r=R[j]; fr=feat(r)
                try:
                    if abs(float(r['yaw'])-float(a['yaw']))>3: break
                    l,q=re_(float(r['l'])),re_(float(r['r']))
                except ValueError: break
                if min(float(r['l']),float(r['r']))<=0 or abs(l-q)>12: break
                pw.append((l+q)/2)
                if k in fr and -5<seq[-1][1]-fr[k]<30: seq.append((float(r['t']),fr[k]))
                j+=1
            if len(seq)>=6 and seq[-1][0]-ta>=.4 and max(pw)-min(pw)<8:
                n=len(seq); mt=sum(t for t,_ in seq)/n; my=sum(y for _,y in seq)/n
                v=-sum((t-mt)*(y-my) for t,y in seq)/sum((t-mt)**2 for t,_ in seq)
                best=(st.mean(pw),v,k,f[-10:-4],ta,j)
        if best: P.append(best); i=best[5]
        else: i+=1
B=collections.defaultdict(list)
for p in P: B[int(p[0]//4*4)].append(p[1])
for k in sorted(B): print(f'{k}-{k+4} % real: n {len(B[k])}  mm/s median {st.median(B[k]):.0f}  all {[round(x) for x in sorted(B[k])]}')
