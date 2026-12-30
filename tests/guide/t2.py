import asyncio, json, urllib.request
from playwright.async_api import async_playwright
def cfg(): return json.load(urllib.request.urlopen("http://localhost:8097/config.json"))["line"]
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 1280, "height": 900})
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto("http://localhost:8097/guide"); await pg.wait_for_timeout(3000)
        print("loaded: turn max", await pg.input_value("#tMax"), "pass", await pg.input_value("#oPass"), "yaw", await pg.input_value("#cYaw"))
        for sel, v in (("#oPass", "600"), ("#tMin", "40"), ("#rUp", "75"), ("#cRoll", "3")):
            await pg.evaluate(f"(()=>{{const e=document.querySelector('{sel}');e.value='{v}';e.dispatchEvent(new Event('input'))}})()")
        await pg.click("[data-side=left]"); await pg.wait_for_timeout(300)
        print("pending:", await pg.text_content("#sendTxt"))
        await pg.click("#sendGo"); await pg.wait_for_timeout(800)
        c = cfg(); print("robot:", c["obst_pass_mm"], c["turn_min_pct"], c["ramp_up_speed"], c["obst_side"], "roll", c["roll_deg"])
        print("errors", errs)
        await b.close()
asyncio.run(main())
