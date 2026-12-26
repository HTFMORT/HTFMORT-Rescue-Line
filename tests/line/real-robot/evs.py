import csv,sys
for r in csv.DictReader(open(sys.argv[1])):
    if float(r['t'])>float(sys.argv[2]): break
    if r['event'] not in('follow','hold','corner'): print(r['t'],r['event'],r['travel'],'hd',round((121.7-float(r['yaw'])+180)%360-180) if r['yaw'] else '',r['deg'],r['msg'][:130])
