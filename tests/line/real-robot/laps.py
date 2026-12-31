import csv
for D,r in [('rl6','235328'),('rl6','235550'),('rl7','210533'),('rl7','211128'),('rl7','215628'),('rl7','223135')]:
    R=[q for q in csv.DictReader(open(f'{D}/{r}/run.csv',encoding='utf-8',errors='replace'))]
    a=None
    for q in R:
        if not q['enc']: continue
        e=-int(q['enc'].split('/')[0]); t=float(q['t']); tr=float(q['travel'])
        if q['event']=='turned' and q['deg'] and abs(float(q['deg']))>150: a=(e,tr,t); 
        if q['event']=='turned' and q['deg'] and 80<abs(float(q['deg']))<110 : b=(e,tr,t); a2=b
        if q['event']=='corner_plan' and a: print(r,'%.1f'%a[2],'dead end -> plan',q['msg'][:45].encode('ascii','replace').decode(),'counts',e-a[0],'travel %.0f'%(tr-a[1]),'mm/count %.4f'%((tr-a[1])/(e-a[0])),q['slip']); a=None
        if q['event']=='marker' and 'dead end' in q['msg'] and 'b' in dir() and b: print(r,'%.1f'%b[2],'  90 turn -> dead end','counts',e-b[0],'travel %.0f'%(tr-b[1]),'mm/count %.4f'%((tr-b[1])/(e-b[0])),q['slip']); b=None
