# stuck uphill: only the uphill power goes up; on the flat: move_min as before
import sys,asyncio,types
sys.path.insert(0,sys.argv[1]); import line
async def go(tilt,mm=0,gap=0):
    clock=[1000.0]; line.time=types.SimpleNamespace(time=lambda:clock[0])
    sent=[]
    class L:
        async def request(self,cmd,retries=0): sent.append(cmd); return True,{}
    r=line.LineRunner.__new__(line.LineRunner); cfg=dict(line.DEFAULTS); cfg['move_min']=mm; saves=[]
    r.p=types.SimpleNamespace(link=L(),cfg={"line":cfg},save_config=lambda:saves.append(1),last_tel={},vision=None)
    r.counts={}; r.last_cmd=(11,11); r.msg=''; r._tilt=lambda tel=None:tilt; r._odo=lambda:None; r._tr=lambda e,**k:print('  ',e,k['msg']); r._snap=lambda t:None; r.state='follow'
    for _ in range(9):
        clock[0]+=1.2+gap
        try: await r._unstall()
        except line.Abort as e: print('   gives up:',e); break
        r.last_cmd=(int(cfg['ramp_up_speed']),)*2 if tilt>9 else r.last_cmd
    print('tilt',tilt,'uphill',cfg['ramp_up_speed'],'move_min',cfg['move_min'],'saved',len(saves),sent[:2])
asyncio.run(go(18.0)); asyncio.run(go(1.0))
print('user set 60'); asyncio.run(go(1.0,60)); print('false alarms 10 s apart'); asyncio.run(go(1.0,45,10))
