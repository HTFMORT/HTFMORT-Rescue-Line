import csv,glob,math,sys
for f in sorted(glob.glob(sys.argv[1])):
    R=list(csv.DictReader(open(f))); 
    for i,r in enumerate(R):
        if r['event']=='follow' and r['tx'] and math.hypot(float(r['tx']),float(r['ty']))<95:
            print(f,r['t'],r['travel']); [print('  ',q['t'],q['event'],q['tx'],q['ty'],q['entry_x'],q['exits'],q['msg'][:200]) for q in R[max(0,i-26):i+1:3]+R[i-1:i+1]]; break
