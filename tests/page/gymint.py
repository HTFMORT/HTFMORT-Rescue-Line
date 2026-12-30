import asyncio, io, json
from PIL import Image, ImageDraw
from playwright.async_api import async_playwright
F=[]
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox'])
        c=await b.new_context(viewport={'width':1280,'height':760}); pg=await c.new_page(); errs=[]
        pg.on('pageerror',lambda e: errs.append('PAGE '+str(e)[:400])); pg.on('console',lambda m: errs.append(m.text[:300]) if m.type=='error' and 'favicon' not in m.text else None)
        await pg.add_init_script("localStorage.setItem('htf_mort','1');localStorage.setItem('htf_vita','1');sessionStorage.setItem('htf_boot','1');localStorage.setItem('htf_nocam','1')")
        await pg.goto('http://localhost:8099/#music'); await pg.wait_for_timeout(8000)
        async def snap(n): F.append((n,Image.open(io.BytesIO(await pg.screenshot())).convert('RGB').resize((640,380))))
        async def st(): return await pg.evaluate("[window.Mort.state,window.Vita.state].map(s=>[Math.round(s.x),Math.round(s.y),s.face,s.live]).concat([Duo.state.last])")
        async def lift(n,act,after=2500):
            r=await pg.evaluate("Duo.do('gymBench')"); await pg.wait_for_timeout(13500); a=await st(); await snap(n+' before'); await act(); await pg.wait_for_timeout(after); await snap(n+' after'); print(n,r,a,'->',await st(),errs[-2:],flush=True); await pg.wait_for_timeout(3500)
        async def tab(): await pg.evaluate("location.hash='#arcade'")
        async def back(): await pg.evaluate("location.hash='#music'")
        async def stop(): await pg.evaluate("[...document.querySelectorAll('button')].find(b=>/^STOP$/.test(b.textContent.trim())).click()")
        async def throw():
            s=await st(); x,y=s[0][0],s[0][1]-50; await pg.mouse.move(x,y); await pg.mouse.down()
            for i in range(8): await pg.mouse.move(x-i*30,y-i*30)
            await pg.mouse.up()
        async def voff(): await pg.evaluate("Vita.off()")
        async def song(): await pg.evaluate("[...document.querySelectorAll('button')].find(b=>/Deck the Halls/.test(b.textContent)).click()")
        await lift('other tab',tab); await back(); await lift('STOP',stop); await lift('throw',throw); await lift('song',song,5000)
        await pg.evaluate("(document.querySelector('[aria-label=\"Stop\"],#muStop')||{click(){}}).click()"); await pg.wait_for_timeout(6000); await lift('Vita off',voff,4000); await pg.evaluate("Vita.on()"); await pg.wait_for_timeout(4000)
        print('errors',errs[:5]); o=Image.new('RGB',(4*642,3*396),(40,40,40)); d=ImageDraw.Draw(o)
        for i,(n,im) in enumerate(F): o.paste(im,((i%4)*642,(i//4)*396+14)); d.text(((i%4)*642+4,(i//4)*396+1),n,fill=(255,255,0))
        o.save('/tmp/gymint.png'); await b.close()
asyncio.run(main())
