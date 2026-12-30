"""way.py <csv>…: way driven as the program thinks and as it really was (simulator), each 5th second and the largest error per 300 mm"""
import csv,sys,glob
for g in sys.argv[1:]:
    for f in sorted(glob.glob(g)):
        R=[r for r in csv.DictReader(open(f,encoding='cp1252',errors='replace')) if r.get('true') not in ('',None) and r.get('travel') not in ('',None)]
        if len(R)<5: print(f,'-'); continue
        T=[float(r['travel']) for r in R]; W=[float(r['true']) for r in R]
        worst=0; j=0
        for i in range(len(R)):
            while W[i]-W[j]>300: j+=1
            if W[i]-W[j]>150: worst=max(worst,abs((T[i]-T[j])-(W[i]-W[j])))
        k=[r['slip'] for r in R if r.get('ev')]
        print(f"{f[-60:]:60s} think {T[-1]-T[0]:5.0f} true {W[-1]-W[0]:5.0f}  worst in 300 mm {worst:3.0f} mm  enc rows {len(k)}/{len(R)} k {k[-1] if k else '-'}")
