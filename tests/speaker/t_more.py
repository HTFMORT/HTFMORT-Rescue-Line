import sys, os, time, glob, shutil, logging, threading, wave
os.environ["PATH"] = "/tmp/spk/bin:" + os.environ["PATH"]
sys.path.insert(0, "/tmp/spk" if sys.argv[1] == "audio_old" else "/path/to/repo/pi")
logging.basicConfig(level=logging.CRITICAL)
import importlib, numpy as np
A = importlib.import_module(sys.argv[1]); S = "/tmp/spk/st/"
def st(*on):
    os.makedirs(S, exist_ok=True)
    for f in ("card", "busy", "dies"):
        p = S + f
        open(p, "w").close() if f in on else (os.path.exists(p) and os.unlink(p))
def new(*on):
    shutil.rmtree(S, ignore_errors=True); st(*on); return A.Player({"volume": 40}, folder="/tmp/spk/music")
def raw():
    f = sorted(glob.glob(S + "out_*.raw"), key=os.path.getsize)
    return np.fromfile(f[-1], np.int16)[::2] if f else np.zeros(0, np.int16)
def trim(x):
    k = np.nonzero(x)[0]; return x[k[0]:k[-1] + 1] if len(k) else x[:0]
def cmpx(a, b):
    n = min(len(a), len(b)); return f"{len(a)/44100:.2f} s, " + ("identical to the clean one" if len(a) == len(b) and n and np.array_equal(a, b) else f"DIFFERENT (clean {len(b)/44100:.2f} s, first difference at {np.argmax(a[:n] != b[:n]) if n and not np.array_equal(a[:n], b[:n]) else n})")
os.makedirs("/tmp/spk/music", exist_ok=True); r = np.random.default_rng(3)
with wave.open("/tmp/spk/music/Song.wav", "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100); w.writeframes((r.uniform(-9000, 9000, 44100 * 3)).astype("<i2").tobytes())
# clean references
p = new("card"); p.sound("Test"); time.sleep(4.6); ref = trim(raw()); p.close()
p = new("card"); p.play("file", "Song"); time.sleep(5.2); refs = trim(raw()); p.close(); print("  clean: test tone %.2f s, song %.2f s" % (len(ref) / 44100, len(refs) / 44100))
p = new("card", "busy"); p.sound("Test"); time.sleep(3); st("card"); time.sleep(5.6); print("  test tone, card busy for the first 3 s:", cmpx(trim(raw()), ref)); p.close()
p = new("card", "busy"); p.play("file", "Song"); time.sleep(3); st("card"); time.sleep(6); print("  song, card busy for the first 3 s:     ", cmpx(trim(raw()), refs)); p.close()
p = new(); a = p.speak("Hi.", "happy"); time.sleep(2); st("card"); time.sleep(6); print("  driver 2 s late, nobody touches the page: card", "found" if p.dev else "NOT found", "| voice", "works" if p.speak("Hi.", "happy") else "SILENT"); p.close()
p = new("card", "busy"); t = time.process_time(); p.sound("Test"); time.sleep(10); i = p.info(); print("  busy for ever: ok =", i["ok"], "| why:", i["why"], "| note:", i.get("note"), "| CPU %.2f s in 10 s" % (time.process_time() - t), "| threads", threading.active_count()); p.close()
p = new("card"); p.play("file", "Song"); time.sleep(1.8); st("card", "dies"); time.sleep(1.5); i = p.info(); print("  card dies in the middle of a song: ok =", i["ok"], "| playing:", bool(i["now"]), "| why:", i["why"]); st("card"); time.sleep(6.5); print("     and 6 s later the voice", "works" if p.speak("Hi.", "happy") else "is SILENT"); time.sleep(1.5); p.close()
p = new("card"); p.play("file", "Song"); time.sleep(.6); p.sound("Laser"); time.sleep(.5); p.pause(True); time.sleep(.5); p.pause(False); time.sleep(.5); p.stop(); time.sleep(1.4); print("  play, sound on top, pause, go on, stop: ok =", p.info()["ok"], "| note:", repr(p.info().get("note"))); p.close()
