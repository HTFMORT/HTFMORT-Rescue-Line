import asyncio, sys, importlib.util
src = sys.argv[1]
spec = importlib.util.spec_from_file_location("collect", src); m = importlib.util.module_from_spec(spec); sys.modules["collect"] = m; spec.loader.exec_module(m)
sys.argv = sys.argv[:1]
import sim
async def run(gain, bearing):
    w = sim.World(gain); w.bearing = bearing; p = sim.P(w)
    async def tick():
        while True: w.step(); await asyncio.sleep(0.005)
    tk = asyncio.ensure_future(tick())
    c = m.Collector(p); ok, why = await c.start(1, "approach"); assert ok, why
    while c.active(): await asyncio.sleep(0.05)
    tk.cancel()
    print(f"  gain {gain} bearing {bearing}: {c.state}: {c.msg!r}, turn power {c.learned.get('turn_pct')}%")
for g, b in ((20, -24), (50, -22), (50, 20), (80, -22), (150, -20)):
    asyncio.run(run(g, b))
