# the speaker of the Pi on this laptop: a pipe with real memory pages, aplay, a sound card. How far is the robot's clock of the song from what is heard?
# card.py <pi folder> <page> <period> <buffer> <step of the counter> [gap at s] [seek at s]
import sys, time, threading, types, numpy as np, pathlib, tempfile, wave, statistics
pi,page,per,buf,gran=sys.argv[1],*map(int,sys.argv[2:6]); gap=float(sys.argv[6]) if len(sys.argv)>6 else 0; seek=float(sys.argv[7]) if len(sys.argv)>7 else 0
sys.path.insert(0,pi); import audio
R=44100; T=time.monotonic
class Pipe:
    def __init__(s): s.slots=max(1,8192//page); s.q=[]; s.c=threading.Condition()          # [used from, used to]
    def write(s,b):
        n=len(b)
        with s.c:
            while n:
                if s.q and s.q[-1][1]<page: k=min(n,page-s.q[-1][1]); s.q[-1][1]+=k
                elif len(s.q)<s.slots: k=min(n,page); s.q.append([0,k])
                else: s.c.wait(.5); 
                if s.q and (k if 'k' in dir() else 0): n-=k; k=0; s.c.notify_all()
        return len(b)
    def flush(s): pass
    def close(s): pass
    def read(s,n):
        with s.c:
            while not s.q: s.c.wait(.5)
            k=min(n,s.q[0][1]-s.q[0][0]); s.q[0][0]+=k
            if s.q[0][0]==s.q[0][1]: s.q.pop(0)
            s.c.notify_all(); return k
    def left(s):
        with s.c: return sum(b-a for a,b in s.q)
class Card:
    def __init__(s): s.appl=0; s.t0=None; s.base=0; s.total=0            # total = samples heard in all since aplay began
    def hw(s,t,true=False):
        if s.t0 is None: return 0
        v=min(int((t-s.t0)*R),s.appl); return v if true else v//gran*gran
card=Card(); pipe=Pipe()
def aplay():
    time.sleep(.12)
    while True:
        need=per*4
        while need: need-=pipe.read(need)
        n=per
        while n:
            now=T(); free=buf-(card.appl-card.hw(now,True))
            if free>0:
                k=min(free,n); card.appl+=k; n-=k
                if card.t0 is None and card.appl>=buf: card.t0=T()
            else:
                nxt=(card.hw(now,True)//per+1)*per; time.sleep(max(.0005,(nxt/R+card.t0)-now)+.0003)
        if gap and card.t0 and card.total==0 and T()-START>gap:          # a gap in the sound: the card starts from 0 again
            time.sleep(max(0,(card.appl/R+card.t0)-T())+.05); card.total=card.appl; card.appl=0; card.t0=None
START=T()
D=pathlib.Path(tempfile.mkdtemp())
with wave.open(str(D/"s.wav"),"wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(R); w.writeframes(np.zeros(R*60,np.int16).tobytes())
audio.find_card=lambda:("plughw:CARD=x,DEV=0","x")
audio.beats=None
P=audio.Player
def _open(self):
    threading.Thread(target=aplay,daemon=True).start()
    if hasattr(self,"delay"): self.delay=max(page,8192)/4/R+audio.BUFFER
    return types.SimpleNamespace(stdin=pipe,stderr=None,kill=lambda:None,wait=lambda t=0:0)
P._open=_open
def says(self,p):
    if card.t0 is None: return False
    now=T(); h=card.hw(now); return h,card.appl-h,pipe.left(),R,per
P._card_says=says
import logging; logging.basicConfig(level=logging.INFO,format="      %(message)s",stream=sys.stdout)
_ow=P._wait; WS=[]
def ww(self,p,sent):
    w=_ow(self,p,sent); WS.append((sent,w)); return w
P._wait=ww
a=P({"volume":50},folder=D); time.sleep(.2); a.play("file","s"); err=[]; first=None; off=0; t0=T(); done=False
while T()-t0<14:
    time.sleep(.0101); h=a.heard(); 
    if h is None or card.t0 is None: continue
    if seek and not done and T()-t0>seek: a.seek(30); done=True; time.sleep(.6); b=(card.total+card.hw(T(),True))/R; off=None; ref=a.pos/R-(a_sent if False else 0); continue
    if seek and done: continue
    err.append((T()-t0,(h[3]-(card.total+card.hw(T(),True))/R)*1000))
e=np.array(err); s=e[e[:,0]>1.5]; print("page %5d portion %4d buffer %5d steps %4d gap %.0f | first %.2f s, clock ahead of the sound: %+4.0f ms (%+4.0f .. %+4.0f), first 1.5 s %+4.0f .. %+4.0f"%(page,per,buf,gran,gap,e[0,0],np.median(s[:,1]),np.percentile(s[:,1],2),np.percentile(s[:,1],98),e[e[:,0]<1.5][:,1].min(),e[e[:,0]<1.5][:,1].max())); 
if gap: g=e[(e[:,0]>gap+1.5)]; print("      after the gap %+4.0f (%+4.0f .. %+4.0f)"%(np.median(g[:,1]),*np.percentile(g[:,1],[2,98])))
v=[(s,round(w*1000)) for s,w in WS if w and s>=126][:14]; print("      sent:ms",v,"steady mean of the waits",round(1000*np.mean([w for s,w in WS if w and s>200]))); import os; os._exit(0)
