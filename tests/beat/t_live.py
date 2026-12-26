# the real server code (simulated robot): which lines does the STM32 get while a song plays?
import asyncio, json, sys, time, pathlib, types, os
os.chdir('pi'); sys.path.insert(0,os.getcwd()); sys.path.append(os.path.abspath('../../cvlib'))
import server, audio, beats, numpy as np
fails=0
def ok(c,t):
    global fails; fails+=not c; print("ok  " if c else "FAIL",t,flush=True)
async def main():
    ap=types.SimpleNamespace(sim=True,no_camera=True,fake_camera=False,config='config.json',port='',baud=0,sim_spin_min=20,http=0)
    P=None
    for n,c in vars(server).items():
        if isinstance(c,type) and hasattr(c,'face_lines'): P=c
    cfgp=pathlib.Path('../t_cfg.json'); cfgp.write_text(pathlib.Path('config.json').read_text())
    ap.config=str(cfgp)
    p=P(ap) if P.__init__.__code__.co_argcount==2 else P(ap,cfgp)
    app={}; t0=time.time(); await p.start_link(app); L=p.link
    async def wait(f,t):
        e=time.time()+t
        while time.time()<e:
            if f(): return True
            await asyncio.sleep(.05)
        return False
    ok(await wait(lambda: not p.audio.beats.missing(),60),"all songs examined in the background: %.1f s"%(time.time()-t0)); print("   looks:",{k[:6]:(beats.DANCES[v[0]],v[1]) for k,v in p.audio.beats.looks.items()})
    ok(await wait(lambda: L.songs[1]>0 and p.last_tel and p.last_tel.get("mr")==L.songs[1],8),"screen has the list: %d songs"%(len(L.songs[0])-1)); print("   ",list(L.songs[0].items())[:4])
    names=p.audio.names()
    for kind,key in (("file",names[0]),("file",names[1]),("song",4)):
        L.sent.clear(); r=await p.audio_op("audio_play",{"kind":kind,"key":key}); await asyncio.sleep(6)
        b=p.audio.heard(); d=b[2]; S=list(L.sent); fk=[(t,s.split()) for t,s in S if s.startswith("FK")]; fv=[t for t,s in S if s.startswith("FV")]
        # true time of every beat: from a fresh look at the clock of the player
        T0=time.time()-b[3]
        e=[]
        for t,w in fk:
            i=int(w[1])+d["meta"]["one"]-4; e.append(((t+int(w[2])/1000)-(T0+float(d["beats"][i])))*1000)
        ok(r[0] and len(set(w[1] for _,w in fk))>=8,f"{r[1][:12]}: {len(set(w[1] for _,w in fk))} beats announced, {len(fv)/6:.0f} band lines a second"); ok(np.abs(e).max()<25,"   announced beats against the song: %.1f ms on average, worst %.1f ms"%(np.mean(np.abs(e)),np.abs(e).max()))
        ok(not any(s.startswith("FS ") for _,s in S[8:]),"   no old FS lines"); print("   ",next(s for _,s in S if s.startswith("FM")),"|",fk[3][1])
    L.sent.clear(); await p.audio_op("audio_set",{"params":{"leds":True}}); await asyncio.sleep(.7); ok(any(s.startswith("FM") and s.split()[6]=="1" for _,s in L.sent) and "mus" in L._tel()["led"],"LEDs on"); ok(json.loads(cfgp.read_text())["audio"]["leds"] is True,"option is saved in the config")
    L.sent.clear(); await p.audio_op("audio_set",{"params":{"volume":77}}); await asyncio.sleep(.25); f=[(t,x) for t,x in L.sent if x.startswith("FM ")]; ok(f and f[-1][1].split()[-1]=="77" and len(f[-1][1].split())==9,"volume 77 told at once: "+f[-1][1])
    h=p.audio.track; p.audio.stop() if hasattr(p.audio,"stop") else None; await asyncio.sleep(.4)
    for v,want in ((33,"33"),(None,"70"),(500,"100"),(-4,"0")):
        q={"kind":"file","key":names[0],"pos":3.0}; q.update({} if v is None else {"vol":v}); L.sent.clear(); r=await p.audio_op("audio_here",q); await asyncio.sleep(.3); f=[x for _,x in L.sent if x.startswith("FM ") and x!="FM -1"]; ok(f and f[-1].split()[-1]==want,f"phone, volume {v}: {f[-1] if f else r}")
    await asyncio.sleep(3); await p.audio_op("audio_play",{"kind":"file","key":names[0]}); await asyncio.sleep(1)
    p.green_busy=True; L.sent.clear(); await asyncio.sleep(.3); ok([s for _,s in L.sent if s[:2] in("FM","FK","FV")]==["FM -1"],"while a colour is measured: beat off"); p.green_busy=False; await asyncio.sleep(.4)
    act=p.liner.active; p.liner.active=lambda:True; L.sent.clear(); await asyncio.sleep(1.2); ok([s for _,s in L.sent if s[:2] in("FM","FK","FV")]==["FM -1"],"in a run: beat off"); p.liner.active=act; await asyncio.sleep(.4)
    ok(p.audio.track is None,"a run stops the music, as before"); await p.audio_op("audio_play",{"kind":"file","key":names[0]}); await asyncio.sleep(1); p.audio.pause(True); L.sent.clear(); await asyncio.sleep(1.3); ok([s for _,s in L.sent if s[:2] in("FM","FK","FV")] in (["FM -1"],[]) and any(s.startswith("MU S 2") for _,s in L.sent),"pause: beat off, screen shows pause"); print("    pause:",[x for _,x in L.sent][:12],p.audio.paused,p.audio.track and p.audio.track["name"]); p.audio.pause(False)
    # taps on the screen
    rev=L.songs[1]
    async def ev(**k): p.on_robot_event({"ui":"mus",**k}); await asyncio.sleep(.5)
    await ev(do="song",v=1,r=rev); ok(p.audio.track and p.audio.track["id"]==names[1],"tap on the second song plays it"); await ev(do="next"); ok(p.audio.track["id"]==names[0],"next"); await ev(do="prev"); ok(p.audio.track["id"]==names[1],"previous")
    await ev(do="play"); ok(p.audio.paused,"pause"); await ev(do="play"); ok(not p.audio.paused,"goes on"); await ev(do="vol",v=22,r=rev); ok(p.audio.cfg["volume"]==22,"volume"); await ev(do="leds",v=0,r=rev); ok(not p.audio.cfg["leds"],"LEDs off")
    cur=p.audio.track["id"]; await ev(do="song",v=0,r=rev+1); ok(p.audio.track["id"]==cur,"an old list never plays the wrong song"); await ev(do="stop"); ok(p.audio.track is None,"stop"); await ev(do="play"); ok(p.audio.track and p.audio.track["kind"]=="file","play without a song: his first song"); await ev(do="stop")
    p.audio.edit(names[0],"Caffè  ñ ♥ Song","Dance"); ok(await wait(lambda: L.songs[1]!=rev and L.songs[1]>0,6),"new name: the screen gets the new list "+str(list(L.songs[0].items())[1]))
    # a phone plays
    L.sent.clear(); ok((await p.audio_op("audio_here",{"kind":"file","key":names[1],"pos":3.0}))[0],"a phone plays a song"); await asyncio.sleep(1.5); ok(sum(s.startswith("FK") for _,s in L.sent)>=3,"the face gets its beat too"); await p.audio_op("audio_here",{"kind":None}); L.sent.clear(); await asyncio.sleep(.3); ok([s for _,s in L.sent if s[:2] in("FM","FK","FV")] in(["FM -1"],[]),"phone stops: beat off")
    for bad in ({"kind":"file","key":"../x"},{"kind":"song","key":"a"},{"kind":"song","key":999},{"kind":"file"}): ok(not (await p.audio_op("audio_here",bad))[0],"refused: "+str(bad))
    # an older firmware
    L._tel0=L._tel; L._tel=lambda:{**L._tel0(),"scr":5}; await asyncio.sleep(.4); await p.audio_op("audio_play",{"kind":"file","key":names[1]}); L.sent.clear(); await asyncio.sleep(2.2); S=[s for _,s in L.sent]; ok(any(s.startswith("FS ") for s in S) and not any(s[:2] in("FM","FK","FV","MU") for s in S),"older firmware: only the old lines"); p.audio.stop()
    p.audio.close(); print("FAILED" if fails else "all fine",fails)
    os._exit(0)
asyncio.run(main())
