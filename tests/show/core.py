"""core.dll from Python: the robot's screen and LEDs. c = Core(); c.line("FM ..."); c.run(33); c.rgb() -> 240x320x3, c.led(n, bright) -> n x 3"""
import ctypes, os, sys, numpy as np
class Core:
    def __init__(s, dll=os.path.join(os.path.dirname(os.path.abspath(__file__)), "core.dll")):
        d = s.d = ctypes.CDLL(dll); d.textbuf.restype = d.screen.restype = d.leds.restype = ctypes.c_void_p; s.t = d.textbuf(); d.start()
    def line(s, l, face=False):
        b = l.encode()[:2047] + b"\0"; ctypes.memmove(s.t, b, len(b)); (s.d.face_line if face else s.d.line)()
    def run(s, ms): s.d.run(int(ms))
    def rgb(s): return np.ctypeslib.as_array(ctypes.cast(s.d.screen(), ctypes.POINTER(ctypes.c_uint8)), (240, 320, 4))[..., :3].copy()
    def led(s, n=120, bright=150): return np.ctypeslib.as_array(ctypes.cast(s.d.leds(n, bright), ctypes.POINTER(ctypes.c_uint8)), (n, 3)).copy()
    def info(s, k): return s.d.info(k)
