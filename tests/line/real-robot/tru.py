import csv,sys
R=[r for r in csv.DictReader(open(sys.argv[1])) if r['travel']]
n=max(1,len(R)//int(sys.argv[2]) if len(sys.argv)>2 else 12)
for r in R[::n]: print(r['t'],r['event'],'think',r['travel'],'true',r['true'],'slip',r['slip'],'boost',r['boost'],'l/r',r['l'],r['r'],'yaw',r['yaw'])
