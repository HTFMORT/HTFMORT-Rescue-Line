"""
Buzzer songs for the party moods and the jackpot (robot + web page).

Each song: name, tempo (beats per minute), notes "NOTE:beats", R = rest.
NOTE = letter + optional # or b + octave, e.g. C5, F#5, Bb4 (A4 = 440 Hz).
The passive buzzer is loudest around 1-3 kHz, so most tunes sit in octaves 5-6.

Run:  python tools/songs.py
It writes include/songs.h (firmware) and the SONGS block in ../pi/static/index.html.
Only public-domain melodies (traditional, or written before 1929).
"""
import os
import re

SONGS = [
    ("Jingle Bells", 190, """
        E5:1 E5:1 E5:2  E5:1 E5:1 E5:2  E5:1 G5:1 C5:1.5 D5:.5 E5:4
        F5:1 F5:1 F5:1.5 F5:.5 F5:1 E5:1 E5:1 E5:.5 E5:.5 E5:1 D5:1 D5:1 E5:1 D5:2 G5:2
        E5:1 E5:1 E5:2  E5:1 E5:1 E5:2  E5:1 G5:1 C5:1.5 D5:.5 E5:4
        F5:1 F5:1 F5:1.5 F5:.5 F5:1 E5:1 E5:1 E5:.5 E5:.5 G5:1 G5:1 F5:1 D5:1 C5:4"""),
    ("Merry Christmas", 160, """
        D5:1 G5:1 G5:.5 A5:.5 G5:.5 F#5:.5 E5:1 C5:1 E5:1
        A5:1 A5:.5 B5:.5 A5:.5 G5:.5 F#5:1 D5:1 D5:1
        B5:1 B5:.5 C6:.5 B5:.5 A5:.5 G5:1 E5:1 D5:.5 D5:.5 E5:1 A5:1 F#5:1 G5:3"""),
    ("Deck the Halls", 150, """
        G5:1.5 F5:.5 E5:1 D5:1 C5:1 D5:1 E5:1 C5:1 D5:.5 E5:.5 F5:.5 D5:.5 E5:1.5 D5:.5 C5:1 B4:1 C5:2
        G5:1.5 F5:.5 E5:1 D5:1 C5:1 D5:1 E5:1 C5:1 D5:.5 E5:.5 F5:.5 D5:.5 E5:1.5 D5:.5 C5:1 B4:1 C5:2
        D5:1.5 E5:.5 F5:1 D5:1 E5:1.5 F5:.5 G5:1 D5:1 E5:.5 F#5:.5 G5:1 A5:.5 B5:.5 C6:1 B5:1 A5:1 G5:2
        G5:1.5 F5:.5 E5:1 D5:1 C5:1 D5:1 E5:1 C5:1 A5:.5 A5:.5 A5:.5 A5:.5 G5:1.5 F5:.5 E5:1 D5:1 C5:2"""),
    ("Silent Night", 110, """
        G5:1.5 A5:.5 G5:1 E5:3  G5:1.5 A5:.5 G5:1 E5:3  D6:2 D6:1 B5:3  C6:2 C6:1 G5:3
        A5:2 A5:1 C6:1.5 B5:.5 A5:1 G5:1.5 A5:.5 G5:1 E5:3  A5:2 A5:1 C6:1.5 B5:.5 A5:1 G5:1.5 A5:.5 G5:1 E5:3
        D6:2 D6:1 F6:1.5 D6:.5 B5:1 C6:3 E6:3  C6:1.5 G5:.5 E5:1 G5:1.5 F5:.5 D5:1 C5:6"""),
    ("Tetris", 150, """
        E6:1 B5:.5 C6:.5 D6:1 C6:.5 B5:.5 A5:1 A5:.5 C6:.5 E6:1 D6:.5 C6:.5 B5:1.5 C6:.5 D6:1 E6:1 C6:1 A5:1 A5:2
        R:.5 D6:1 F6:.5 A6:1 G6:.5 F6:.5 E6:1.5 C6:.5 E6:1 D6:.5 C6:.5 B5:1 B5:.5 C6:.5 D6:1 E6:1 C6:1 A5:1 A5:2"""),
    ("Mountain King", 170, """
        A5:.5 B5:.5 C6:.5 D6:.5 E6:.5 C6:.5 E6:1 D#6:.5 B5:.5 D#6:1 D6:.5 A#5:.5 D6:1
        A5:.5 B5:.5 C6:.5 D6:.5 E6:.5 C6:.5 E6:.5 A6:.5 G6:.5 E6:.5 C6:.5 E6:.5 G6:2
        A5:.5 B5:.5 C6:.5 D6:.5 E6:.5 C6:.5 E6:1 D#6:.5 B5:.5 D#6:1 D6:.5 A#5:.5 D6:1
        A5:.5 B5:.5 C6:.5 D6:.5 E6:.5 C6:.5 E6:.5 A6:.5 G6:.5 E6:.5 C6:.5 E6:.5 A6:2"""),
    ("Toccata", 100, """
        A6:.25 G6:.25 A6:2.5 R:.5 G6:.25 F6:.25 E6:.25 D6:.25 C#6:1 D6:2 R:1
        A5:.25 G5:.25 A5:2.5 R:.5 E5:.5 F5:.5 C#5:.5 D5:2 R:1
        A4:.25 G4:.25 A4:2.5 R:.5 G4:.25 F4:.25 E4:.25 D4:.25 C#4:1 D4:3"""),
    ("Ode to Joy", 130, """
        E5:1 E5:1 F5:1 G5:1 G5:1 F5:1 E5:1 D5:1 C5:1 C5:1 D5:1 E5:1 E5:1.5 D5:.5 D5:2
        E5:1 E5:1 F5:1 G5:1 G5:1 F5:1 E5:1 D5:1 C5:1 C5:1 D5:1 E5:1 D5:1.5 C5:.5 C5:2"""),
    ("Fur Elise", 140, """
        E6:.5 D#6:.5 E6:.5 D#6:.5 E6:.5 B5:.5 D6:.5 C6:.5 A5:1 R:.5 C5:.5 E5:.5 A5:.5 B5:1 R:.5 E5:.5 G#5:.5 B5:.5
        C6:1 R:.5 E5:.5 E6:.5 D#6:.5 E6:.5 D#6:.5 E6:.5 B5:.5 D6:.5 C6:.5 A5:1 R:.5 C5:.5 E5:.5 A5:.5
        B5:1 R:.5 E5:.5 C6:.5 B5:.5 A5:2"""),
    ("Can-can", 170, """
        C5:1 D5:.5 F5:.5 E5:.5 D5:.5 G5:1 G5:1 G5:.5 A5:.5 E5:.5 F5:.5 D5:1 D5:1 D5:.5 F5:.5 E5:.5 D5:.5
        C5:.5 C6:.5 B5:.5 A5:.5 G5:.5 F5:.5 E5:.5 D5:.5
        C5:1 D5:.5 F5:.5 E5:.5 D5:.5 G5:1 G5:1 G5:.5 A5:.5 E5:.5 F5:.5 D5:1 D5:1 D5:.5 F5:.5 E5:.5 D5:.5
        C5:.5 G5:.5 D5:.5 E5:.5 C5:2"""),
    ("Entertainer", 110, """
        D5:.5 D#5:.5 E5:.5 C6:1 E5:.5 C6:1 E5:.5 C6:2.5 C6:.5 D6:.5 D#6:.5 E6:.5 C6:.5 D6:.5 E6:1 B5:.5 D6:1 C6:2
        D5:.5 D#5:.5 E5:.5 C6:1 E5:.5 C6:1 E5:.5 C6:2.5 A5:.5 G5:.5 F#5:.5 A5:.5 C6:.5 E6:1 D6:.5 C6:.5 A5:.5 D6:2"""),
    ("Turkish March", 120, """
        B5:.25 A5:.25 G#5:.25 A5:.25 C6:1 D6:.25 C6:.25 B5:.25 C6:.25 E6:1
        F6:.25 E6:.25 D#6:.25 E6:.25 B6:.25 A6:.25 G#6:.25 A6:.25 B6:.25 A6:.25 G#6:.25 A6:.25 C7:2"""),
    ("Nachtmusik", 130, """
        G5:1 R:.5 D5:.5 G5:1 R:.5 D5:.5 G5:.5 D5:.5 G5:.5 B5:.5 D6:2
        C6:1 R:.5 A5:.5 C6:1 R:.5 A5:.5 C6:.5 A5:.5 F#5:.5 A5:.5 D5:2"""),
    ("Happy Birthday", 120, """
        G5:.75 G5:.25 A5:1 G5:1 C6:1 B5:2 G5:.75 G5:.25 A5:1 G5:1 D6:1 C6:2
        G5:.75 G5:.25 G6:1 E6:1 C6:1 B5:1 A5:2 F6:.75 F6:.25 E6:1 C6:1 D6:1 C6:2"""),
    ("Twinkle", 130, """
        C5:1 C5:1 G5:1 G5:1 A5:1 A5:1 G5:2 F5:1 F5:1 E5:1 E5:1 D5:1 D5:1 C5:2
        G5:1 G5:1 F5:1 F5:1 E5:1 E5:1 D5:2 G5:1 G5:1 F5:1 F5:1 E5:1 E5:1 D5:2
        C5:1 C5:1 G5:1 G5:1 A5:1 A5:1 G5:2 F5:1 F5:1 E5:1 E5:1 D5:1 D5:1 C5:2"""),
    ("La Cucaracha", 180, """
        C5:.5 C5:.5 C5:.5 F5:1 A5:1.5 R:.5 C5:.5 C5:.5 C5:.5 F5:1 A5:1.5 R:1
        F5:.5 F5:.5 E5:.5 E5:.5 D5:.5 D5:.5 C5:2 R:1
        C5:.5 C5:.5 C5:.5 E5:1 G5:1.5 R:.5 C5:.5 C5:.5 C5:.5 E5:1 G5:1.5 R:1
        C6:.5 D6:.5 C6:.5 A#5:.5 A5:.5 G5:.5 F5:2"""),
]
# short ones (not in the list): jackpot start, slot lose
CHARGE = ("Charge", 150, "G5:.33 C6:.33 E6:.34 G6:.75 E6:.25 G6:2")
FUNERAL = ("Funeral", 100, "A#5:1 A#5:.75 A#5:.25 A#5:1 C#6:.75 C6:.25 C6:.75 A#5:.25 A#5:.75 A5:.25 A#5:2")

# which song each party mood plays unless one is picked (index into SONGS, -1 = police siren)
MOOD_SONG = {"CHILL": "Silent Night", "DISCO": "Tetris", "RAVE": "Mountain King", "FIRE": "Toccata",
             "OCEAN": "Ode to Joy", "LOVE": "Fur Elise", "RAINBOW": "Jingle Bells", "POLICE": None}
JACKPOT_SONG = "Jingle Bells"

NAMES = {"C": -9, "D": -7, "E": -5, "F": -4, "G": -2, "A": 0, "B": 2}


def hz(note):
    m = re.fullmatch(r"([A-G])([#b]?)(\d)", note)
    if not m:
        raise ValueError(note)
    n = NAMES[m.group(1)] + {"#": 1, "b": -1, "": 0}[m.group(2)] + (int(m.group(3)) - 4) * 12
    return round(440 * 2 ** (n / 12))


def notes(song, loop_rest=600):
    name, bpm, text = song
    beat = 60000 / bpm
    out = []
    for tok in text.split():
        n, b = tok.split(":")
        ms = round(float(b) * beat)
        out.append((0 if n == "R" else hz(n), ms))
    if loop_rest:
        out.append((0, loop_rest))
    return out


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    names = [s[0] for s in SONGS]
    h = ["// GENERATED by tools/songs.py - edit the songs there, then run: python tools/songs.py",
         "#pragma once", "#include <Arduino.h>", "", "namespace Songs {", "",
         "struct Note { uint16_t hz; uint16_t ms; };   // hz 0 = rest",
         "struct Song { const char *name; const Note *notes; uint16_t n; };", ""]
    js = []
    for i, s in enumerate(SONGS + [CHARGE, FUNERAL]):
        ns = notes(s, loop_rest=600 if i < len(SONGS) else 0)
        var = "S%d" % i if i < len(SONGS) else s[0].upper()
        body = ", ".join("{%d, %d}" % x for x in ns)
        h.append("static const Note %s[] = {%s};" % (var, body))
        js.append('["%s",[%s]]' % (s[0], ",".join("[%d,%d]" % x for x in ns)))
    h.append("")
    h.append("static const Song LIST[] = {")
    for i, s in enumerate(SONGS):
        h.append('  {"%s", S%d, sizeof(S%d) / sizeof(Note)},' % (s[0], i, i))
    h.append("};")
    h.append("static const uint8_t COUNT = %d;" % len(SONGS))
    h.append("static const Song CHARGE_SONG = {\"Charge\", CHARGE, sizeof(CHARGE) / sizeof(Note)};")
    h.append("static const Song FUNERAL_SONG = {\"Funeral\", FUNERAL, sizeof(FUNERAL) / sizeof(Note)};")
    h.append("// party mood -> song (-1 = police siren): " + ", ".join(MOOD_SONG))
    h.append("static const int8_t MOOD_SONG[] = {%s};" % ", ".join(
        str(names.index(v)) if v else "-1" for v in MOOD_SONG.values()))
    h.append("static const uint8_t JACKPOT_SONG = %d;   // %s" % (names.index(JACKPOT_SONG), JACKPOT_SONG))
    h.append("")
    h.append("}  // namespace Songs")
    with open(os.path.join(here, "..", "include", "songs.h"), "w", newline="\n") as f:
        f.write("\n".join(h) + "\n")
    # web page: the same tunes (last two = charge, funeral)
    page = os.path.join(here, "..", "..", "pi", "static", "index.html")
    if os.path.exists(page):
        with open(page, encoding="utf-8") as f:
            t = f.read()
        block = "/*SONGS-BEGIN*/const SONGS = [%s];/*SONGS-END*/" % ",\n".join(js)
        t2, k = re.subn(r"/\*SONGS-BEGIN\*/.*?/\*SONGS-END\*/", lambda m: block, t, flags=re.S)
        if k:
            with open(page, "w", encoding="utf-8", newline="") as f:
                f.write(t2)
            print("updated", page)
    print("wrote include/songs.h:", len(SONGS), "songs")


if __name__ == "__main__":
    main()
