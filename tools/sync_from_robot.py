"""Brings this repository up to date from the originals on the laptop.

    python tools/sync_from_robot.py               shows what would change, writes nothing
    python tools/sync_from_robot.py --write       copies it
    python tools/sync_from_robot.py --check       only looks for private things in the repository
    python tools/sync_from_robot.py --done FILE   a "by hand" file was carried over, remember that

The first time, tell it where the originals are (kept in .robot_folder.json, never committed):

    python tools/sync_from_robot.py --robot <robot folder> --pack <project pack> --cad <3D ROBOT PARTS>

Private words (Wi-Fi name, user name, addresses at home) are listed in <robot folder>/github_private_words.txt,
one per line:  word => replacement.  That file stays on the laptop. Needs only Python, no packages.
"""
import argparse
import hashlib
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOCAL, STATE = ROOT / ".robot_folder.json", ROOT / "tools" / "sync_state.json"
TEXT = {".py", ".js", ".html", ".css", ".md", ".txt", ".c", ".cpp", ".h", ".ini", ".sh", ".bat", ".ps1", ".json", ".service", ".b64", ".step", ".manifest", ".ld"}
TEXT_FILES = {"tests/speaker/bin/aplay"}        # text without an ending

# never leaves the laptop
SKIP = re.compile(r"(^|/)(\.pio|\.vscode|\.git|__pycache__|logs|snapshots|music|node_modules)(/|$)|(^|/)config\.json$|\.(pyc|wav|mp3|m4a|mp4|csv|pt|zip|exe|npz|pkl|gz)$", re.I)
NOTES_PRIVATE = {"decisions.md", "casino.md", "assembly-film.md", "social-video.md", "github-repo.md"}
TESTS_SKIP = re.compile(r"/(results-[\d-]+|way-back[^/]*|later|rl\d+|test_track)/|/(robot_now\.json|r3test\.js|lines\.txt|beats_only\.txt|long1\.txt|wake2?\.txt|frame\.txt)$")
# different here on purpose: no fixed user name, no password, other folders. Carried over by hand
BY_HAND = {"tools/pi_setup.sh", "tools/pi_status.sh", "tools/pi_wifi_fix.sh", "tools/update_pi.ps1", "tools/wifi_fix.ps1", "tools/find_pi.ps1",
           "tools/speaker_setup.sh", "pi/htfmort-panel.service", "pi/install_camera.sh", "tests/README.md", "hardware/cad/README.md"}
# neutral paths. These patterns tell nothing about the laptop, the private words are in the file on the laptop
NEUTRAL = [(r"-o /home/claude/\S*/(ui_font_cp\d+\.c)", r"-o \1"),
           (r"(\$\(cygpath -u \"\$LOCALAPPDATA\"\)|\$LOCALAPPDATA)/Temp/claude/s/\d+/scratchpad", r"\1/Temp/htfmort-tests"),
           (r"[/\w.:-]*/ziglang/zig\.exe", "/path/to/zig.exe"),
           (r"(/s|[A-Z]:)/[\w /-]*HTFMORT_hwtest/HTFMORT_hwtest", "/path/to/repo"),
           (r"/mnt/user-data/uploads/HTFMORT_hwtest(?=/)", "/path/to/repo"),
           (r"/home/claude/fw/firmware", "/path/to/repo/firmware"), (r"/home/claude/pi\b", "/path/to/repo/pi"),
           (r"\bclaude/([\w.-]+\.md)", r"\1")]
# stops the copy
PRIVATE = [("home address", r"\b192\.168\.(?!1\.(?:50|20)\b|137\.|56\.|4\.)\d+\.\d+"), ("private Claude page", r"claude\.ai/(artifact|chat|code|project)/\w"),
           ("path on a laptop", r"\b[A-Z]:[\\/]+(Users|RoboCup)|/c/Users/|/s/RoboCup"),
           ("e-mail", r"[\w.+-]+@(gmail|hotmail|outlook|yahoo|icloud|libero|live)\.\w+"),
           ("password", r"wifi-sec\.psk +(?![\"$])\S+|\(password [a-z0-9]{6,}\)")]
OK_FILES = {"pi/models/LICENSE_yunet.txt", "tools/sync_from_robot.py"}


def load(p, default):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def words(robot):
    f, out = robot / "github_private_words.txt", []
    if f.exists():
        for line in f.read_text(encoding="utf-8-sig").splitlines():
            a, sep, b = line.partition("=>")
            if sep and a.strip() and not line.startswith("#"):
                out.append((a.strip(), b.strip()))
    return sorted(out, key=lambda w: -len(w[0]))


def is_text(name):
    return name in TEXT_FILES or pathlib.Path(name).suffix.lower() in TEXT


def picture(raw):
    """a PNG without its content credentials ("made with Claude"), only to compare: the same picture is not a change"""
    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return raw
    out, i = raw[:8], 8
    while i + 12 <= len(raw):
        end = i + 12 + int.from_bytes(raw[i:i + 4], "big")
        if raw[i + 4:i + 8] != b"caBX":
            out += raw[i:end]
        i = end
    return out


def clean(name, raw, private):
    if not is_text(name):
        return raw
    s = raw.decode("utf-8", "surrogateescape").replace("\r\n", "\n")
    for a, b in private:
        s = s.replace(a, b)
    if not name.endswith(".step"):
        for a, b in NEUTRAL:
            s = re.sub(a, b, s)
    return s.encode("utf-8", "surrogateescape")


def finds(name, raw, private=()):
    if name in OK_FILES or not is_text(name) or name.endswith(".step"):
        return []
    s, out = raw.decode("utf-8", "ignore"), []
    for n, line in enumerate(s.split("\n"), 1):
        out += [f"{name}:{n}: {what}" for what, rx in PRIVATE if re.search(rx, line)]
        out += [f"{name}:{n}: a private word" for a, _ in private if len(a) > 5 and a in line]
    return out


def sources(cfg):
    """(file on the laptop, place here)"""
    robot = pathlib.Path(cfg["robot"])
    for sub in ("firmware/include", "firmware/src", "firmware/tools", "pi/static", "pi/models"):
        for f in sorted((robot / sub).rglob("*")):
            yield f, f.relative_to(robot).as_posix()
    for f in [robot / "firmware/platformio.ini", *sorted((robot / "pi").glob("*.py")), robot / "pi/htfmort-panel.service", robot / "pi/install_camera.sh"]:
        yield f, f.relative_to(robot).as_posix()
    for f in sorted(robot.glob("*")):
        if f.suffix in (".sh", ".ps1", ".bat"):
            yield f, "tools/" + f.name
    for f in sorted((robot / "notes").glob("*.md")):
        if f.name not in NOTES_PRIVATE:
            yield f, "docs/notes/" + f.name
    if cfg.get("pack"):
        for f in sorted((pathlib.Path(cfg["pack"]) / "tests").rglob("*")):
            p = "tests/" + f.relative_to(pathlib.Path(cfg["pack"]) / "tests").as_posix()
            if not TESTS_SKIP.search(p):
                yield f, p
    if cfg.get("cad"):
        cad = pathlib.Path(cfg["cad"])
        for f in sorted(cad.rglob("*")):
            p = f.relative_to(cad).as_posix()
            if p.startswith(("00_", "90_")) or ("/assembly_guide/" in p and f.suffix != ".pdf"):
                continue            # whole robot and bought parts belong to their makers
            yield f, "hardware/cad/" + p.replace("v15_new_not_printed_yet", "v15_on_the_robot").replace("v14_on_the_robot", "v14_older")


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for o in ("robot", "pack", "cad"):
        a.add_argument("--" + o)
    a.add_argument("--write", action="store_true")
    a.add_argument("--check", action="store_true")
    a.add_argument("--done", action="append", default=[])
    o = a.parse_args()
    cfg = load(LOCAL, {})
    given = {k: getattr(o, k) for k in ("robot", "pack", "cad") if getattr(o, k)}
    if given:
        cfg.update({k: str(pathlib.Path(v).resolve()) for k, v in given.items()})
        LOCAL.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    robot = pathlib.Path(cfg["robot"]) if cfg.get("robot") else None
    private = words(robot) if robot else []
    if o.check or not robot:
        listed = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT, capture_output=True).stdout.decode().split("\0")
        bad = [x for n in listed if n and (ROOT / n).is_file() for x in finds(n, (ROOT / n).read_bytes(), private)]
        print("\n".join(bad) if bad else "nothing private found")
        if not robot:
            print("the originals are not set: --robot <robot folder> --pack <project pack> --cad <3D ROBOT PARTS>")
        return 1 if bad else 0
    if not private:
        print("! github_private_words.txt is missing in the robot folder: names and addresses are not replaced")
    state, new, changed, hand, stop, same = load(STATE, {}), [], [], [], [], 0
    for src, name in sources(cfg):
        if not src.is_file() or SKIP.search(name):
            continue
        raw, here = src.read_bytes(), ROOT / name
        if name in BY_HAND:
            h = hashlib.sha1(raw.replace(b"\r\n", b"\n")).hexdigest()
            if name in o.done:
                state[name] = h
            elif state.get(name) != h:
                hand.append(name)
            continue
        out = clean(name, raw, private)
        old = here.read_bytes() if here.exists() else None
        if old is not None and (old == out or is_text(name) and old.replace(b"\r\n", b"\n") == out or picture(old) == picture(out)):
            same += 1
            continue
        bad = finds(name, out, private)
        if bad:
            stop += bad
            continue
        (changed if old is not None else new).append(name)
        if o.write:
            here.parent.mkdir(parents=True, exist_ok=True)
            here.write_bytes(out)
    if o.done:
        STATE.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    for title, names in (("new", new), ("changed", changed), ("NOT copied, something private in it", stop), ("carry over BY HAND, then --done <file>", hand)):
        if names:
            print(f"\n{title}: {len(names)}\n  " + "\n  ".join(names))
    print(f"\n{same} files are the same." + ("" if o.write or not new + changed else " Nothing written yet: add --write"))
    if o.write and any(n.endswith("robot.bin") or "/include/" in n or "/src/" in n for n in new + changed):
        print("next: pio run -d firmware, python tests/smoke_test.py, README table, commit")
    return 1 if stop else 0


if __name__ == "__main__":
    sys.exit(main())
