import csv,sys
p=''
for r in csv.DictReader(open(sys.argv[1])):
    if r['event'] in ('follow','hold','stem','enc_half','turn','encoders','cal') or float(r['t'])>float(sys.argv[2]) or float(r['t'])<float(sys.argv[3] if len(sys.argv)>3 else 0): continue
    if r['event']=='corner' and 'turning to' in r['msg'] and p=='corner': continue
    p=r['event']; print(*[r[k] for k in ('t','event','travel','yaw','entry_x','solid','exits','stem','end','msg')],sep=' | ')
