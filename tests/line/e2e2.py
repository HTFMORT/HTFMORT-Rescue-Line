import asyncio, time
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={"width": 1280, "height": 1300})
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto("http://127.0.0.1:8091/")
        await pg.wait_for_timeout(2000)
        await pg.select_option("#simField", "f_cross_L")
        await pg.evaluate("cmd('ARM 1', true)"); await pg.wait_for_timeout(400)
        await pg.evaluate("cmd('SERVO 3 120', true)"); await pg.wait_for_timeout(800)
        await pg.evaluate("op('pose_save', {name: 'cam_line'}, true)"); await pg.wait_for_timeout(400)
        await pg.evaluate("op('line_set', {params: {pitch_deg: 55}}, true)"); await pg.wait_for_timeout(400)
        await pg.evaluate("window.scrollTo(0, 0)")
        await pg.click("#lnRun")
        await pg.wait_for_timeout(2600)
        await pg.screenshot(path="page_run.png", clip={"x": 0, "y": 0, "width": 1280, "height": 1300})
        await pg.wait_for_timeout(20000)
        await pg.screenshot(path="page_end.png", clip={"x": 0, "y": 0, "width": 1280, "height": 1300})
        print("state:", await pg.inner_text("#lnSt"), await pg.inner_text("#lnMsg"), "errors:", errs)
        await b.close()
asyncio.run(main())
