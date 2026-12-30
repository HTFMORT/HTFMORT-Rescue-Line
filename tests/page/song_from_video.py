# Music tab, "Add song from video", in Chrome against server.py --sim, on a copy of the pi folder. song_from_video.py <pi folder> <port> <work folder> <phone|small|laptop>
import asyncio, json, os, pathlib, shutil, subprocess, sys, time, wave
import numpy as np
from playwright.async_api import async_playwright
SRC,port,W,name=pathlib.Path(sys.argv[1]).resolve(),int(sys.argv[2]),pathlib.Path(sys.argv[3]).resolve(),sys.argv[4]; PI=W/f'run_{name}'; M=W/f'mat_{name}'; (W/'shots').mkdir(parents=True,exist_ok=True); M.mkdir(exist_ok=True)
CHROME=os.environ.get('CHROME') or shutil.which('google-chrome') or 'C:/Program Files/Google/Chrome/Application/chrome.exe'
size={'phone':(390,844),'small':(360,740),'laptop':(1366,768)}[name]; fails=0
def ok(c,t):
    global fails; fails+=not c; print('ok  ' if c else 'FAIL',name,t,flush=True)
def rd(p):
    with wave.open(str(p)) as w: return np.frombuffer(w.readframes(w.getnframes()),np.int16).astype(float),(w.getnchannels(),w.getsampwidth(),w.getframerate())
def material():
    R=44100; n=int(30*R); x=np.arange(n)/R; b=x%.5; mel=np.array([440,523.25,659.25,587.33])[(x//.5).astype(int)%4]; y=.6*np.sin(2*np.pi*55*b)*np.exp(-b*12)+.3*np.sin(2*np.pi*mel*x)*np.exp(-b*4)+.15*np.random.default_rng(4).normal(0,1,n)*np.exp(-(((x+.25)%.5))*40)
    with wave.open(str(M/'song.wav'),'wb') as w: w.setparams((1,2,R,0,'NONE','')); w.writeframes((y/abs(y).max()*30000).astype('<i2').tobytes())
    pic=['-f','lavfi','-i','testsrc2=size=320x180:rate=25']; q=lambda *a: subprocess.run(['ffmpeg','-y','-loglevel','error',*a],check=True,cwd=M,stderr=subprocess.DEVNULL); h=['-c:v','libx264','-preset','ultrafast','-pix_fmt','yuv420p']; s=['-i','song.wav','-shortest']
    for f in ('My clip.mp4','iPhone old.mov','Matroska.mkv'): q(*pic,*s,*h,'-c:a','aac','-b:a','160k',f)
    q(*pic,*s,'-c:v','libx265','-preset','ultrafast','-tag:v','hvc1','-pix_fmt','yuv420p','-c:a','aac','-b:a','160k','iPhone HEVC.mov'); q(*pic,*s,'-c:v','libvpx','-deadline','realtime','-cpu-used','8','-c:a','libopus','Second one.webm')
    q(*pic,'-t','4',*h,'silent.mp4'); q(*pic,'-f','lavfi','-i','anullsrc=r=44100:cl=stereo','-t','4',*h,'-c:a','aac','quiet.mp4'); q('-f','lavfi','-i','testsrc2=size=64x36:rate=2','-f','lavfi','-i','sine=440','-t','960',*h,'-c:a','aac','-b:a','48k','long.mp4'); (M/'bad.mp4').write_bytes(os.urandom(60000))
async def main():
    material()
    shutil.rmtree(PI,ignore_errors=True); shutil.copytree(SRC,PI,ignore=shutil.ignore_patterns('music','logs','snapshots','__pycache__')); srv=subprocess.Popen([sys.executable,'server.py','--sim','--no-camera','--http',str(port)],cwd=PI,stdout=open(W/f'srv_{name}.log','w'),stderr=subprocess.STDOUT)
    try:
        async with async_playwright() as p:
            b=await p.chromium.launch(executable_path=CHROME,args=['--no-sandbox','--enable-unsafe-swiftshader','--autoplay-policy=no-user-gesture-required','--mute-audio'])
            c=await b.new_context(viewport=dict(width=size[0],height=size[1]),device_scale_factor=2 if name!='laptop' else 1,has_touch=name!='laptop',is_mobile=name!='laptop'); g=await c.new_page(); errs=[]
            g.on('pageerror',lambda e:errs.append(str(e)[:300])); g.on('console',lambda m:errs.append(m.text[:300]) if m.type in('error','warning') else None)
            for _ in range(60):
                try: await g.goto(f'http://127.0.0.1:{port}/#music'); break
                except Exception: await asyncio.sleep(.5)
            await g.wait_for_function("document.readyState==='complete'&&window.Music&&window.Music.files"); await g.evaluate("document.querySelector('#boot')?.click()"); await asyncio.sleep(1.5)
            say=lambda:g.evaluate("mpUp.textContent")
            async def shot(f):
                await g.evaluate("document.querySelectorAll('.toasts div').forEach(t=>t.remove());mpAdd.scrollIntoView({block:'center',behavior:'instant'})"); await asyncio.sleep(.4); await g.screenshot(path=str(W/'shots'/f'{name}_{f}.png'))
            await shot('empty')
            box=await g.evaluate("[mpAdd,mpAddVid,mpUp].map(e=>{const r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height].map(Math.round)})"); print('     add, video, hint:',box); ok(await g.evaluate("document.documentElement.scrollWidth<=innerWidth"),'no sideways scrolling')
            async def give(btn,files,end,t=60):
                async with g.expect_file_chooser() as fc: await g.click(btn)
                h=await fc.value; await h.set_files([str(M/f) for f in files]); msgs=[]; t0=time.time()
                while time.time()-t0<t:
                    s=await say(); msgs+=[s] if not msgs or msgs[-1]!=s else []
                    if end in s: break
                    await asyncio.sleep(.03)
                return msgs,time.time()-t0
            n=lambda:g.evaluate("Music.files().length")
            await give('#mpAdd',['song.wav'],'song is on the Pi'); ok((PI/'music/song.wav').exists(),'"Add songs" still works'); ref,fmt=rd(PI/'music/song.wav')
            for f in ['My clip.mp4','iPhone old.mov','iPhone HEVC.mov','Second one.webm','Matroska.mkv']:
                m,t=await give('#mpAddVid',[f],'song is on the Pi',30); w=PI/'music'/(f.rsplit('.',1)[0]+'.wav'); ok(w.exists(),f'{f}: {t:.1f} s, '+' > '.join(q for q in m[1:] if '%' not in q))
                if not w.exists(): await asyncio.sleep(3); continue
                x,k=rd(w); L=min(len(x),len(ref)); F=lambda a:np.fft.rfft(a[:L]); X,R=F(x),F(ref); cc=np.fft.irfft(X*np.conj(R)); i=int(np.argmax(cc)); r=cc[i]/np.sqrt((x[:L]**2).sum()*(ref[:L]**2).sum()); lag=(i if i<L/2 else i-L)/44.1
                P=lambda A:(abs(A[:int(80*L/44100)])**2).sum()/(abs(A)**2).sum(); ok(k==(1,2,44100) and r>.97,f'   same sound as the song file: match {r:.3f}, shift {lag:.0f} ms, {len(x)/44100:.1f} s, loudest {abs(x).max()/32767:.2f}, under 80 Hz {P(X)*100:.2f} % (song file {P(R)*100:.2f} %)')
            idx=json.loads((PI/'music/index.json').read_text()); print('     beats:',{k:(v.get('bpm'),v.get('off')) for k,v in idx.items()}); k=await n(); ok(k>=6,f'{k} songs in the list')
            for f,e in [('silent.mp4','silent.mp4: '),('quiet.mp4','quiet.mp4: '),('bad.mp4','bad.mp4: '),('long.mp4','long.mp4: ')]:
                await g.evaluate("mpUp.textContent=''"); m,t=await give('#mpAddVid',[f],e,40); ok(await n()==k and m[-1].startswith(e),f'nothing added, {t:.1f} s: {m[-1]}'); await asyncio.sleep(2.8); ok(not await g.evaluate("mpAdd.disabled||mpAddVid.disabled"),'   buttons free again')
            m,_=await give('#mpAddVid',['My clip.mp4','Second one.webm'],'2 songs are on the Pi'); ok('2 songs' in m[-1],'two videos at once: '+m[-1]); ok(await n()==k,'   the same videos again make no second song')
            await shot('songs')
            await g.click('.mplist.mine [data-id="file:My clip"]'); await asyncio.sleep(1.5); ok(await g.evaluate("(()=>{const n=Music.now();return n&&n.id==='My clip'&&n.pos>.3})()"),'plays on this device'); await g.click('#mpStop')
            await g.evaluate("mpOut.querySelector('[data-o=robot]').click()"); await asyncio.sleep(.3); await g.click('.mplist.mine [data-id="file:My clip"]'); await asyncio.sleep(2); ok(await g.evaluate("(()=>{const n=Music.now();return n&&n.id==='My clip'&&n.pos>.3})()"),'plays on the (simulated) robot speaker'); await g.click('#mpStop')
            exp=[e for e in errs]; ok(not exp,'console: '+(str(exp) if exp else 'no errors')); await b.close()
    finally: srv.terminate()
    print(name,'fails:',fails)
asyncio.run(main())
