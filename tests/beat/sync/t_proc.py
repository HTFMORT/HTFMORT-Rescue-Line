# the real reading code, with the files Linux shows (made here), for all states of the card. t_proc.py <pi>
import sys, types, pathlib, tempfile, struct, random, time, numpy as np
sys.path.insert(0,sys.argv[1]); fc=types.ModuleType("fcntl"); tm=types.ModuleType("termios"); tm.FIONREAD=0x541B; PIPE=[8192]; fc.ioctl=lambda f,k,b:struct.pack("i",PIPE[0]); sys.modules["fcntl"]=fc; sys.modules["termios"]=tm
import audio; audio.beats=None; D=pathlib.Path(tempfile.mkdtemp()); real=pathlib.Path
class P2:
    def __new__(c,*a): return real(D,*[str(x).strip("/") for x in a]) if a and str(a[0]).startswith("/proc") else real(*a)
audio.find_card=lambda:("plughw:CARD=sndrpihifiberry,DEV=0","x"); audio.Player._loop=lambda s:None
a=audio.Player({},folder=D/"music"); audio.pathlib=types.SimpleNamespace(Path=P2,PurePosixPath=pathlib.PurePosixPath)
d=D/"proc/asound/sndrpihifiberry/pcm0p/sub0"; bad=0; p=types.SimpleNamespace(stdin=None)
def ok(c,t):
    global bad; bad+=not c; print("ok  " if c else "FAIL",t)
ok(a._card_says(p) is None,"no such file: can't be measured, the guess is used"); d.mkdir(parents=True)
(d/"status").write_text("closed\n"); (d/"hw_params").write_text("closed\n"); ok(a._card_says(p) is False,"card closed: nothing is heard yet")
(d/"hw_params").write_text("access: RW_INTERLEAVED\nformat: S16_LE\nsubformat: STD\nchannels: 2\nrate: 44100 (44100/1)\nperiod_size: 2048\nbuffer_size: 8192\n")
S=lambda st,h,l:(d/"status").write_text(f"state: {st}\nowner_pid   : 2213\ntrigger_time: 512.123456789\ntstamp      : 513.123456789\ndelay       : {l}\navail       : 0\navail_max   : 2048\n-----\nhw_ptr      : {h}\nappl_ptr    : {h+l}\n")
S("PREPARED",0,4096); ok(a._card_says(p) is False,"prepared: nothing is heard yet"); S("RUNNING",88200,8000); ok(a._card_says(p)==(88200,8000,8192,44100,2048),"running: "+str(a._card_says(p)))
n=lambda played,left,inside:(played+left+inside+PIPE[0]//4)/1024
a.lost=0.0; w=a._wait(p,n(88200,8000,1000)); ok(abs(w-(8000+1000+2048)/44100)<1e-6,"wait %.1f ms"%(w*1000))
for g in range(3):          # gaps: the counter starts again
    S("RUNNING",5000,8000); w=a._wait(p,n(88200*(g+2),8000,1000)); ok(abs(w-(8000+1000+2048)/44100)<.03,"after a gap %.1f ms"%(w*1000)); w2=a._wait(p,n(88200*(g+2)+3000,8000,1000)-0) ; S("RUNNING",8000,8000); w3=a._wait(p,n(88200*(g+2)+3000,8000,1000)); ok(abs(w3-w)<.002,"   and stays there")
for junk in("","state: RUNNING\n","state: RUNNING\nhw_ptr : x\ndelay : 1\n","\0\0\0"): (d/"status").write_text(junk); r=a._card_says(p); ok(r in(None,False),f"damaged {junk[:20]!r}: {r}")
# messages of a phone: 0..90 ms late, a jump, another song
a.meta={"s":{"len":300}}; a.beats=types.SimpleNamespace(file_key=lambda f:"k"+pathlib.Path(f).stem); a.title=lambda k:k; T0=1000.; clock=[T0]; audio.time=types.SimpleNamespace(monotonic=lambda:clock[0]); random.seed(2)
def play(slack,jumps=()):
    e=[]; start=T0; a.here=None; clock[0]=T0; song=lambda t:t-start+sum(j for q,j in jumps if t>=q); nxt=T0; lastj=0
    while clock[0]<T0+120:
        send=nxt; clock[0]=send+random.uniform(.004,slack); a.here_is({"kind":"file","key":"s","pos":song(send)}); 
        nxt=min([send+2]+[q+.1 for q,_ in jumps if send<q+.1<=send+2]); t=clock[0]+.01
        while t<nxt: e.append((t,(a.here["pos"]+t-a.here["t"]-song(t))*1000)); t+=.05
    return np.array(e)
e=play(.09); s=e[e[:,0]>T0+8][:,1]; print("     phone, messages 4..90 ms late: clock %.0f ms on average (%.0f .. %.0f)"%(s.mean(),s.min(),s.max())); ok(s.min()>-60 and s.mean()>-30,"never far behind")
e=play(.09,[(T0+30.3,20.),(T0+60.7,-31.),(T0+90.2,.15)]); s=e[:,1]; late=e[(abs(e[:,1])>95)]; ok(all(any(0<=t-q<.25 for q in(T0+30.3,T0+60.7,T0+90.2)) for t,_ in late),"jumps are followed at once")
print("FAILED" if bad else "all fine",bad)
