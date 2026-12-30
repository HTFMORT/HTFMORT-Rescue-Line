import asyncio, io, math, os
from playwright.async_api import async_playwright
from PIL import Image
N=48
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist'])
        pg=await (await b.new_context(viewport={'width':400,'height':400},device_scale_factor=2)).new_page()
        await pg.goto('http://localhost:8123/index.html'); await pg.evaluate("Robot3D.dims(false);Robot3D.mount(document.getElementById('s'),'hero');__r.noSpin();__r.pose.shoulder=__r.now.shoulder=-50")
        for _ in range(60):
            if await pg.evaluate("Robot3D.ready"): break
            await pg.wait_for_timeout(500)
        el=pg.locator('#s'); os.makedirs('f',exist_ok=True)
        await pg.evaluate("document.getElementById('s').style.background='radial-gradient(closest-side at 50% 70%,#5b1424 0,#2a0b13 60%,#12060a 100%)'")
        for i in range(N):
            await pg.evaluate("a=>{const v={theta:a,phi:1.2,fov:28,span:284,tx:0,ty:142,tz:0};const t=a;v.tx=-Math.sin(0)*0;Object.assign(__r.V,v);Object.assign(__r.W,v);__r.kick()}",0.62+2*math.pi*i/N)
            await pg.wait_for_timeout(260); await el.screenshot(path=f'f/{i:02d}.png')
        # from above, true scale 0.35 px/mm, arm straight up, transparent
        await pg.evaluate("()=>{const e=document.getElementById('s');e.style.width='100px';e.style.height='120px';e.style.background='#00ff00';document.body.style.background='#00ff00'}"); await pg.wait_for_timeout(400)
        await pg.evaluate("()=>{const v={theta:0,phi:0.001,fov:4,span:120/0.35/2,tx:0,ty:0,tz:-150+60/0.35-10/0.35};Object.assign(__r.V,v);Object.assign(__r.W,v);__r.now.shoulder=__r.pose.shoulder=-88;__r.fh.children.forEach(c=>c.visible=false);__r.kick()}")
        await pg.wait_for_timeout(900); await el.screenshot(path='top.png')
        await b.close()
asyncio.run(main())
