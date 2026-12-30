"""server.py as on the robot (real serial link), with a simulated camera and a speaker that only counts. Started by both.py in a copy of the pi folder."""
import sys, os, math; sys.path.insert(0, os.getcwd()); import server, audio
P0 = audio.Player.__init__
def init(self, cfg, changed=lambda: None, sim=False, **k): P0(self, cfg, changed=changed, sim=True, **k)
audio.Player.__init__ = init
P = server.Panel; op0 = P.op
async def op(self, req):
    if req.get("op") == "t_pose":                        # robot somewhere on the simulated field: x, y mm, degrees
        with self.world.lock: self.world.x, self.world.y, self.world.yaw = req["x"] / 1000, req["y"] / 1000, math.radians(req.get("yaw", 0)); self.world.link.sv[self.servo_ch("cam_tilt")] = 120
        return True, ""
    if req.get("op") == "t_mute": self.audio.dev = None if req["on"] else "sim"; return True, ""
    if req.get("op") == "t_dead": P.jackpot_play = (lambda s, which="win": _no()) if req["on"] else J0; return True, ""
    if req.get("op") == "t_slow": P.jackpot_play = _late if req["on"] else J0; return True, ""
    if req.get("op") == "t_info": t = self.audio.track; return True, server.json.dumps({"track": t and t["id"], "paused": self.audio.paused, "jack": self.jackpot_song(), "poses": self.pose_values(), "stats": self.link.stats})
    return await op0(self, req)
async def _no(): pass
async def _late(self, which="win"): await server.asyncio.sleep(3.6); return await J0(self, which)
J0 = P.jackpot_play; P.op = op; server.main()
