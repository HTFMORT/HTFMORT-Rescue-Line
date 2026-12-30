import asyncio, json, aiohttp
async def main():
    async with aiohttp.ClientSession() as s:
        async with s.ws_connect("http://127.0.0.1:8091/ws") as ws:
            n = 0; pend = {}; line = {}
            async def rx():
                async for m in ws:
                    d = json.loads(m.data)
                    if d["type"] == "reply" and d.get("id") in pend: pend.pop(d["id"]).set_result(d)
                    if d["type"] == "vision": line.update(d.get("line") or {})
            t = asyncio.ensure_future(rx())
            async def call(**kw):
                nonlocal n; n += 1; f = asyncio.get_running_loop().create_future(); pend[n] = f
                await ws.send_str(json.dumps({"id": n, **kw})); return await asyncio.wait_for(f, 10)
            print(await call(op="sim_reset", scenario="f_tour"))
            print(await call(cmd="SIMDIP 1 1")); await asyncio.sleep(2.5); print("dip on ->", line.get("state"), line.get("source"))
            print(await call(op="lock", target=1)); 
            print(await call(cmd="SIMDIP 1 0")); await asyncio.sleep(1); print("dip off ->", line.get("state"), line.get("msg"))
            print(await call(op="run_start", mode="line")); await asyncio.sleep(2); print("run ->", line.get("state"))
            print(await call(cmd="ESTOP")); await asyncio.sleep(1); print("estop ->", line.get("state"), line.get("msg"), "t", line.get("t"))
            await asyncio.sleep(1.5); print("t frozen?", line.get("t"))
            t.cancel()
asyncio.run(main())
