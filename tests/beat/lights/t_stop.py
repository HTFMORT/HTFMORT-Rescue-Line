import asyncio, sys, time, types, random, threading, queue, os, re
sys.path.insert(0, sys.argv[1]); sys.path.append(sys.argv[2])
fake = types.ModuleType("serial")
class Serial:
    """loss: part of the time the STM32 hears nothing. The answers come back whole."""
    loss = 0.0; dead = False
    def __init__(self, *a, **k): self.out = queue.Queue(); self.buf = b""; self.stops = []; self.t = time.monotonic(); Serial.me = self; self.rng = random.Random(1)
    def deaf(self, t): return (t * 1000 + 11.3) % 33.3 < 33.3 * Serial.loss
    def write(self, data):
        t = time.monotonic()
        for i, c in enumerate(data):
            if not self.deaf(t + i * 10.85e-6): self.buf += bytes([c])
        time.sleep(len(data) * 10.85e-6)
        while b"\n" in self.buf:
            line, self.buf = self.buf.split(b"\n", 1); s = line.decode(errors="replace")
            if Serial.dead: continue
            star = s.rfind("*"); good = star >= 0 and len(s) == star + 3
            if good:
                cs = 0
                for ch in s[:star]: cs ^= ord(ch)
                good = ("%02X" % cs) == s[star + 1:]
            if "ESTOP*" in s: self.stops.append(time.monotonic())
            m = re.match(r"@(\d+) ", s)
            threading.Timer(0.006, self.out.put, [(f"OK @{m[1]}\n" if good and m else "ERR CRC\n" if star >= 0 else "ERR UNKNOWN_OR_BAD_ARGS\n").encode()]).start() if star >= 0 or not s.startswith("F") else None
    def read(self, n):
        try: return self.out.get(timeout=.05)
        except queue.Empty: return b""
fake.Serial = Serial; sys.modules["serial"] = fake
import logging, server; logging.disable(logging.CRITICAL)
async def main():
    log = []; L = server.SerialLink("x", 921600, log.append); S = Serial.me; bad = 0
    old = getattr(L, "fire", None)
    for loss in (0, .11, .3, .6):
        Serial.loss = loss; got = []; oks = 0; first = 0; N = 60
        for k in range(N):
            for j in range(3): L.send_line("FV 0123abcd")
            n = len(S.stops); t = time.monotonic()
            if old: old("ESTOP"); await asyncio.sleep(.06); oks += len(S.stops) > n
            else: ok, _ = await L.estop(); oks += ok
            if len(S.stops) > n: got.append((S.stops[n] - t) * 1000)
            await asyncio.sleep(random.uniform(.001, .012))
        print(f"{'old' if old else 'new'}: the STM32 is deaf {loss * 100:.0f} % of the time: {len(got)} of {N} STOPs arrived, on average after {sum(got) / max(1, len(got)):.0f} ms, slowest {max(got, default=0):.0f} ms, confirmed {oks}")
        bad += not old and (len(got) < N or oks < N)
    if not old:
        Serial.dead = True; t = time.monotonic(); r = await L.estop(1.0); print("no STM32:", r, "after %.1f s, nothing left waiting: %s" % (time.monotonic() - t, not [p for p in L.pending]))
        Serial.dead = False; Serial.loss = 0
        lock = asyncio.ensure_future(L.request("SCAN")); t = time.monotonic(); n = len(S.stops); await L.estop(); print("while another command waits: %.0f ms" % ((S.stops[n] - t) * 1000)); await lock
    print("FAILED" if bad else "all fine"); os._exit(bad)
asyncio.run(main())
