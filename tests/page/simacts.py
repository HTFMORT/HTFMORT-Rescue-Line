def edit(p,pairs):
    s=open(p,encoding='utf-8').read()
    for a,b in pairs:
        assert s.count(a)==1,(p,s.count(a),a[:140]); s=s.replace(a,b)
    open(p,'w',encoding='utf-8').write(s)
edit('/path/to/repo/pi/server.py',[
('''        self.gaze = (0.0, 0.0)
        self.turn = None
        asyncio.get_running_loop()''','''        self.gaze = (0.0, 0.0)
        self.act = (0.0, [], [])       # "FA bench": start, [ms, fc, gy] and [ms, event], recorded with the firmware's own face (SIM_ACTS = a json file)
        self.acts = json.loads(pathlib.Path(os.environ["SIM_ACTS"]).read_text()) if os.environ.get("SIM_ACTS") else {}
        self.turn = None
        asyncio.get_running_loop()'''),
('''            "scr": 4, "pty": 0, "fc": self._face(),''','''            "scr": 5, "pty": 0, "fc": self._face(), "gy": self._act()[2],'''),
('''    def _face(self):
        """Like Face::state() in the firmware: look, pupils, mouth, sunglasses, colour."""
        now = time.time()
''','''    def _act(self):
        """The little show that is on: [ms, fc, gy] of this moment."""
        t0, rec, evt = self.act
        ms = (time.time() - t0) * 1000
        while evt and evt[0][0] <= ms:
            self.on_push({"type": "evt", "data": evt.pop(0)[1]})
        return next((r for r in reversed(rec) if r[0] <= ms), [0, None, [0]]) if rec and ms < rec[-1][0] + 100 else [0, None, [0]]

    def _face(self):
        """Like Face::state() in the firmware: look, pupils, mouth, sunglasses, colour."""
        now = time.time()
        if self._act()[1]:
            return self._act()[1]
'''),
('''            elif w[0] == "FG":
                self.gaze =''','''            elif w[0] == "FA" and w[1] in self.acts:
                a = self.acts[w[1]]
                self.act = (time.time(), a["rec"], [list(e) for e in a["evt"]])
            elif w[0] == "FG":
                self.gaze ='''),
])
# record the acts with the firmware's face
import subprocess, json, os
os.chdir('/tmp/sim'); out={}
for n,sc in (('bench','act_bench'),('fail','act_benchfail'),('curls','act_curls'),('pushups','act_pushup'),('flex','act_flex'),('pong','act_pong'),('rocket','act_liftoff'),('sheep','act_sheep'),('scan','act_scan')):
    r=subprocess.run(['./fsim','/dev/null',sc],capture_output=True,text=True,env={**os.environ,'STATE':'1','EVTMS':'1'}).stdout.splitlines()
    rec=[]; evt=[]; f0=15
    for l in r:
        if l.startswith('ST '):
            q=l.split(' ',2); fc,gy=q[2].split('] ['); f=int(q[1])
            if f>=f0: rec.append([round((f-f0)*1000/30),json.loads(fc+']'),json.loads('['+gy)])
        elif l.startswith('EVTMS'):
            q=l.split(' ',2); ms=int(q[1])-1000-500
            if ms>=-20: evt.append([max(0,ms),json.loads(q[2])])
    out[n]={'rec':rec,'evt':evt}; print(n,len(rec),rec[-1][0],len(evt),evt[:2])
json.dump(out,open('/tmp/acts.json','w'))
