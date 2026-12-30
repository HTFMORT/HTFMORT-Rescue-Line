import asyncio
from playwright.async_api import async_playwright
JS = """(n) => {
  const t = []; for (let i = 0; i < n; i++) t.push({id: 10 + i, x: .3 + .05 * i, y: .5, r: 30, dist: 400 + i * 50, color: "blue", src: "shape", cover: .8, diam: 54, depth: true});
  const long = n % 2 ? "turn pulse 300 ms at 40%, the ball is still far on the left side of the picture, waiting for the next frame" : "idle";
  renderVision({cam: {ok: true, fps: 20}, targets: t, collect: {state: n % 2 ? "approach" : "idle", msg: long, locked: n ? 10 : null,
                err: n % 2 ? {u: -0.123, mm: 456, turn_pct: 40, fwd_pct: 30} : null}});
  const r = document.querySelector("#pad").getBoundingClientRect(); return Math.round(r.top + window.scrollY);
}"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for name in ("old", "new"):
            for vw in (1300, 420):
                pg = await b.new_page(viewport={"width": vw, "height": 900})
                errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
                await pg.goto(f"file:///tmp/pagetest/{name}.html"); await pg.wait_for_timeout(300)
                ys = [await pg.evaluate(JS, n) for n in (0, 1, 3, 6, 2, 0, 5)]
                print(f"  {name} page, {vw}px wide: drive pad top at {ys} -> moves {max(ys) - min(ys)} px", "| errors:" if errs else "", *errs[:2])
                await pg.close()
        await b.close()
asyncio.run(main())
