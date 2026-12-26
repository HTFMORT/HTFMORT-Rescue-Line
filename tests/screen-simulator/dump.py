import sys, asyncio, time, os
sys.path.insert(0,'/path/to/repo/pi'); os.chdir('/path/to/repo/pi')
import server
out=open('/tmp/sim/lines.txt','w'); T0=time.time(); n={}
def line(self,t):
    k=t.split()[0]; n[k]=n.get(k,0)+1; out.write(t+'\n'); out.flush()
server.SimLink.send_line=line
def prev(self,jpg,chunk=900):
    import base64; self.v=PP.screen_view; self.f=(getattr(self,'f',0)+1)%1000; P=[jpg[i:i+chunk] for i in range(0,len(jpg),chunk)]
    open('/tmp/sim/last_%s.jpg'%('map' if self.v=='line' else 'cam'),'wb').write(jpg)
    for i,p in enumerate(P): out.write(f"IMG {self.f} {i} {len(P)} {len(jpg)} {base64.b64encode(p).decode()}\n")
server.SimLink.send_preview=prev
P=server.Panel; orig=P.net_status
async def drive(self):
    asyncio.ensure_future(orig(self)); await asyncio.sleep(3)
    await self.handle_op_test()
async def go(self):
    global PP; PP=self
    self.on_robot_event({"ui":"cam","on":1,"view":"line"}); t=time.time(); started=False
    self.world.reset('f_cross_L')
    while time.time()-t<14:
        self.on_robot_event({"ui":"cam","on":1,"view":"line" if time.time()-t<9.5 else "balls"})
        if not started and time.time()-t>2.5:
            started=True; await self.link.request("ARM 1"); self.on_robot_event({"ui":"run"})
        if time.time()-t>9.5 and self.liner.active(): self.on_robot_event({"ui":"run"})
        await asyncio.sleep(1)
    print(n, 'preview flag after:',self.liner.preview); out.close(); os._exit(0)
P.net_status=drive; P.handle_op_test=go
sys.argv=['server.py','--sim','--http','8098','--config','/tmp/ui_cfg2.json']; server.main()
