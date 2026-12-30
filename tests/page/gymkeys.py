import asyncio, random, sys
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox'])
        c=await b.new_context(viewport={'width':1280,'height':760}); pg=await c.new_page(); errs=[]
        pg.on('console',lambda m: errs.append(m.text[:300]) if m.type in('error',) and 'favicon' not in m.text else None); pg.on('pageerror',lambda e: errs.append('PAGE '+str(e)[:400]))
        await pg.add_init_script("localStorage.setItem('htf_mort','1');localStorage.setItem('htf_vita','1');sessionStorage.setItem('htf_boot','1');localStorage.setItem('htf_nocam','1')")
        await pg.goto('http://localhost:8099/#music'); await pg.wait_for_timeout(9500)
        st="(()=>{const s=b=>b&&b.state;return JSON.stringify({m:s(window.Mort),v:s(window.Vita),d:window.Duo&&Duo.state&&Duo.state.act})})()"
        gym="(()=>{const f=b=>{const c=document.querySelectorAll('canvas').length;return c};return f()})()"
        print('before',(await pg.evaluate(st))[:260])
        for k in '120': await pg.keyboard.press(k)
        await pg.wait_for_timeout(1500); print('after 1 2 0',(await pg.evaluate(st))[:260])
        await pg.wait_for_timeout(9000); print('9 s later',(await pg.evaluate(st))[:260])
        # interruptions: another tab in the middle, STOP, a throw
        await pg.evaluate("location.hash='#robot'"); await pg.wait_for_timeout(2500); print('other tab',(await pg.evaluate(st))[:260])
        for k in '120': await pg.keyboard.press(k)
        await pg.wait_for_timeout(10000); await pg.evaluate("[...document.querySelectorAll('button')].find(b=>/^STOP$/.test(b.textContent.trim())).click()"); await pg.wait_for_timeout(1500); print('STOP',(await pg.evaluate(st))[:260])
        await pg.wait_for_timeout(5000)
        for k in '120': await pg.keyboard.press(k)
        await pg.wait_for_timeout(9000); s=await pg.evaluate("window.Mort.state"); x,y=s['x'],s['y']-60
        await pg.mouse.move(x,y); await pg.mouse.down(); 
        for i in range(8): await pg.mouse.move(x+i*30,y-i*35)
        await pg.mouse.up(); await pg.wait_for_timeout(3000); print('thrown',(await pg.evaluate(st))[:260]); await pg.screenshot(path='/tmp/gk1.png')
        await pg.wait_for_timeout(6000); print('later',(await pg.evaluate(st))[:260]); await pg.screenshot(path='/tmp/gk2.png')
        await pg.evaluate("Mort.off();Vita.off()"); await pg.wait_for_timeout(3000); print('off',(await pg.evaluate(st))[:260]); print('errors',errs[:6]); await b.close()
asyncio.run(main())
