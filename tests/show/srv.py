# server.py with everything that goes to the (simulated) STM32 written into sent.log; a file called RUN = "a run is on". Started by t_page.py
import sys, os, time, pathlib; sys.path.insert(0, os.getcwd()); import server
f = open("sent.log", "w", encoding="utf-8"); L = server.SimLink; a, b = L.send_line, L.send_later
def line(s, t): f.write(f"{time.time():.3f} {t[:60]}\n"); f.flush(); return a(s, t)
def later(s, t): f.write(f"{time.time():.3f} {t[:30]}\n"); f.flush(); return b(s, t)
L.send_line, L.send_later = line, later
P = next(v for v in vars(server).values() if isinstance(v, type) and hasattr(v, "face_lines")); i = P.face_lines
async def fl(self): o = self.liner.active; self.liner.active = lambda: o() or os.path.exists("RUN"); return await i(self)
P.face_lines = fl; import shows; h = shows.http; MB = lambda: os.path.exists("RUN")
shows.http = lambda r, s, busy: h(r, s, lambda: busy() or MB())
mp = P.music_put
async def put(self, r): o = self.liner.active; self.liner.active = lambda: o() or MB(); return await mp(self, r)
P.music_put = put; server.main()
