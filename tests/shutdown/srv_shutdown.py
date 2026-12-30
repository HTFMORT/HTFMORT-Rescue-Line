# The real server with the simulated robot, but it believes it is the real Pi. sudo is replaced: it is only written down, nothing is switched off.
# srv_shutdown.py <mode ok|denied> <server arguments>
import asyncio, copy, pathlib, sys, time
mode = sys.argv.pop(1); sys.path.insert(0, str(pathlib.Path.cwd()))
import server
LOG = pathlib.Path("calls.log"); LOG.write_text("")
real = asyncio.create_subprocess_exec
class P:
    returncode = 0 if mode == "ok" else 1
    async def communicate(self): return b"", b"" if mode == "ok" else b"sudo: a password is required"
async def fake(*a, **k):
    if a[0] != "sudo": return await real(*a, **k)
    with LOG.open("a") as f: f.write(f"{time.time()} {' '.join(a)}\n")
    return P()
asyncio.create_subprocess_exec = fake
rq = server.SimLink.request
async def request(self, cmd, retries=2):
    if not cmd.startswith(("PING", "TELEM", "INFO")):
        with LOG.open("a") as f: f.write(f"{time.time()} stm {cmd}\n")
    return await rq(self, cmd, retries)
server.SimLink.request = request
st = server.Panel.start_link
async def start(self, app):
    await st(self, app)
    if mode != "sim": self.args = copy.copy(self.args); self.args.sim = False
server.Panel.start_link = start
server.main()
