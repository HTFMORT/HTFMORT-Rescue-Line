"""
What the robot notices through its camera while it has nothing to do. Only for the face on its screen and its
little voice: no picture is kept or sent, and nobody is recognised. All it knows is "a face, here, this big".

It works a few times a second in its own thread and only while the robot is idle: during a run or a pick-up it
does nothing at all, so the line follower never has to share the processor with it.

  Eyes      finds: brightness, movement, a waving hand, something close (depth), big colours, a black line,
            faces    (models/yunet.onnx,   MIT licence, (c) Shiqi Yu)
            things   (models/nanodet.onnx, Apache 2.0, from OpenCV Zoo: 80 everyday things)
  Mind      decides what to make of it: one reaction at a time, never the same one again and again
  Watcher   the thread; sends the lines to the face (firmware face.cpp):
            FG <x> <y> <strength>                       the eyes go there
            FX <look> <ms> <effects> [#rrggbb] [text]   a reaction (effects: letters, see FX in face.cpp)
            FL <brightness 0..100> <1 = winter>

Want other sentences? They are all in LINES and THINGS below. At most 36 letters, without accents.
"""
import collections
import logging
import pathlib
import random
import re
import threading
import time
import unicodedata

import cv2
import numpy as np

log = logging.getLogger("see")
HERE = pathlib.Path(__file__).resolve().parent
DEFAULTS = {"see": True, "things": True, "chatter": True, "voice": True}

# look, milliseconds, effects, sentences.   Effects: h hearts, s sparks, c confetti, w sweat, q question mark, b "!",
# n nods, k shakes its head, j jumps, t trembles, u blushes, i head to one side, l looks at it, f flinches, x cross-eyed,
# e big eyes, g tongue, d sunglasses, a moustache, o winks, m notes, z zzz, v doesn't blink, =HI letters in the eyes
LINES = {
    "hello": ("happy", 2600, "lu", ["Oh, a face! Hi!", "Hello, human.", "Hi! I was just thinking.", "Somebody! Finally."]),
    "hello2": ("stars", 2600, "lj", ["Two of you! Party?", "An audience!", "So many eyes."]),
    "bye": ("down", 2200, "", ["Bye. I'll guard the table.", "Gone again. Fine.", "Bye! Bring a ball next time."]),
    "bigface": ("surprised", 2200, "xu", ["That's very close.", "I can count your eyelashes.", "Personal space?"]),
    "stare": ("calm", 6000, "vl", ["Staring contest. Go."]),
    "stare_lost": ("sad", 2600, "w", ["You win. My eyes hurt.", "How do you do that?"]),
    "stare_won": ("smug", 2600, "", ["Ha! I win.", "You blinked. I saw it."]),
    "wave": ("money", 2400, "nc=HI", ["Hi! Hi! Hi!", "Hello there!", "I'd wave back. Wrong arm."]),
    "startle": ("scared", 1700, "f", ["WOAH!", "Too close!", "Careful, that's my face!", "Hey! Slowly!"]),
    "boop": ("surprised", 2000, "xu", ["Boop.", "That's my nose.", "I can smell that.", "Fingerprints!"]),
    "inspect": ("curious", 2600, "ilq", ["What is this?", "Can I eat it?", "Hmm. Interesting.", "Is that for me?"]),
    "dark": ("worried", 2600, "tq", ["Who turned off the light?", "Hey! I can't see!", "Hello? Anybody?"]),
    "peek": ("laugh", 2000, "j", ["There you are!", "Peekaboo!", "Ha! Do it again!"]),
    "light": ("ouch", 1700, "", ["Ah! Light!", "Too bright, too bright."]),
    "night": ("sleepy", 3000, "z", ["If it's night, I'll sleep.", "Good night, then."]),
    "line": ("brave", 2400, "j", ["Is that my line?", "A line! Put me on it!", "I know this one. I follow it."]),
    "carried": ("whee", 1800, "", ["Where are we going?", "I'm flying!", "New view. I like it."]),
    "person": ("curious", 2300, "il", ["Somebody is there.", "I see legs. Whose legs?", "Who goes there?"]),
    "balls": ("stars", 2600, "sl", ["{n} balls! Is it my birthday?", "{n} at once! Which one first?", "{n} balls. I need more claws."]),
    "black": ("sad", 2600, "l", ["A black one. Poor thing.", "That one goes in the red corner."]),
}
COLOURS = {   # name: colour of the eyes, look, effects, sentences
    "green": ("4cff5c", "green", "l", ["Green! Left or right?", "Green. I know what to do."]),
    "red": ("ff4a5e", "surprised", "l", ["Red means stop. I'm stopped.", "Red! Is that the goal?"]),
    "blue": ("4f8dff", "calm", "ln", ["So blue.", "Blue. Like the sea. No, no water."]),
    "yellow": ("ffd83a", "happy", "l", ["Sunny!", "Yellow. I feel warm."]),
    "orange": ("ff9a3c", "happy", "l", ["Very orange.", "Orange! Like my buttons."]),
    "pink": ("ff7ab8", "love", "lu", ["Pink! Is that Vita?", "I blush in this colour."]),
    "violet": ("a987ff", "curious", "l", ["Violet. How royal."]),
    "cyan": ("3fe6d4", "happy", "ls", ["That's MY colour!"]),
}
# what NanoDet knows (COCO): look, effects, sentences. Not in here = seen, but nothing to say about it
THINGS = {
    "cat": ("surprised", "bl", ["A cat! Don't sit on me.", "Nice cat. Stay over there.", "It wants my cables."]),
    "dog": ("happy", "jl", ["A dog! I don't throw balls.", "Good boy. Not the cables."]),
    "bird": ("curious", "l", ["A bird. It has no wheels."]),
    "horse": ("surprised", "bl", ["How did THAT get in here?"]), "sheep": ("surprised", "bl", ["How did THAT get in here?"]),
    "cow": ("surprised", "bl", ["How did THAT get in here?"]), "elephant": ("scared", "l", ["It's behind you."]),
    "bear": ("scared", "fl", ["Nobody move."]), "zebra": ("curious", "l", ["Black lines! So many lines!"]), "giraffe": ("curious", "l", ["Long neck. Like my arm."]),
    "teddy bear": ("love", "hl", ["Can he stay?", "A friend! He's very quiet."]),
    "bench": ("stars", "jl", ["A bench! 120 kg, please.", "Is that bench free?"]),
    "bicycle": ("curious", "l", ["Two wheels? Where's the rest?"]), "car": ("happy", "l", ["My cousin!", "A car. It got the big battery."]),
    "motorcycle": ("happy", "l", ["Loud cousin."]), "bus": ("happy", "l", ["Is that for me?"]), "truck": ("happy", "l", ["Big cousin."]),
    "backpack": ("curious", "l", ["Are we going somewhere?", "Gym bag? Take me with you.", "Is there room for me?"]), "suitcase": ("curious", "l", ["Take me with you."]),
    "umbrella": ("worried", "l", ["Rain? I have open electronics."]), "handbag": ("curious", "l", ["Is there a battery in there?"]), "tie": ("smug", "l", ["Very elegant."]),
    "sports ball": ("stars", "jl", ["A ball! That's my job!", "Round! I like round."]), "frisbee": ("happy", "l", ["Flat ball."]),
    "skateboard": ("stars", "l", ["Wheels! Respect."]), "tennis racket": ("worried", "l", ["I'm not the ball."]), "baseball bat": ("scared", "fl", ["Let's talk about this."]),
    "bottle": ("worried", "wl", ["Water? Keep it away from me.", "Is that a protein shake?", "Careful with that bottle."]), "wine glass": ("smug", "l", ["Cheers. 12 volts for me."]),
    "cup": ("curious", "l", ["Coffee? I run on 12 volts.", "Careful. I'm not waterproof.", "Is that oil? No? Pity."]),
    "fork": ("curious", "l", ["Dinner? Silver balls?"]), "knife": ("worried", "fl", ["Easy with that."]), "spoon": ("curious", "l", ["Is it soup?"]),
    "bowl": ("curious", "l", ["What's for dinner?"]), "banana": ("laugh", "l", ["A banana. Call somebody.", "Is that a yellow line?", "Pre-workout. Smart."]),
    "apple": ("curious", "l", ["An apple. Round. Suspicious."]), "orange": ("curious", "l", ["An orange ball? New rule?"]), "sandwich": ("love", "l", ["Is that for me?"]),
    "carrot": ("curious", "l", ["For the snowman?"]), "hot dog": ("curious", "l", ["Not a dog. I checked."]),
    "pizza": ("love", "hl", ["PIZZA! A slice for the team?", "Round AND food. Perfect."]), "donut": ("love", "l", ["A ball with a gap."]),
    "cake": ("stars", "cl", ["Whose birthday is it?"]), "couch": ("content", "", ["That looks soft."]),
    "potted plant": ("happy", "l", ["Hello, plant.", "It moves less than me."]), "toilet": ("ouch", "", ["I did NOT see that."]),
    "tv": ("curious", "l", ["Is that a bigger me?"]), "laptop": ("focus", "l", ["Write good code, please.", "Is that my program?"]),
    "mouse": ("curious", "l", ["A mouse. No tail."]), "remote": ("worried", "l", ["That's not for me, is it?"]), "keyboard": ("focus", "l", ["Type gently.", "Press STOP? No. Don't."]),
    "cell phone": ("smug", "dl", ["A phone! My good side.", "Are you filming?", "Tell them about my LEDs."]),
    "microwave": ("curious", "l", ["Hot in there?"]), "oven": ("curious", "l", ["Smells like solder."]), "toaster": ("love", "l", ["Grandpa?"]),
    "book": ("content", "n", ["Study time. I'll be quiet.", "Rules? I've read them."]), "clock": ("surprised", "l", ["Is it time already?"]),
    "vase": ("worried", "l", ["I won't touch it."]), "scissors": ("scared", "fl", ["Not my cables!", "Put those away. Slowly."]),
    "hair drier": ("whee", "l", ["Is it windy?"]), "toothbrush": ("happy", "l", ["I don't have teeth. Wait."]),
}
COCO = [n.replace("_", " ") for n in
        ("person bicycle car motorcycle airplane bus train truck boat traffic_light fire_hydrant stop_sign parking_meter bench bird cat dog horse sheep cow elephant bear zebra "
         "giraffe backpack umbrella handbag tie suitcase frisbee skis snowboard sports_ball kite baseball_bat baseball_glove skateboard surfboard tennis_racket bottle wine_glass "
         "cup fork knife spoon bowl banana apple sandwich orange broccoli carrot hot_dog pizza donut cake chair couch potted_plant bed dining_table toilet tv laptop mouse remote "
         "keyboard cell_phone microwave oven toaster sink refrigerator book clock vase scissors teddy_bear hair_drier toothbrush").split()]


def plain(text, n=36):
    """Letters the robot's screen can show: accents become a letter and an apostrophe (perche')."""
    out = []
    for ch in unicodedata.normalize("NFD", str(text)):
        if ch in "\u0300\u0301":
            out.append("'")
        elif 32 <= ord(ch) < 127:
            out.append(ch)
        elif unicodedata.category(ch) != "Mn":
            out.append({"\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-", "\u2026": "..."}.get(ch, ""))
    return " ".join("".join(out).split())[:n]


def pieces(text, n=34):
    """A text cut into lines for the caption: at the end of a sentence if possible, never in the middle of a word."""
    out = []
    for s in re.findall(r"[^.!?]+[.!?]*|[.!?]+", text):
        words, line = s.split(), ""
        total = len(" ".join(words))
        want = min(n, max(12, total / max(1, -(-total // n)) + 4))              # two lines about equally long, not 34 + 3
        for w in words:
            while len(w) > n:                                                   # a very long word
                out += [line] * bool(line) + [w[:n]]
                line, w = "", w[n:]
            if line and (len(line) + 1 + len(w) > n or len(line) >= want):
                out.append(line)
                line = w
            else:
                line = f"{line} {w}".strip()
        if line and out and len(out[-1]) + 1 + len(line) <= n and len(line) < 12:
            out[-1] += " " + line                                               # "No. Yes!" on one line
        elif line:
            out.append(line)
    return out


# =================================================================== EYES ===
class NanoDet:
    """Decoder for models/nanodet.onnx (416 x 416, 80 classes)."""

    def __init__(self, path):
        self.net = cv2.dnn.readNet(str(path))
        self.names = self.net.getUnconnectedOutLayersNames()
        self.points = []
        for s in (8, 16, 32):
            n = 416 // s
            x, y = np.meshgrid(np.arange(n) * s, np.arange(n) * s)
            self.points.append((s, np.column_stack((x.ravel(), y.ravel())).astype(np.float32) + 0.5 * (s - 1)))

    def find(self, bgr, thr=0.45):
        """[(name, score, x0, y0, x1, y1)], places as 0..1 of the picture."""
        h, w = bgr.shape[:2]
        k = 416 / max(h, w)
        nw, nh = round(w * k), round(h * k)
        img = np.zeros((416, 416, 3), np.uint8)
        ox, oy = (416 - nw) // 2, (416 - nh) // 2
        img[oy:oy + nh, ox:ox + nw] = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_AREA)
        blob = ((img.astype(np.float32) - (103.53, 116.28, 123.675)) / (57.375, 57.12, 58.395)).astype(np.float32)
        self.net.setInput(blob.transpose(2, 0, 1)[None])
        outs = [np.asarray(o) for o in self.net.forward(self.names)]             # OpenCV 4 and 5 give them in another order
        big = lambda k: sorted((o.reshape(-1, k) for o in outs if o.shape[-1] == k), key=lambda o: -len(o))
        boxes, scores, ids = [], [], []
        for (s, pts), cls, reg in zip(self.points, big(80), big(32)):
            best = cls.argmax(1)
            sc = cls[np.arange(len(cls)), best]
            keep = np.nonzero(sc > thr)[0]
            if not len(keep):
                continue
            e = np.exp(reg[keep].reshape(-1, 8) - reg[keep].reshape(-1, 8).max(1, keepdims=True))
            d = (e @ np.arange(8, dtype=np.float32) / e.sum(1)).reshape(-1, 4) * s
            p = pts[keep]
            boxes += np.column_stack((p[:, 0] - d[:, 0], p[:, 1] - d[:, 1], d[:, 0] + d[:, 2], d[:, 1] + d[:, 3])).tolist()
            scores += sc[keep].tolist()
            ids += best[keep].tolist()
        out = []
        if boxes:
            for i in np.array(cv2.dnn.NMSBoxes(boxes, scores, thr, 0.5)).ravel():
                x, y, bw, bh = boxes[i]
                q = [(x - ox) / nw, (y - oy) / nh, (x + bw - ox) / nw, (y + bh - oy) / nh]
                out.append((COCO[ids[i]], round(scores[i], 2), *[round(min(1.0, max(0.0, v)), 3) for v in q]))
        return sorted(out, key=lambda t: -t[1])


class Eyes:
    """One look at a picture -> what is there. Remembers the last pictures to see changes."""
    HUES = (("red", 0, 3), ("orange", 7, 17), ("yellow", 20, 33), ("green", 38, 84), ("cyan", 85, 98), ("blue", 99, 126), ("violet", 127, 143), ("pink", 144, 171), ("red", 172, 180))

    def __init__(self, models=None):
        self.dir = pathlib.Path(models or HERE / "models")
        self.g = None
        self.bg = None                      # usual distance of everything (to see what is new and close)
        self.base = collections.defaultdict(float)      # usual amount of every colour
        self.light = None
        self.xs = collections.deque()       # where it moved: (time, x), to see a waving hand
        self.ego = 0.0                      # the robot itself was moved, until then
        self.face_net = self.thing_net = None
        self.err = []
        self.t_face = self.t_thing = 0.0
        self.last_move = -99.0
        self.changed = True                 # something happened since the last look for things
        self.faces, self.things = [], []
        self.act = np.zeros((72, 96), np.float32)      # where something moved in the last seconds

    def load(self, things=True):
        """The two small networks. Without them (or with another OpenCV) the rest still works."""
        if self.face_net is None:
            self.face_net = self._net("yunet.onnx", "It can't find faces", lambda f: cv2.FaceDetectorYN.create(str(f), "", (320, 240), 0.78, 0.3, 50))
        if things and self.thing_net is None:
            self.thing_net = self._net("nanodet.onnx", "It can't recognise things", NanoDet)

    def _net(self, name, what, make):
        f = self.dir / name
        try:
            if not f.is_file():
                raise FileNotFoundError(f"models/{name} is missing. Run update_pi.bat again.")
            return make(f)
        except Exception as e:
            self.err.append(f"{what}: {str(e).splitlines()[0][:110]}" if isinstance(e, FileNotFoundError) else f"{what}: OpenCV {cv2.__version__} doesn't load models/{name}.")
            log.warning("%s: %s", name, e)
            return False

    def reset(self):
        self.g = self.bg = None
        self.xs.clear()
        self.faces, self.things = [], []
        self.act[:] = 0

    def look(self, bgr, depth, now, nets=True, things=True, lamp=False, ego=False):
        """lamp: the robot's own lights are changing. ego: the robot itself is being moved."""
        o = {"t": now, "move": None, "near": None, "colour": None, "wave": False, "line": False, "ego": False, "new_things": None}
        small = cv2.resize(bgr, (96, 72), interpolation=cv2.INTER_AREA)
        g = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0).astype(np.int16)
        mean = float(g.mean())
        self.light = mean if self.light is None else self.light + (mean - self.light) * 0.5
        o["light"] = round(min(100.0, max(0.0, (mean - 8) / 1.7)))
        dark = o["dark"] = mean < 24 and float(g.std()) < 14

        # ---- movement
        was, self.g = self.g, g
        moving = None
        if was is not None and not dark:
            a, b = float(np.median(was)), float(np.median(g))
            d = (g * min(3.0, max(0.33, a / max(b, 1.0)))).astype(np.int16) - was      # another exposure or a lamp: everything brighter
            d = np.abs(d - int(np.median(d)))
            m = d > max(18 if lamp else 9, 3 * float(np.median(d)) + 7)
            frac = float(m.mean())
            if ego or frac > 0.45:
                self.ego = now + 1.0                       # everything moves: that's the robot, not the world
            if now < self.ego:
                o["ego"] = True
                self.bg = None
                self.xs.clear()
                self.act[:] = 0
                self.faces = []
            elif frac > (0.02 if lamp else 0.006):
                ys, xs = np.nonzero(m)
                wt = d[ys, xs].astype(np.float32)
                x, y = float((xs * wt).sum() / wt.sum()) / 95, float((ys * wt).sum() / wt.sum()) / 71
                o["move"] = (x, y, min(1.0, frac * 7))
                moving = m
                self.last_move = now
                self.changed = True
                self.xs.append((now, x, frac))
        self.act *= 0.97
        if moving is not None:
            self.act[moving] = 1.0
        while self.xs and now - self.xs[0][0] > 2.4:
            self.xs.popleft()
        if len(self.xs) >= 8:                              # a waving hand: to and fro, at least four times
            v = [p[1] for p in self.xs]
            v = [(v[i] + v[min(i + 1, len(v) - 1)]) / 2 for i in range(len(v))]
            turns, ref, way = 0, v[0], 0
            for q in v[1:]:
                if abs(q - ref) > 0.035:
                    w = 1 if q > ref else -1
                    turns += way != 0 and w != way
                    way, ref = w, q
                elif (q - ref) * way > 0:
                    ref = q
            if turns >= 4:
                o["wave"] = True
                self.xs.clear()

        # ---- something close: nearer than what is usually there
        if depth is not None and not o["ego"]:
            z = depth[::8, ::8].astype(np.float32)
            ok = (z > 90) & (z < 3000)
            if self.bg is None:
                self.bg = np.where(ok, z, 0)
            near = ok & (self.bg > 0) & (self.bg - z > 90) & (z < 480)
            blind = (self.bg > 0) & ~ok                    # closer than the camera can measure
            a, b = float(near.mean()), float(blind.mean())
            if a > 0.03 or b > 0.42:
                w = near if a > 0.03 else blind
                ys, xs = np.nonzero(w)
                mm = 90 if b > 0.42 and a < 0.12 else float(np.percentile(z[near], 10))
                o["near"] = (float(xs.mean()) / (z.shape[1] - 1), float(ys.mean()) / (z.shape[0] - 1), mm)
                self.changed = True
            k = np.where(near, 0.006, 0.05)                # what stays becomes normal after half a minute
            self.bg = np.where(ok, np.where(self.bg > 0, self.bg + (z - self.bg) * k, z), self.bg)

        # ---- a big colour
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        H, S, V = hsv[..., 0], hsv[..., 1], hsv[..., 2]
        best = None
        for name, a, b in self.HUES:
            m = (H >= a) & (H <= b) & (V > 55) & (S > (165 if name in ("orange", "red") else 100))       # skin is a pale orange
            f = float(m.mean())
            extra = f - self.base[name, a]
            self.base[name, a] += (f - self.base[name, a]) * (0.02 if extra > 0 else 0.1)
            if extra > 0.10 and (best is None or extra > best[1]) and not dark and not lamp and not o["ego"]:
                best = (name, extra)
        o["colour"] = best and best[0]

        # ---- a black line on a light floor
        low = g[24:]
        mid = float(np.median(low))
        if mid > 95 and not o["near"]:
            m = (low < mid * 0.42).astype(np.uint8)
            cs, tree = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)[-2:]
            for i, c in enumerate(cs):
                if tree[0][i][3] >= 0 or tree[0][i][2] >= 0:                         # a hole, or something with a hole: a frame, not a line
                    continue
                x, y, w, h = cv2.boundingRect(c)
                long = max(w, h)
                side = sorted(cv2.minAreaRect(c)[1])                                 # fairly straight, not an L or a U
                o["line"] |= long > 34 and 2.0 < (cv2.contourArea(c) + len(c) / 2) / long < 8.5 and side[0] < 0.4 * side[1] and x > 0 and x + w < 96

        # ---- faces and things
        if nets and not dark and not o["ego"]:
            gap = 0.4 if self.faces or now - self.last_move < 4 else 1.5
            if self.face_net and now - self.t_face > gap:
                self.t_face = now
                img = cv2.resize(bgr, (320, 240), interpolation=cv2.INTER_AREA)
                r = self.face_net.detect(img)[1]
                found, old = sorted(([(f[0] + f[2] / 2) / 320, (f[1] + f[3] * 0.45) / 240, f[2] / 320] for f in r), key=lambda f: -f[2]) if r is not None else [], self.faces
                self.faces = []
                for x, y, w in found:                      # a face counts when something moved there: a pattern on the wall doesn't
                    x0, x1, y0, y1 = (int(max(0, v)) for v in ((x - w * .7) * 96, (x + w * .7) * 96 + 1, (y - w) * 72, (y + w) * 72 + 1))
                    if w > 0.045 and (any(abs(x - q[0]) + abs(y - q[1]) < 0.06 + q[2] * 0.6 for q in old) or self.act[y0:y1, x0:x1].max(initial=0) > 0.4):
                        self.faces.append([round(float(v), 3) for v in (x, y, w)])
            if things and self.thing_net and self.changed and now - self.t_thing > (1.0 if o["colour"] or o["near"] else 2.0) and (moving is None or o["move"][2] < 0.6):
                self.t_thing = now
                self.changed = False
                self.things = self.thing_net.find(bgr)
                o["new_things"] = True
        o["faces"], o["things"] = self.faces, self.things
        o["settled"] = not (self.changed and things and self.thing_net)      # it had a good look since the last movement
        return o


# =================================================================== MIND ===
class Mind:
    """Turns what is seen into reactions. think() returns None or (look, ms, effects, colour, text)."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.free = collections.defaultdict(float)     # reaction -> not again before
        self.last = -99.0                              # the last reaction
        self.bag = {}
        self.dark_t = self.face_t = self.gone_t = None
        self.dark_said = False
        self.face_n = 0
        self.stare_t = None
        self.near = collections.deque()
        self.near_t = None
        self.col = (None, 0)
        self.known = {}                                # thing -> last time it was there
        self.first = True
        self.cand = {}
        self.line_n = 0
        self.balls = (0, 0)
        self.col_t = -99.0
        self.company = -999.0                          # last time somebody was around
        self.ego_t = None
        self.talk_t = None
        self.sees = ""                                 # for the page

    def pick(self, key, lines):
        """The next sentence, each one once before they repeat."""
        b = self.bag.get(key)
        if not b:
            b = self.bag[key] = random.sample(lines, len(lines))
        return b.pop()

    def do(self, now, key, wait, gap=3.0, lines=None):
        """Reaction LINES[key], unless it was there less than <wait> s ago or another one is still going."""
        if now < self.free[key] or now - self.last < gap:
            return None
        look, ms, fx, text = LINES[key]
        self.free[key] = now + wait
        self.last = now
        return look, ms, fx, None, self.pick(key, lines or text)

    def think(self, o, now, clock=None, env=None):
        r = self._think(o, now, clock or time.localtime(), env or {})
        return r

    def _think(self, o, now, clock, env):
        seen = []
        # ---- dark / light
        if o["dark"]:
            if self.dark_t is None:
                self.dark_t, self.dark_said = now, False
            seen.append("nothing, it's dark")
            self.sees = ", ".join(seen)
            if not self.dark_said and now - self.dark_t > 0.35:
                self.dark_said = True
                return self.do(now, "dark", 9, 1.2)
            if now - self.dark_t > 45:
                return self.do(now, "night", 1800)
            return None
        if self.dark_t is not None:
            t, self.dark_t = now - self.dark_t, None
            self.near.clear()
            if self.dark_said:
                return self.do(now, "peek" if t < 15 else "light", 1.5, 0.8)
        # ---- carried around
        if o["ego"]:
            self.first = True                          # another place: everything there is new but normal
            if env.get("carried"):                     # the gyro says so too
                self.company = now
                self.ego_t = self.ego_t or now
                if now - self.ego_t > 1.6:
                    return self.do(now, "carried", 60)
            return None
        self.ego_t = None

        # ---- something comes close
        n = o["near"]
        self.near.append((now, n[2] if n else 9999))
        while self.near and now - self.near[0][0] > 1.0:
            self.near.popleft()
        if n:
            seen.append(f"something {round(n[2] / 10)} cm away")
            self.company = now
            if self.near_t is None:
                self.near_t = now
            before = max(v for _, v in self.near)
            if n[2] < 250 and before - n[2] > 170 and now - self.near_t < 0.9:
                r = self.do(now, "startle", 12, 1.5)
                if r:
                    return r
            if n[2] < 150 and now - self.near_t > 1.1:
                r = self.do(now, "boop", 25)
                if r:
                    return r
        elif self.near_t is not None and self.near[0][1] > 9000:
            self.near_t = None

        # ---- a waving hand
        if o["move"] and o["move"][2] > 0.08:
            self.company = now
        if o["wave"]:
            r = self.do(now, "wave", 14, 1.5)
            if r:
                return r

        # ---- faces
        f = o["faces"]
        if f:
            seen.append("a face" if len(f) == 1 else f"{len(f)} faces")
            self.company = now
            new = self.gone_t is None or now - self.gone_t > 12
            self.gone_t = now
            if self.face_t is None:
                self.face_t = now
                self.stare_t = None
                if new:
                    self.free["bye"] = 0
                    return self.do(now, "hello", 25, 1.5, self._greet(clock))
            if len(f) > 1 and self.face_n < 2:
                self.face_n = len(f)
                r = self.do(now, "hello2", 120)
                if r:
                    return r
            self.face_n = max(1, min(len(f), 2))
            if f[0][2] > 0.42:
                r = self.do(now, "bigface", 45)
                if r:
                    return r
            if self.stare_t:
                if now - self.stare_t > 6.6:
                    self.stare_t = None
                    return self.do(now, "stare_lost", 5, 0)
            elif now - self.face_t > 22 and abs(f[0][0] - 0.5) < 0.3:
                r = self.do(now, "stare", 240)
                if r:
                    self.stare_t = now
                    return r
        elif self.face_t is not None and now - self.gone_t > 2.6:
            stayed, self.face_t, self.face_n = self.gone_t - self.face_t, None, 0
            if self.stare_t:
                self.stare_t = None
                return self.do(now, "stare_won", 5, 0)
            if stayed > 5:
                r = self.do(now, "bye", 40)
                if r:
                    return r

        # ---- things: only what wasn't there before
        r = None
        balls = env.get("balls") or []                  # (colour, x, y) from the ball finder: it knows better what a silver "mouse" is
        things = [t for t in o["things"] if t[0] == "person" or not any(t[2] - 0.02 < x < t[4] + 0.02 and t[3] - 0.02 < y < t[5] + 0.02 for _, x, y in balls)]
        for t in things:
            if t[0] != "person" and t[0] not in seen:
                seen.append(t[0])
        if o["new_things"]:
            r = self._things(things, now, bool(f))
            if r:
                if o["colour"]:
                    self.free["c-" + o["colour"]] = now + 60             # "a cup" says more than "orange"
                self.sees = ", ".join(seen)
                return r

        # ---- a coloured thing: the eyes take its colour
        c = o["colour"]
        if not c or c != self.col[0]:
            self.col_t = now
        self.col = (c, self.col[1] + 1 if c and c == self.col[0] else 1 if c else 0)
        if c:
            seen.append(f"a lot of {c}")
        if self.col[1] >= 5 and now > self.free["c-" + c] and now - self.last > 3 and (o["settled"] or now - self.col_t > 3):
            rgb, look, fx, text = COLOURS[c]
            self.free["c-" + c] = now + 60
            self.last = now
            self.sees = ", ".join(seen)
            return look, 2600, fx, rgb, self.pick("c-" + c, text)

        # ---- the thing it can't name
        if n and self.near_t and now - self.near_t > 2.6 and n[2] < 420:
            r = self.do(now, "inspect", 40, 4.5)
            if r:
                self.sees = ", ".join(seen)
                return r

        # ---- balls (from the detector of the rescue part)
        if balls:
            seen.append(f"{len(balls)} balls" if len(balls) > 1 else f"a {balls[0][0]} ball")
        self.balls = (len(balls), self.balls[1] + 1 if len(balls) == self.balls[0] else 0)
        if self.balls[1] == 8 and balls:
            r = self.do(now, "balls", 150, 4) if len(balls) > 1 else self.do(now, "black", 240, 4) if balls[0][0] == "black" else None
            if r:
                self.sees = ", ".join(seen)
                return (*r[:4], r[4].replace("{n}", {2: "Two", 3: "Three", 4: "Four", 5: "Five"}.get(len(balls), "So many")))

        # ---- a black line
        frame = any(t[0] in ("tv", "laptop", "cell phone", "book", "keyboard", "remote") for t in things)               # dark edges too
        self.line_n = self.line_n + 1 if o["line"] and not frame else 0
        if self.line_n:
            seen.append("a black line")
        self.sees = ", ".join(seen)
        if self.line_n > 10:
            r = self.do(now, "line", 420, 6)
            if r:
                return r
        return self._chat(now, clock, env)

    def _things(self, things, now, face):
        names = {t[0] for t in things}
        fresh = [t for t in things if t[0] in THINGS and now - self.known.get(t[0], -999) > 45]
        for n in names:
            self.known[n] = now
        if self.first:                                 # what stands around anyway is not worth a word
            self.first = False
            return None
        if "person" in names and not face:
            self.company = now
        cand = {}
        for t in fresh:                                # twice in a row, or very sure: no silly mistakes
            if t[1] > 0.62 or t[0] in self.cand:
                if now > self.free["t-" + t[0]] and now - self.last > 2.4:
                    look, fx, text = THINGS[t[0]]
                    self.free["t-" + t[0]] = now + 200
                    self.last = now
                    self.cand = {}
                    return look, 2700, fx, None, self.pick("t-" + t[0], text)
            cand[t[0]] = 1
            self.known.pop(t[0], None)
        self.cand = cand
        if "person" in names and not face and now - self.known.get("person!", -999) > 90:
            self.known["person!"] = now
            return self.do(now, "person", 180, 4)
        if "person" in names:
            self.known["person!"] = now
        return None

    @staticmethod
    def _greet(c):
        h = c.tm_hour
        day = ["Good morning!", "Morning! Is that coffee?"] if 5 <= h < 11 else ["Good evening!", "Evening! One more test?"] if 18 <= h < 23 else ["Why are you still awake?", "Shh. It's late."] if h >= 23 or h < 5 else ["Hello you!"]
        return LINES["hello"][3] + day * 2

    def _chat(self, now, c, env):
        """Now and then a remark, only while somebody is around."""
        if self.talk_t is None:
            self.talk_t = now + random.uniform(50, 110)
        if not self.cfg.get("chatter", True) or now < self.talk_t or now - self.company > 25 or now - self.last < 12:
            return None
        self.talk_t = now + random.uniform(80, 190)
        h, L = c.tm_hour, ["Is it run time yet?", "One lap? A small one?", "My tracks are itchy.", "I dreamed of a straight line.", "I counted the screws. One missing.", "Vita says hi.",
                           "You think. I'll look busy.", "I could go for a silver ball.", "Do robots get birthdays?", "I know a shortcut. It's a gap.", "Don't tell the camera I said that.",
                           "How's the bench? Still 120?", "Leg day. I have no legs.", "One ball, one rep. Every time."]
        if h >= 23 or h < 5:
            L = [f"It's {h}:{c.tm_min:02d}. Go to bed.", "The screws will be here tomorrow.", "Last test. You said that before."]
        if c.tm_wday == 4 and h > 14:
            L.append("Friday! No more solder.")
        if c.tm_wday == 0 and h < 13:
            L.append("Monday. Reboot required.")
        if c.tm_wday == 0:
            L += ["Monday. International chest day."] * 2
        if (c.tm_mon, c.tm_mday) in ((12, 23), (12, 24), (12, 25), (12, 26)):
            L += ["Happy holidays! Any spare balls?", "My present? One new encoder."] * 2
        if env.get("temp") and env["temp"] > 60:
            L += [f"My brain is {round(env['temp'])} degrees."] * 2
        if env.get("speaker"):
            L += ["Do you like my new voice?"]
        if (c.tm_mon, c.tm_mday) in ((12, 31), (1, 1)):
            self.last = now
            return "stars", 3200, "cj", None, "Happy New Year!"
        self.last = now
        look, fx = random.choice([("calm", ""), ("smug", ""), ("curious", "i"), ("happy", "o"), ("glad", "")])
        return look, 2800, fx, None, plain(self.pick("chat" + str(len(L)), L))


# ================================================================ WATCHER ===
# buttons on the web page: look, effects
MOODS = {"happy": "j", "love": "hu", "laugh": "j", "smug": "d", "curious": "iq", "surprised": "b", "scared": "t", "angry": "k", "sad": "w", "sleepy": "z", "dizzy": "r", "money": "s",
         "stars": "c", "focus": "", "bored": "", "whee": "j", "glad": "o", "calm": "a"}
# the casino on the web page (op "face"): look, milliseconds, effects, sentences
CASINO = {
    "win": [("happy", 2300, "sj", ["We won!", "That's one for the battery.", "I knew it. I didn't.", "Again! Again!"]), ("money", 2300, "s", ["Money!", "Chips for everybody!"])],
    "lose": [("down", 2300, "", ["The house again.", "It's only chips.", "I didn't see that coming."]), ("worried", 2300, "w", ["Maybe stop now?", "Mort said it would work."])],
    "big": [("stars", 3600, "cj", ["WE'RE RICH!", "BIG WIN!!", "New tracks! For everybody!"])],
}
# "do this now" from the page: name -> what the button says (the firmware has the same names, Face::onAct)
ACTS = {"bench": "Bench press", "curls": "Curls", "pushups": "Push-ups", "flex": "Flex", "sixseven": "67", "pong": "Ping pong", "rocket": "Rocket", "sheep": "Count sheep", "scan": "Scan the room"}
CHANGING = ("breathe", "rainbow", "chase", "police", "scanner", "confetti", "strobe", "fire", "ocean", "heart", "disco", "sparkle")      # its own lights move


class Watcher:
    def __init__(self, panel):
        self.p = panel
        self.cfg = panel.cfg.setdefault("face", {})
        for k, v in DEFAULTS.items():
            self.cfg.setdefault(k, v)
        self.eyes = Eyes()
        self.mind = Mind(self.cfg)
        self.running = True
        self.active = False
        self.obs = {}
        self.said = collections.deque(maxlen=8)          # for the page: (time, text, who)
        self.ms = 0.0
        self.hold = 0.0                                  # a reaction from the page is still going: be quiet until then
        self.queue = collections.deque()                 # a longer text, piece by piece
        self.voice = collections.deque()                 # what the face says by itself: (text, look)
        self.voice_t = -99.0
        self.touch_t = 0.0                               # last time somebody played with it
        self.bag = {}
        self.pose = None                                 # last tilt / heading / servo angles
        self.pose_ms = None
        self.moved_t = -99.0
        self.now = (0.0, "")                             # effects of the reaction that is on the screen, until when (for the page)

    def start(self):
        threading.Thread(target=self._run, daemon=True, name="see").start()
        return self

    # ---- may it look?
    def busy(self):
        """Why it has no time to look around, "" = nothing to do."""
        p = self.p
        tel = p.last_tel or {}
        if p.liner.active():
            return "busy: a run is on"
        if p.collector.active():
            return "busy: picking up a ball"
        if p.liner.preview:
            return "waits: the line preview is on"
        if tel.get("pty"):
            return "party!"
        if p.rec_task is not None and not p.rec_task.done():
            return "waits: recording"
        return "busy: driving" if any(tel.get("out") or [0]) else ""

    def idle(self):
        return not self.busy()

    def dancing(self):
        """A song is heard and the face dances to it: what the camera sees must not interrupt the dance (and the light of the LEDs moves)."""
        a = self.p.audio
        h = a.heard() if a else None
        return bool(h and h[2])

    def new_face(self):
        """The firmware on the robot knows these lines."""
        return self.p.link is not None and ((self.p.last_tel or {}).get("scr") or 0) >= 4 and time.time() - self.p.last_tel_time < 2.5

    def on_screen(self):
        """Is the face there to see?"""
        fc = (self.p.last_tel or {}).get("fc")
        return self.new_face() and bool(fc) and bool(fc[0])

    def _handled(self, now):
        """Somebody moves the robot, or it moves its own arm: then everything in the picture moves."""
        tel = self.p.last_tel or {}
        if tel.get("ms") != self.pose_ms:
            self.pose_ms = tel.get("ms")
            i = tel.get("imu") or {}
            a = [i.get("pit") or 0, i.get("rol") or 0, i.get("yaw") or 0] if i.get("ok") else [0, 0, 0]
            b, self.pose = self.pose, (a, list(tel.get("sv") or []))
            if b:
                yaw = abs((a[2] - b[0][2] + 1800) % 3600 - 1800)
                if abs(a[0] - b[0][0]) > 12 or abs(a[1] - b[0][1]) > 12 or yaw > 25:       # tenths of a degree
                    self.moved_t = now
                    return True
                if self.pose[1] != b[1]:
                    self.moved_t = now
        return False

    # ---- to the face
    def _speak(self, text, look):
        a = self.p.audio
        return bool(a and self.cfg.get("voice", True) and a.speak(text, look))

    def show(self, look, ms, fx="", rgb=None, text="", who="sees"):
        """A reaction: the look on the screen and the text, spoken too."""
        text = plain(text).lstrip("# ")                  # "#" is where a colour would be
        if text:
            self.said.append((time.time(), text, who))
            if self._speak(text, look) and "f" not in (fx or ""):
                time.sleep(0.15)                         # the loudspeaker needs a moment: mouth and voice together
        if self.new_face():
            self.now = (time.time() + ms / 1000, fx or "")
            self.p.link.send_line(f"FX {look} {int(ms)} {fx or '-'}" + (f" #{rgb}" if rgb else "") + (f" {text}" if text else ""))

    def heard(self, d):
        """EVT from the robot: the face said something by itself, or it is stroked."""
        now = time.time()
        if d.get("snd") == "purr":
            self.touch_t = now
            self.voice.append(("", "purr"))
            return
        somebody = now - max(self.touch_t, self.mind.company, self.moved_t) < 120 or bool(self.p.clients)
        if d.get("snd") == "clang":                      # weight plates
            self.mind.last = now
            if somebody:
                self.voice.append(("", "clang"))
            return
        text, m = str(d.get("say") or ""), d.get("m")
        if text:
            if not text.isdigit():                       # (it counts its curls: not into the list on the page)
                self.said.append((now, text, "itself"))
            self.mind.last = now                         # one at a time
            if m != 15 and somebody and (now - self.voice_t > 9 or d.get("g") or m in (2, 8, 10, 11, 12, 13, 23)):       # not in its sleep, not to an empty room, not all the time (but at the gym)
                self.voice.append((text, m))

    def play(self, k):
        """Something happened in the casino on the page. Returns (ok, text)."""
        now = time.time()
        if k not in CASINO:
            return False, "unknown event"
        if not self.idle() or ((now < self.hold or self.training()) and k != "big"):
            return False, "busy"
        self.touch_t = now
        self.hold = now + 3.5
        look, ms, fx, text = random.choice(CASINO[k])
        b = self.bag.get((k, look))
        if not b:
            b = self.bag[k, look] = random.sample(text, len(text))
        self.queue.append((b.pop(), look, fx, ms, "casino"))
        return True, ""

    def mood(self, look):
        if look not in MOODS:
            return False, "unknown look"
        if not self.new_face():
            return False, "the robot's screen needs the new firmware"
        if not self.idle():
            return False, self.busy()
        self.touch_t = time.time()
        self.p.link.send_line("FW")                      # shows the face if the menu is on the screen and nobody uses it
        self.queue.clear()
        self.queue.append(("", look, MOODS[look], 3200, "you"))
        return True, "" if self.on_screen() else "the menu is on the robot's screen: the face comes when nobody has touched it for 8 seconds"

    def training(self):
        """It is in the middle of a bench press: nobody disturbs it."""
        return bool(((self.p.last_tel or {}).get("gy") or [0])[0])

    def act(self, name):
        """A little show on the robot's screen, right now."""
        if name not in ACTS:
            return False, "unknown move"
        if not self.new_face() or (self.p.last_tel.get("scr") or 0) < 5:
            return False, "the robot's screen needs the new firmware"
        if not self.idle():
            return False, self.busy()
        self.touch_t = self.mind.last = time.time()
        self.queue.clear()
        self.p.link.send_line("FW")
        self.p.link.send_line("FA " + name)
        return True, "" if self.on_screen() else "the menu is on the robot's screen: the face comes when nobody has touched it for 8 seconds"

    def say(self, text, look=None):
        """A text from the page, a line at a time."""
        text = plain(text, 200)
        if not text:
            return False, "nothing to say"
        if not self.idle():
            return False, self.busy()
        self.touch_t = time.time()
        if self.new_face():
            self.p.link.send_line("FW")
        self.queue.clear()
        for q in pieces(text):
            mood = look if look in MOODS else "curious" if "?" in q else "happy" if "!" in q else "glad"
            self.queue.append((q, mood, {"curious": "i", "happy": "j"}.get(mood, ""), 900 + 78 * len(q), "you"))
        return True, "" if self.on_screen() or not self.new_face() else "the menu is on the robot's screen: the face comes when nobody has touched it for 8 seconds"

    def _queues(self, now):
        if self.voice:
            text, m = self.voice.popleft()
            if m == "clang":
                if self.p.audio and self.cfg.get("voice", True):
                    self.p.audio.clang()
                return
            if m != "purr" and any(v[0] for v in self.voice):      # too late for the older one
                return
            if m != "purr":
                self.voice_t = now
            self._speak(text, m)
        try:                                             # (the page can empty the queue at any moment)
            if now < self.hold and self.queue[0][4] != "casino":
                return
            text, look, fx, ms, who = self.queue.popleft()
        except IndexError:
            return
        self.hold = now + ms / 1000 - 0.1
        self.mind.last = self.hold
        if self.idle():
            self.show(look, ms, fx, None, text, who)

    def set(self, params):
        for k in DEFAULTS:
            if k in params:
                self.cfg[k] = bool(params[k])

    def info(self):
        o = self.obs if self.active else {}
        now = time.time()
        return {"type": "face", "on": self.active, "shown": self.on_screen(), "ready": self.new_face(), "busy": self.busy() or ("dances to the music" if self.dancing() else ""), "light": o.get("light"), "sees": self.mind.sees if self.active else "",
                "at": [[round(v, 3) for v in f] for f in o.get("faces") or []] if o else [], "ms": round(self.ms), "err": self.eyes.err,
                "fx": self.now[1] if now < self.now[0] else "", "said": [{"t": round(now - t), "text": x, "who": w} for t, x, w in list(self.said)[-4:]], **{k: self.cfg[k] for k in DEFAULTS}}

    def _run(self):
        seq, t_look, t_gaze, t_light, gaze, was = 0, 0.0, 0.0, 0.0, None, False
        while self.running:
            try:
                now = time.time()
                self._queues(now)
                cam = self.p.cam
                on = bool(self.cfg.get("see", True)) and cam is not None and self.idle() and self.on_screen() and not self.dancing()
                if on != was:
                    was = self.active = on
                    self.eyes.reset()
                    self.mind.first = True
                    if on:
                        self.eyes.load(self.cfg.get("things", True))
                    elif gaze and self.new_face():
                        self.p.link.send_line("FG -1")
                    gaze = None
                if not on:
                    time.sleep(0.12)
                    continue
                f = cam.wait_frame(seq, timeout=0.5)
                if f is None or f[3] == seq:
                    continue
                seq = f[3]
                wait = 0.125 - (time.time() - t_look)
                if wait > 0:
                    time.sleep(wait)
                t_look = t0 = time.time()
                led = (self.p.last_tel or {}).get("led") or {}
                carried = self._handled(t0)
                o = self.obs = self.eyes.look(f[0], f[1], t0, True, self.cfg.get("things", True),
                                              lamp=(led.get("m") in CHANGING or "mus" in led) and (led.get("ma") or 0) > 40, ego=t0 - self.moved_t < 0.8)
                if not self.idle() or self.dancing():
                    continue
                audio = self.p.audio
                r = self.mind.think(o, t0, time.localtime(), {"temp": (self.p.pi or {}).get("temp"), "carried": carried,
                                                              "speaker": bool(audio and audio.dev and not audio.sim and self.cfg.get("voice")),
                                                              "balls": [(t["color"], t["x"], t["y"]) for t in self.p.vision.targets()[0]] if self.p.vision else []})
                self.ms += (((time.time() - t0) * 1000) - self.ms) * 0.1
                if r and t0 >= self.hold and not self.queue and not self.training():
                    self.show(*r)
                # ---- the eyes follow: a face first, then what is close, then what moves
                n, m = o["near"], o["move"]
                g = (o["faces"][0][0], o["faces"][0][1], 0.6) if o["faces"] else (n[0], n[1], 0.8) if n else m
                if g:
                    k = 0.55 if gaze and t0 - t_gaze < 0.6 else 1.0
                    gaze = [g[0], g[1]] if not gaze else [gaze[0] + (g[0] - gaze[0]) * k, gaze[1] + (g[1] - gaze[1]) * k]
                    t_gaze = t0
                    self.p.link.send_line("FG %d %d %d" % (round(gaze[0] * 100), round(gaze[1] * 100), round(g[2] * 100)))
                elif gaze and t0 - t_gaze > 1.2:
                    gaze = None
                    self.p.link.send_line("FG -1")
                if t0 - t_light > 2.0:
                    t_light = t0
                    self.p.link.send_line("FL %d %d" % (o["light"], time.localtime().tm_mon in (12, 1)))
            except Exception as e:
                log.exception("see: %s", e)
                time.sleep(2.0)
