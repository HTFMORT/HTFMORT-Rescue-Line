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
        print("bar:", (await pg.text_content("#robotBar"))[:90])
        print("pitch slider", await pg.input_value("#cPitch"), "kp", await pg.input_value("#dKp"), "near", await pg.text_content("#nNear"))
        print("sendBar hidden:", await pg.get_attribute("#sendBar", "hidden"))
        # change Steering and Turn after crossing, and pitch (must not be sent)
        for sel, v in (("#dKp", "1.8"), ("#uOff", "24"), ("#cPitch", "60"), ("#dLook", "80")):
            await pg.evaluate(f"(()=>{{const e=document.querySelector('{sel}');e.value='{v}';e.dispatchEvent(new Event('input'))}})()")
        await pg.wait_for_timeout(300)
        print("sendBar hidden:", await pg.get_attribute("#sendBar", "hidden"), "|", await pg.text_content("#sendTxt"))
        print("hero look", await pg.input_value("#uLook"))
        before = cfg(); print("robot before:", before["steer_kp"], before["cross_offset_mm"], before["look_mm"], before["pitch_deg"])
        await pg.click("#sendGo"); await pg.wait_for_timeout(800)
        after = cfg(); print("robot after:", after["steer_kp"], after["cross_offset_mm"], after["look_mm"], after["pitch_deg"])
        print("bar:", (await pg.text_content("#robotBar"))[:80], "| sendBar hidden:", await pg.get_attribute("#sendBar", "hidden"))
        # undo path
        await pg.evaluate("(()=>{const e=document.querySelector('#dSpeed');e.value='55';e.dispatchEvent(new Event('input'))})()")
        await pg.wait_for_timeout(200)
        print("pending:", await pg.text_content("#sendTxt"))
        await pg.click("#sendUndo"); await pg.wait_for_timeout(200)
        print("after undo speed", await pg.input_value("#dSpeed"), "pitch", await pg.input_value("#cPitch"), "hidden", await pg.get_attribute("#sendBar", "hidden"))
        # the robot page has the link
        pg2 = await b.new_page(); await pg2.goto("http://localhost:8097/"); await pg2.wait_for_timeout(800)
        print("link on robot page:", await pg2.locator("a[href='/guide']").count())
        await pg.screenshot(path="/tmp/gtest/robot_guide.png")
        print("errors", errs)
        await b.close()
asyncio.run(main())
