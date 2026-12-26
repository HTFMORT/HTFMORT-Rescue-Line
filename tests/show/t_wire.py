# how long a command waits behind the song show: the server's own writer on a pretend port (92 kB/s, 4 or 16 kB waiting room as in Linux). t_wire.py <pi folder> <music folder>
import sys, os, time, threading, queue, collections, pathlib, json; sys.dont_write_bytecode = True; os.chdir(sys.argv[1]); sys.path.insert(0, sys.argv[1]); import server, shows, beats
class Port:
    def __init__(s, room): s.room, s.end, s.log = room, time.perf_counter(), []
    @property
    def out_waiting(s): return max(0, int((s.end - time.perf_counter()) * 92160))
    def write(s, b):
        while s.out_waiting + len(b) > s.room and s.out_waiting: time.sleep(.0005)
        s.end = max(s.end, time.perf_counter()) + len(b) / 92160; s.log.append((s.end, b[:14].decode()))
M = pathlib.Path(sys.argv[2]); d = beats.load(next((M / "beats").glob("f_*.npz"))); L = json.loads((M / "beats/looks.json").read_text()); d["dance"], d["palette"] = L[next(k for k in L if k[0] == "f")]
song = sys.argv[3] if len(sys.argv) > 3 else "song"; h = json.loads((M / f"shows/{song}.json").read_text("utf-8")); h.update(mix=3, look="scenes" if song == "song" else "video", offset=0); s = shows.Show(h, d, M / "shows" / h["bin"]); new = hasattr(server.SerialLink, "drop_later")
for room in (4096, 16384):
    k = object.__new__(server.SerialLink); k.ser = Port(room); k.wq = queue.Queue(); k.parts = collections.deque(); threading.Thread(target=k._writer, daemon=True).start(); r = shows.Runner(); T = {}; F = {}; t0 = time.perf_counter(); n = 0; q = 0
    while (t := time.perf_counter() - t0) < 14:
        if t >= q * .05:
            q += 1; a, b = r.lines(time.monotonic(), "k", d, (15 if song == "song" else 1) + t, True, 70, s)
            for l in b: k.send_later(l); F[l[:14]] = time.perf_counter()
            for l in a:
                if new and l.startswith("FZ "): k.send_later(l)
                else: k.send_line(l)
                if l.startswith("FZ "): F[l[:14]] = time.perf_counter()
        if t >= n * .023: T[f"CMD {n}"] = time.perf_counter(); k.send_line(f"CMD {n} DRIVE 20 20"); n += 1
        time.sleep(.001)
    time.sleep(.5); W = [1000 * (e - T[" ".join(b.split()[:2])]) for e, b in k.ser.log if b.startswith("CMD") and " ".join(b.split()[:2]) in T]; W.sort(); G = [e for e, b in k.ser.log if b in F]
    print("new" if new else "old", f"room {room//1024} kB: a command is out after {W[len(W)//2]:.0f} ms (middle), 99 of 100 {W[int(len(W)*.99)]:.0f} ms, worst {W[-1]:.0f} ms | show lines sent {len(G)} of {len(F)}, latest {max(1000*(e-F[b]) for e,b in k.ser.log if b in F):.0f} ms late", flush=True)
os._exit(0)
