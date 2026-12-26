import csv,sys,glob
for f in sorted(glob.glob(sys.argv[1]+'/**/*_real.csv',recursive=True)):
    R=[r for r in csv.DictReader(open(f)) if r['travel']]
    T=[r for r in R if r['event'] in('turn',)][:4]
    print(f.split('/')[-1].split('\\')[-1][:-9],'turns think/true',[(r['travel'],r['true']) for r in T],'end',R[-1]['travel'],R[-1]['true'])
