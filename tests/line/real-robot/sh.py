import csv,sys
a,b,n=float(sys.argv[2]),float(sys.argv[3]),int(sys.argv[4]); k=0
for r in csv.DictReader(open(sys.argv[1])):
    if a<float(r['t'])<b:
        k+=1
        if k%n==0: print(r['t'],r['event'][:6],r['travel'],'hd',round((121.7-float(r['yaw'])+180)%360-180),r['l'],r['r'],'a',r['alpha'],'t',r['tx'],r['ty'],'e',r['entry_x'],r['solid'],'st',r['stem'],'x',r['exits'],'end',r['end'],r['bends'][:40],r['msg'][:40])
