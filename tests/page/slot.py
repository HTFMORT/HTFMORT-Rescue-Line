import asyncio
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        pg = await b.new_page(viewport={"width": 1300, "height": 1000})
        errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto("http://127.0.0.1:8092/"); await pg.wait_for_timeout(2500)
        card = pg.locator(".slotcard")
        await card.scroll_into_view_if_needed()
        await pg.click("text=Jackpot settings")
        await pg.fill("#slWin", "100"); await pg.dispatch_event("#slWin", "input")
        # 1) not armed
        await pg.click("#spinBtn"); await pg.wait_for_timeout(700)
        await card.screenshot(path="/tmp/pagetest/slot_spinning.png")
        await pg.wait_for_timeout(2900)
        print("not armed ->", await pg.text_content("#slotRes"))
        # 2) armed
        await pg.click("#armBtn"); await pg.wait_for_timeout(800)
        await pg.click("#spinBtn"); await pg.wait_for_timeout(3600)
        print("armed     ->", await pg.text_content("#slotRes"))
        await pg.wait_for_timeout(300)
        await card.screenshot(path="/tmp/pagetest/slot_win.png")
        # 3) losing spin
        await pg.fill("#slWin", "0"); await pg.dispatch_event("#slWin", "input")
        await pg.click("#spinBtn"); await pg.wait_for_timeout(3600)
        print("win 0%    ->", await pg.text_content("#slotRes"), "| odds label:", await pg.text_content("#slotOdds"))
        await pg.click(".moods .chip >> text=Disco"); await pg.wait_for_timeout(500)
        print("party chip selected:", await pg.eval_on_selector_all(".moods .chip.sel", "els => els.map(e => e.textContent)"))
        await pg.click("#partyStop"); await pg.wait_for_timeout(500)
        log = await pg.inner_text("#log")
        print("console lines:", [l for l in log.splitlines() if "JACKPOT" in l or "PARTY" in l or "STOP" in l])
        print("page errors:", errs or "none")
        await b.close()
asyncio.run(main())
