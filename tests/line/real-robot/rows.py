import csv,sys
f,a,b=sys.argv[1],float(sys.argv[2]),float(sys.argv[3]); last=None
for r in csv.DictReader(open(f,encoding='cp1252')):
    t=float(r['t'])
    if a<=t<=b:
        hd=(121.7-float(r['yaw'])+180)%360-180 if r['yaw'] else None
        print(f"{t:6.2f} {r['state'][:6]:6} {r['event'][:6]:6} tr {r['travel']:>5} hd {hd:6.1f} l/r {r['l']:>3}/{r['r']:<3} a {r['alpha']:>5} t {r['tx']},{r['ty']} ent {r['entry_x']} sol {r['solid']} ex {r['exits']} st {r['stem']} end {r['end']} b {r['bends']} {r['msg'][:70]}")
