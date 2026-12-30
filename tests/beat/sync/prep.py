# prepares songs exactly like the page does it (the code is taken out of music.js) in a hidden Chrome, only on this laptop
import asyncio, re, subprocess, sys, pathlib, shutil
from aiohttp import web
D=pathlib.Path("/path/to/songs"); OUT=pathlib.Path("songs"); PORT=8931
S={"phonk":"2 phut hon phonk (Super Slowed).mp3","poker":"Lady Gaga - Poker Face (Official Music Video) 4.mp3","papa":"Papaoutai (Slowed Reverb Instrumental)   dopuu.mp3","own1":"8de4300079a7c7b0eb208c1c0c913658.wav","own2":"d88192f736cb6bb4b91c8a9b9864edd3.wav","own3":"1752cf2eb6db06e4354e7d7f001dfede.wav","own4":"91906159b255ae3fe777388443acc291.wav",
"gangnam":"Gangam Style AD MP3 Final.mp3.mp3","gimme":"Britney Spears - Gimme More.mp3","espresso":"Espresso - Sabrina Carpenter.mp3","romance":"Lady Gaga - Bad Romance 4.mp3","judas":"Lady Gaga - Judas - GOJO VS SUKUNA.mp3","macarena":"Los Del Rio - Macarena (Bayside Boys Remix).mp3","chicago":"Michael Jackson - Chicago (Official Audio).mp3","batido":"NO BATIDO.mp3"}
js=pathlib.Path("/path/to/repo/pi/static/game/music.js").read_text(encoding="utf-8")
a=js.index("async function add(f, of, say = said) {"); code=js[a:js.index("  const { bpm, off } = beat(d);",a)]+"  return w; }"
page="<script>const RATE=44100,said=()=>{},soundOut=()=>{};const audio=new AudioContext({sampleRate:44100});\n"+code+"""
(async()=>{for(const n of %s){try{const b=await (await fetch('/in/'+n)).arrayBuffer();const w=await add({name:n,arrayBuffer:async()=>b},'');await fetch('/out/'+n,{method:'POST',body:w})}catch(e){await fetch('/err/'+n,{method:'POST',body:String(e)})}}await fetch('/done')})()</script>"""%list(S)
done=asyncio.Event()
async def main():
    app=web.Application(client_max_size=1<<30)
    async def inn(r): return web.FileResponse(D/S[r.match_info["n"]])
    async def out(r): (OUT/(r.match_info["n"]+".wav")).write_bytes(await r.read()); print("ok",r.match_info["n"],flush=True); return web.Response()
    async def err(r): print("ERR",r.match_info["n"],await r.text(),flush=True); return web.Response()
    async def fin(r): done.set(); return web.Response()
    app.router.add_get("/",lambda r:_p()); app.router.add_get("/in/{n}",inn); app.router.add_post("/out/{n}",out); app.router.add_post("/err/{n}",err); app.router.add_get("/done",fin)
    async def _pp(): return web.Response(text=page,content_type="text/html")
    global _p; _p=_pp
    run=web.AppRunner(app); await run.setup(); await web.TCPSite(run,"127.0.0.1",PORT).start()
    prof=pathlib.Path("prep/prof").absolute(); shutil.rmtree(prof,ignore_errors=True)
    ch=subprocess.Popen(["C:/Program Files/Google/Chrome/Application/chrome.exe","--headless=new",f"--user-data-dir={prof}","--no-first-run","--mute-audio","--autoplay-policy=no-user-gesture-required","--remote-debugging-port=9931",f"http://127.0.0.1:{PORT}/"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try: await asyncio.wait_for(done.wait(),420)
    finally: ch.terminate(); await run.cleanup()
asyncio.run(main())
