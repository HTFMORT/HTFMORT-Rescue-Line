import csv,sys
for t in sys.argv[2:]:
    print('=====',t); hold=0; last=''
    R=list(csv.DictReader(open(f'{sys.argv[1]}/{t}/run.csv',encoding='utf-8',errors='replace')))
    for r in R:
        if r['event'] in ('follow','hold','corner','','search') and r['msg'][:12]==last: continue
        if r['event'] in ('follow','hold','','search') and not r['msg']: last=''; continue
        last=r['msg'][:12]; print(r['t'],r['event'],r['state'],'tr',r['travel'],'yaw',r['yaw'],r['l']+'/'+r['r'],'|',r['msg'][:150])
    print('end',R[-1]['t'],R[-1]['state'],R[-1]['travel'],'vb',R[0]['vb'],R[-1]['vb'])
