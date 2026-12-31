import csv,glob,statistics as S,math
for f in sorted(glob.glob('rl6/*/run.csv')+glob.glob('rl7/*/run.csv')):
    R=[r for r in csv.DictReader(open(f,encoding='utf-8',errors='replace'))]
    q=[];q2=[]
    P=[(float(r['t']),float(r['travel'] or 0),float(r['l'] or 0),float(r['r'] or 0),int((r['enc'] or '0').split('/')[0] or 0),float(r['yaw'] or 0),float(r['slip'] or 1),r['event']) for r in R if r['enc']]
    i=0;tu=-9
    for i in range(len(P)):
        if P[i][7]=='turned': tu=P[i][0]
        j=i
        while j+1<len(P) and P[j+1][0]-P[i][0]<0.8: j+=1
        W=P[i:j+1]
        if P[j][0]-P[i][0]<.6 or min(min(w[2:4]) for w in W)<=0 or max(w[5] for w in W)-min(w[5] for w in W)>2.0: continue
        e=(P[i][4]-P[j][4])*.0859; 
        if e<40: continue
        e-= .096*0+ 96*math.radians(P[j][5]-P[i][5])
        (q2 if P[i][0]-tu<1 else q).append((P[j][1]-P[i][1])/e)
    m=lambda a:'%.2f (%.2f..%.2f) n%d'%(S.median(a),sorted(a)[len(a)//10],sorted(a)[-1-len(a)//10],len(a)) if len(a)>4 else '-'
    print(f[:10],'later',m(q),'| first second after a turn',m(q2),'| enc_k end',P[-1][6] if P else '')
