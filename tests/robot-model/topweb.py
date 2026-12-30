import asyncio, io, numpy as np
from playwright.async_api import async_playwright
from PIL import Image
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox','--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist'])
        pg=await (await b.new_context(viewport={'width':400,'height':500},device_scale_factor=2)).new_page()
        await pg.goto('http://localhost:8123/index.html'); await pg.evaluate("Robot3D.dims(false);Robot3D.mount(document.getElementById('s'),'hero');__r.noSpin();")
        for _ in range(60):
            if await pg.evaluate("Robot3D.ready"): break
            await pg.wait_for_timeout(500)
        el=pg.locator('#s'); ims=[]
        for bg in ('#00ff00','#ff00ff'):
            await pg.evaluate("bg=>{const e=document.getElementById('s');e.style.width='300px';e.style.height='360px';e.style.background=bg;document.body.style.background=bg}",bg); await pg.wait_for_timeout(300)
            await pg.evaluate("()=>{const v={theta:0,phi:0.001,fov:4,span:120/0.35/2,tx:0,ty:0,tz:-150+60/0.35-10/0.35};Object.assign(__r.V,v);Object.assign(__r.W,v);__r.now.shoulder=__r.pose.shoulder=-88;__r.fh.children.forEach(c=>c.visible=false);__r.kick()}"); await pg.wait_for_timeout(900)
            ims.append(np.array(Image.open(io.BytesIO(await el.screenshot())).convert('RGB')).astype(float)/255)
        await b.close(); G,M=ims
        # two backgrounds -> exact transparency: G-M = (1-a)*(bgG-bgM)
        d=(G-M); a=1-np.clip((d[...,1]-d[...,0]-d[...,2])/3,0,1); c=np.where(a[...,None]>.02,(G-(1-a)[...,None]*np.array([0,1,0]))/np.maximum(a[...,None],1e-3),0); im=np.dstack([np.clip(c,0,1),a]); im=(im*255).round().astype(np.uint8)
        I=Image.fromarray(im,'RGBA'); print(I.size,I.getbbox()); I.save('topbig.png'); bb=I.getbbox(); I=I.crop(bb); k=.5; I=I.resize((round(I.width*k),round(I.height*k)),Image.LANCZOS); I.save('/path/to/work/robot_top.png'); print(I.size,'px per mm',6*.35*k,'front row',(10*6-bb[1])*k,'middle col',(50*6-bb[0])*k)
asyncio.run(main())
