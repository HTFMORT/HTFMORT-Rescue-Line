import sys; sys.path.insert(0,sys.argv[1]); import line,types
def run(ds,w,n,v=160,dt=.06):
    r=line.LineRunner.__new__(line.LineRunner); r.p=types.SimpleNamespace(cfg={'line':dict(line.DEFAULTS)},last_tel={}); r.obst_h=[];r.obst_n=0;r.prev_alpha=0;r.hist=[];r.trace=[];r.t0=0;r.state='';r.travel=0;r.last_cmd=(0,0);r.msg=''
    for i,d in enumerate(ds):
        t=i*dt; r.travel=v*t; r.hist.append((t-.07,v*t))
        if d is None: ob=None
        else: ob=dict(d=d,kind='obstacle',width=w,n=n,line_in=True,why='')
        if r._obstacle_check(dict(t=t,obstacle=ob)): return f'goes round at picture {i+1}'
    return 'ignored'
print('noise that stays put (video 1):',run([47]*30,36,12))
print('noise, jumping 41-60:',run([41,60,44,None,52,43,58,None,47,45,41,60],30,15))
print('noise, 2 pictures:',run([47,47,None,None],36,12))
print('thin real thing, 40 mm wide:',run([110-9.6*i for i in range(12)],40,60))
print('real box, 100 mm wide:',run([110-9.6*i for i in range(12)],100,400))
