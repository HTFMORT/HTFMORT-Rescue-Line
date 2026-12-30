import asyncio, json, time
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={"width": 1280, "height": 1000})
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" else None)
        await pg.goto("http://127.0.0.1:8091/")
        await pg.wait_for_timeout(2000)
        await pg.select_option("#simField", "f_tour")
        await pg.wait_for_timeout(800)
        # camera tilt for lines: servo 3 -> 120 (= 55 deg down in the sim), then save it as the line pose
        await pg.evaluate("cmd('ARM 1', true)")
        await pg.wait_for_timeout(500)
        await pg.evaluate("cmd('SERVO 3 120', true)")
        await pg.wait_for_timeout(800)
        await pg.click("text=Camera position")
        await pg.click("#lnTiltSave")
        await pg.wait_for_timeout(500)
        await pg.click("#lnCal")
        await pg.wait_for_timeout(2500)
        print("note:", await pg.inner_text("#lnNote"))
        await pg.click("#lnPrev")
        await pg.wait_for_timeout(2000)
        await pg.locator(".linecard").screenshot(path="card_preview.png")
        await pg.click("#lnPrev")
        await pg.wait_for_timeout(500)
        # start with the simulated switch 1
        await pg.click("#simDip")
        t0 = time.time(); last = None; shot = False
        while time.time() - t0 < 45:
            st = await pg.inner_text("#lnSt"); msg = await pg.inner_text("#lnMsg")
            if (st, msg) != last:
                print(f"{time.time()-t0:5.1f} {st:12s} {msg}")
                last = (st, msg)
            if st == "follow" and time.time() - t0 > 3 and not shot:
                await pg.locator(".linecard").screenshot(path="card_run.png")
                await pg.locator("section.card.span2").first.screenshot(path="cam_run.png")
                shot = True
            if st in ("finished", "stopped", "lost", "error") and time.time() - t0 > 2:
                break
            await pg.wait_for_timeout(250)
        await pg.locator(".linecard").screenshot(path="card_end.png")
        # switch off, then test the RUN button + stop by STOP
        await pg.click("#simDip")
        await pg.wait_for_timeout(600)
        await pg.select_option("#simField", "f_cross_L")
        await pg.wait_for_timeout(600)
        await pg.click("#lnRun")
        await pg.wait_for_timeout(2500)
        print("after RUN:", await pg.inner_text("#lnSt"), await pg.inner_text("#lnRun"))
        await pg.click("#lnRun")
        await pg.wait_for_timeout(1000)
        print("after STOP:", await pg.inner_text("#lnSt"), await pg.inner_text("#lnMsg"))
        print("errors:", errs)
        await b.close()

asyncio.run(main())
