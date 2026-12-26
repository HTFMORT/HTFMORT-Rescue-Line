import re,urllib.request,os,json,sys
B='http://192.168.1.50:8080'; since=sys.argv[1]; D=sys.argv[2]
g=lambda u:urllib.request.urlopen(B+u,timeout=60).read()
s=g('/logs').decode()
for n in sorted(set(re.findall(r'/logs/line_(\d{8}_\d{6})\.csv',s))):
    if n<=since: continue
    t=n[9:]; os.makedirs(f'{D}/{t}',exist_ok=True); open(f'{D}/{t}/run.csv','wb').write(g(f'/logs/line_{n}.csv'))
    for f in ('settings.json','rec.mjpg'):
        try: b=g(f'/logs/line_{n}/{f}'); open(f'{D}/{t}/{f}','wb').write(b)
        except Exception as e: print(t,f,e); b=b''
    c=json.load(open(f'{D}/{t}/settings.json')) if os.path.exists(f'{D}/{t}/settings.json') else {}
    print(t,os.path.getsize(f'{D}/{t}/run.csv')//1024,'KB rec',len(b)//1000000,'MB',{k:c.get(k) for k in ('move_min','move_min_top','cross_offset_mm','speed','speed_mm_s','near_mm','evac','green_h','ramp_up_speed','turn_pct')})
