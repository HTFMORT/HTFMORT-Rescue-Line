import asyncio
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 1280, "height": 900}); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto("http://localhost:8097/"); await pg.wait_for_timeout(2000)
        await pg.evaluate("document.querySelectorAll('details').forEach(d=>d.open=true)")
        await pg.click("#lnGreenCal"); await pg.wait_for_timeout(2500)
        print("note:", await pg.text_content("#lnNote")); print("errors", errs)
        await b.close()
asyncio.run(main())
