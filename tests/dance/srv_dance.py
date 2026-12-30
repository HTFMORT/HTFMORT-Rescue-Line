# server.py --sim with every command and the motor output written to sent.log (time, command) and out.log (time, left, right, shoulder, armed)
import sys, os, time, asyncio; sys.path.insert(0, os.getcwd()); import server
f = open("sent.log", "w"); g = open("out.log", "w"); L = server.SimLink; rq, run = L.request, L._run
async def request(s, c, retries=2):
    f.write(f"{time.time():.3f} {c}\n"); f.flush()
    if os.path.exists("DEAD"): await asyncio.sleep(.2); return None, "TIMEOUT"
    return await rq(s, c, retries)
async def _run(s):
    async def w():
        while True: g.write(f"{time.time():.3f} {s.out[0]:.1f} {s.out[1]:.1f} {s.sv[s.ch[0]]} {s.relays[0]} {s.sv[7]} {s.sv[4]} {s.imu_yaw():.1f}\n"); g.flush(); await asyncio.sleep(.01)
    asyncio.ensure_future(w()); await run(s)
L.request, L._run = request, _run; tl = L._tel
def tel(s):
    d = tl(s)
    if os.path.exists("VB"): d["vb"] = int(open("VB").read())
    if os.path.exists("TILT"): d["imu"]["pit"] = 400
    if os.path.exists("AMPS"): d["srv"]["ma"] = int(open("AMPS").read())
    return d
L._tel = tel; server.main()
