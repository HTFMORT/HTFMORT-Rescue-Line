import asyncio
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={"width": 1280, "height": 1000})
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        sent = []
        await pg.goto("http://127.0.0.1:8091/")
        await pg.wait_for_timeout(2000)
        n = await pg.evaluate("SONGS.length")
        opts = await pg.evaluate("[...document.querySelectorAll('#songSel option')].map(o=>o.textContent)")
        print("songs", n, opts)
        await pg.select_option("#songSel", "0")
        await pg.wait_for_timeout(300)
        await pg.click("#songHear")
        await pg.evaluate("slot.win = 100")
        await pg.click("#spinBtn")
        await pg.wait_for_timeout(4500)
        print("result:", await pg.inner_text("#slotRes"))
        await pg.evaluate("slot.win = 0")
        await pg.click("#spinBtn")
        await pg.wait_for_timeout(4500)
        print("result:", await pg.inner_text("#slotRes"))
        await pg.click("#partyStop")
        await pg.locator(".slotcard").screenshot(path="slot_songs.png")
        print("errors:", errs)
        await b.close()
asyncio.run(main())
