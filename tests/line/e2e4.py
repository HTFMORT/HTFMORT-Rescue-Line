import asyncio
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page()
        errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto("http://127.0.0.1:8091/"); await pg.wait_for_timeout(2000)
        print(await pg.evaluate("[...document.querySelectorAll('#songSel option')].map(o=>o.textContent).slice(-3)"))
        await pg.select_option("#songSel", "15"); await pg.click("#songHear"); await pg.wait_for_timeout(500)
        print("errors:", errs); await b.close()
asyncio.run(main())
