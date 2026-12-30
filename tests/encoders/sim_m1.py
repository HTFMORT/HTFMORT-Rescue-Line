# server.py --sim, but the encoders like on the real robot: M1 counts down driving forward, M2 stays at 0, all start at 0 again after a power cut.
# sim_m1.py <pi folder> <port>. A file DEAD in the current folder = M1 comes off, a file BOTH = both encoders count, M1 up driving forward.
import os, sys
pi, port = os.path.abspath(sys.argv[1]), sys.argv[2]; work = os.getcwd(); sys.path.insert(0, pi); os.chdir(pi)
import server
old, st = server.SimLink._tel, {"n": 0.0, "last": 0.0, "off": 0}
def tel(self):
    t = old(self); e = self.enc[0]
    if not t["yb"]: st["off"] = 1                                        # the page still gets the last value, like from the firmware
    elif st["off"]: st["off"], st["n"] = 0, 0.0
    if t["yb"] and not os.path.exists(os.path.join(work, "DEAD")): st["n"] -= e - st["last"]
    st["last"] = e; t["enc"] = [int(st["n"]), 0, 0, 0]
    if os.path.exists(os.path.join(work, "BOTH")): t["enc"] = [int(self.enc[0]) + 7000, int(self.enc[1]) - 9000, 0, 0]
    return t
server.SimLink._tel = tel
sys.argv = ["server.py", "--sim", "--http", port]; server.main()
