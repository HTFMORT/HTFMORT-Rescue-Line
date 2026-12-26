import sys, os, time, glob, shutil, importlib, logging
os.environ["PATH"] = "/tmp/spk/bin:" + os.environ["PATH"]
sys.path.insert(0, "/tmp/spk" if sys.argv[1] == "audio_old" else "/path/to/repo/pi")
logging.basicConfig(level=logging.WARNING, format="      log: %(message)s")
A = importlib.import_module(sys.argv[1]); S = "/tmp/spk/st/"
def st(*on):
    os.makedirs(S, exist_ok=True)
    for f in ("card", "busy", "dies"):
        p = S + f
        open(p, "w").close() if f in on else (os.path.exists(p) and os.unlink(p))
def new():
    shutil.rmtree(S, ignore_errors=True)
def heard():
    return round(sum(os.path.getsize(f) for f in glob.glob(S + "out_*.raw")) / 176400, 2)
new(); st("card", "busy")                       # the Pi has just started, the desktop is still holding the card
p = A.Player({"volume": 40}, folder="/tmp/spk/music"); time.sleep(.3)
print("  card found at the start:", bool(p.dev)); print("  the face says its first sentence (card busy):", p.speak("Good morning.", "happy")); time.sleep(3)
st("card"); print("  card is free again")
for s in (1, 6, 20):
    time.sleep(s if s == 1 else 5); print(f"  a later sentence: {'spoken' if p.speak('Hello you.', 'happy') else 'SILENT'}   page: {'ready' if p.info()['ok'] else 'not ready, ' + p.info()['why']}")
time.sleep(2); print("  seconds of sound heard:", heard()); p.close()
