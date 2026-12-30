"""python simcollect.py <pi folder> <finder>: the whole server with the simulated robot collects the 3 balls"""
import asyncio, json, shutil, sys, time, types, logging, os, tempfile
sys.path.insert(0, sys.argv[1]); import server
async def main():
    cfgp = tempfile.mkdtemp() + "/config.json"; c = json.load(open(sys.argv[1] + "/config.json"))
    for k, v in c["poses"].items(): v["taught"] = True
    c["vision"]["finder"] = sys.argv[2]; json.dump(c, open(cfgp, "w"))
    p = server.Panel(types.SimpleNamespace(sim=True, no_camera=False, fake_camera=False, sim_spin_min=0.0, config=cfgp, port=None, baud=0))
    await p.start_link({})
    for _ in range(80):
        if p.vision and p.vision.snapshot(): break
        await asyncio.sleep(0.1)
    print(p.vision.finder_info() if hasattr(p.vision, "finder_info") else "old")
    await p.link.request("ARM 1"); p.world.reset("pickup"); await asyncio.sleep(2.0)
    print("teach", await p.op({"op": "teach_pickup"}))
    p.world.reset("spread"); await asyncio.sleep(1.5)
    print("sees", [(t["color"], t["dist"], t["diam"], t["src"]) for t in p.vision.targets()[0]])
    done = 0; t0 = time.time()
    while time.time() - t0 < 100 and done < 3:
        tg = p.vision.targets()[0]
        if not tg: await p.link.request("TURN 30"); await asyncio.sleep(1.2); continue
        ok, why = await p.collector.start(tg[0]["id"], "collect"); t1 = time.time()
        while ok and p.collector.active(): await asyncio.sleep(0.05)
        print(f"  {tg[0]['color']} at {tg[0]['dist']} mm: {p.collector.state} {p.collector.msg} {why} {time.time()-t1:.1f} s")
        if not ok: await p.link.request("TURN 30"); await asyncio.sleep(1.2)
        n = p.world.carried
        if n > done: done = n
        await asyncio.sleep(0.8)
    print(f"RESULT collected {done} of 3 in {time.time()-t0:.0f} s, vision {p.vision.proc_ms:.0f} ms"); os._exit(0)
async def OP(p, r):
    for n in ("op", "do_op", "handle", "_op", "run_op"):
        if hasattr(p, n): return await getattr(p, n)(r)
logging.basicConfig(level=logging.WARNING); asyncio.run(main())
