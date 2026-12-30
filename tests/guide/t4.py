import asyncio, json, urllib.request
from playwright.async_api import async_playwright
def cfg(): return json.load(urllib.request.urlopen("http://localhost:8097/config.json"))["line"]
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 1280, "height": 900})
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto("http://localhost:8097/guide")
        await pg.wait_for_timeout(2500)
        print("corner slider from robot:", await pg.input_value("#dCorner"), "robot:", cfg().get("corner_deg"))
        await pg.evaluate("(()=>{const e=document.querySelector('#dCorner');e.value='62';e.dispatchEvent(new Event('input'))})()")
        await pg.wait_for_timeout(300)
        print("pending:", await pg.text_content("#sendTxt"))
        await pg.click("#sendGo"); await pg.wait_for_timeout(800)
        print("robot after:", cfg().get("corner_deg"))
        print("errors", errs)
        await b.close()
asyncio.run(main())
