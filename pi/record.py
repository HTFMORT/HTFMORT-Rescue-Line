"""Records every line run by itself, so it can be watched and analysed afterwards without filming the screen.

pi/logs/line_<date>/rec.mjpg = camera picture + map as on the Line page (with the purple steering target),
rec_fps pictures a second, each with its time in the run (X-T, the same clock as the t column of the run's csv).
pi/logs/line_<date>/settings.json = the line settings of that run.

It runs in its own low-priority thread and only takes the picture that is there anyway: when the Pi is busy it
leaves pictures out, the line following never waits for it. Only recordings (rec.mjpg) are ever deleted, the
oldest first: when all together pass rec_max_mb, or when the card gets full. Logs and pictures stay."""
import json
import logging
import os
import pathlib
import shutil
import threading
import time

log = logging.getLogger("record")
HERE = pathlib.Path(__file__).resolve().parent
KEEP_FREE_MB = 1500        # always leave this much of the card free
ONE_RUN_MB = 700           # one forgotten run can't fill everything (~20 minutes)


def make_room(d, max_mb, skip=None):
    """Delete the oldest recordings until the limits are met. False: the card is too full to record."""
    recs = sorted((f for f in pathlib.Path(d).glob("line_*/rec.mjpg") if f != skip), key=lambda f: f.parent.name)
    size = {f: f.stat().st_size / 1e6 for f in recs}
    total = sum(size.values())
    while recs and (total > max_mb or shutil.disk_usage(d).free / 1e6 < KEEP_FREE_MB):
        f = recs.pop(0)
        f.unlink()
        total -= size[f]
        log.info("old recording deleted: %s", f)
    return shutil.disk_usage(d).free / 1e6 >= KEEP_FREE_MB


class Recorder:
    def __init__(self, liner):
        self.r = liner
        self.quit = None                                      # one per run, so two quick runs can't mix

    def start(self):
        r = self.r
        self.stop()
        if not r.p.vision or not r.c.get("record", True):
            return
        self.quit = threading.Event()
        threading.Thread(target=self._run, args=(self.quit, r.run_name, r.t0, dict(r.c)), daemon=True).start()

    def stop(self):
        if self.quit:
            self.quit.set()

    def _run(self, quit, name, t0, c):
        try:                                                  # Linux: this thread only, after everything else
            os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)
        except (AttributeError, OSError):
            pass
        try:
            self._record(quit, name, t0, c)
        except Exception as e:
            log.warning("recording: %s", e)

    def _record(self, quit, name, t0, c):
        import cv2
        import numpy as np
        d = HERE / "logs"
        (d / name).mkdir(parents=True, exist_ok=True)
        (d / name / "settings.json").write_text(json.dumps(c, indent=1, default=str), encoding="utf-8")
        max_mb = float(c.get("rec_max_mb", 2000))
        if not make_room(d, max_mb):
            log.warning("card nearly full: this run is not recorded")
            return
        r, v = self.r, self.r.p.vision
        period = 1.0 / max(1.0, min(15.0, float(c.get("rec_fps", 8))))
        q = [cv2.IMWRITE_JPEG_QUALITY, 70]
        m = None
        path, seq, size, check = d / name / "rec.mjpg", None, 0, time.time()
        with open(path, "wb") as f:
            while not quit.is_set():
                t = time.time()
                s = v.snapshot()
                if s is None or s["seq"] == seq:
                    time.sleep(0.02)
                    continue
                seq = s["seq"]
                cam = s["bgr"]
                h, w = cam.shape[:2]
                if s.get("line") is not None:
                    try:
                        m = v.line.render({"hud": r.hud(), "target": r.target}, scale=3)
                    except Exception as e:                    # the map is being changed right now: next picture
                        log.debug("map not drawn: %s", e)
                        continue
                elif m is None:                               # evacuation zone: no map there, the last one stays
                    m = np.zeros((h, w // 2, 3), np.uint8)
                m = cv2.resize(m, (int(m.shape[1] * h / m.shape[0]), h), interpolation=cv2.INTER_LINEAR)
                jpg = cv2.imencode(".jpg", np.hstack([cam, m]), q)[1].tobytes()
                head = f"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: {len(jpg)}\r\nX-T: {s['t'] - t0:.3f}\r\n\r\n"
                f.write(head.encode() + jpg + b"\r\n")
                size += len(jpg)
                if t - check > 5:
                    check = t
                    f.flush()
                    if size / 1e6 > ONE_RUN_MB or shutil.disk_usage(d).free / 1e6 < KEEP_FREE_MB:
                        log.warning("recording stopped: %.0f MB, card limit", size / 1e6)
                        break
                time.sleep(max(0.005, period - (time.time() - t)))
        make_room(d, max_mb, skip=path)


PLAYER = """<!DOCTYPE html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width">
<title>HTFMORT run</title><style>
@font-face{font-family:CP;font-weight:600;src:url(/game/chakra-petch-latin-600-normal.woff2)}
body{font:600 15px CP,system-ui;margin:16px;background:#12060a;color:#f3e9e2;max-width:1200px}
a{color:#3fe6d4}img{width:100%;display:block;background:#000;min-height:120px}
.row{display:flex;gap:10px;align-items:center;margin:12px 0;flex-wrap:wrap}
button{font:inherit;color:#12060a;background:#f7b733;border:0;padding:10px 16px;min-width:88px}
button.s{background:#3a1520;color:#f3e9e2;min-width:56px}input{flex:1;min-width:180px;accent-color:#ff2f55}
#log{white-space:pre-wrap;line-height:1.5}</style>
<h2 id=h></h2><img id=v alt="camera picture and map"><div class=row><button id=p>Play</button>
<button class=s id=b>&lt;</button><button class=s id=f>&gt;</button><button class=s id=x>1x</button>
<input id=s type=range min=0 max=0 value=0 aria-label="time"><span id=t></span></div><div id=log>loading ...</div>
<p><a id=csv>csv</a> &nbsp; <a id=set>settings of this run</a> &nbsp; <a href=/logs>all runs</a></p><script>
const run=location.pathname.split("/")[2],$=i=>document.getElementById(i),F=[];let L=[],i=0,on=false,sp=1,url;
$("h").textContent=run;$("csv").href="/logs/"+run+".csv";$("set").href="/logs/"+run+"/settings.json";
function row(l){const o=[];let c="",q=false;for(const ch of l){if(ch=='"')q=!q;else if(ch==","&&!q){o.push(c);c=""}else c+=ch}o.push(c);return o}
function show(k){if(!F.length)return;i=Math.max(0,Math.min(F.length-1,k));const o=url;url=URL.createObjectURL(F[i].b);$("v").src=url;if(o)setTimeout(()=>URL.revokeObjectURL(o),500);
 $("s").value=i;$("t").textContent=F[i].t.toFixed(1)+" s";let r=null,m="";for(const e of L){if(+e.t>F[i].t)break;r=e;if(e.msg)m=e.t+" s  "+e.msg}
 $("log").textContent=r?`${r.state} (${r.event})   driven ${r.travel} mm   heading ${r.yaw}   tracks ${r.l} / ${r.r}   steering angle ${r.alpha||"-"}${r.vb?"   battery "+r.vb+" V":""}\\n${m}`:""}
function play(){if(!on)return;if(i>=F.length-1){on=false;$("p").textContent="Play";return}const d=(F[i+1].t-F[i].t)*1000/sp;setTimeout(()=>{if(on){show(i+1);play()}},Math.max(10,Math.min(1000,d)))}
$("p").onclick=()=>{on=!on;$("p").textContent=on?"Pause":"Play";if(on){if(i>=F.length-1)show(0);play()}};
$("b").onclick=()=>show(i-1);$("f").onclick=()=>show(i+1);$("s").oninput=e=>show(+e.target.value);
$("x").onclick=()=>{sp=sp==1?2:sp==2?.25:sp==.25?.5:1;$("x").textContent=sp+"x"};
(async()=>{try{const c=await fetch("/logs/"+run+".csv");if(c.ok){const T=(await c.text()).trim().split(/\\r?\\n/).map(row),H=T.shift();L=T.map(r=>Object.fromEntries(H.map((h,k)=>[h,r[k]])))}
 const r=await fetch("rec.mjpg");if(!r.ok)throw Error("no recording of this run");const B=new Uint8Array(await r.arrayBuffer()),D=new TextDecoder("latin1");let p=0;
 while(p<B.length){let e=p;while(e<B.length&&e<p+400&&!(B[e]==13&&B[e+1]==10&&B[e+2]==13&&B[e+3]==10))e++;const h=D.decode(B.subarray(p,e)),n=/Content-Length: (\\d+)/.exec(h),t=/X-T: ([-\\d.]+)/.exec(h);
  if(!n||!t||e+4+ +n[1]>B.length)break;F.push({t:+t[1],b:new Blob([B.subarray(e+4,e+4+ +n[1])],{type:"image/jpeg"})});p=e+4+ +n[1]+2}
 $("s").max=F.length-1;show(0)}catch(e){$("log").textContent=e.message}})()
</script></html>"""
