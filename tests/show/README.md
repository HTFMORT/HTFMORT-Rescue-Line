# Song show tests (Dec 26, 2026)

Run with the Anaconda Python; the Pi server also needs `cv2` and `aiohttp`. Paths in `build.sh` point to this laptop.

- `build.sh <firmware folder> <out folder> [dll|wasm|fuzz]`: the firmware's face, stage, beat and lights as `core.dll` (tests), `show.wasm` (preview on the page: copy it to `pi/static/game`) and `core_f.dll` (array checks). `core.py` loads the dll.
- `mksong.py`: makes a song, lyrics and a video of our own in `mat/`.
- `t_page.py <pi folder> <phone|laptop> <port> [plain]`: from upload to show in Chrome with a simulated robot (`srv.py`). Works on a copy of the pi folder and keeps the finished show in `shows_<name>/`. Run it first, the next ones use that show.
- `t_play.py <pi folder> <shows folder> <song> [mix] [look] [out.png]`: whole show through the firmware code: serial load, leftovers, flashes, current.
- `t_page2.py <pi folder> <phone|laptop> <port>`: a video alone, video formats, save / back / list, only the video, requests during a run.
- `t_step2.py <pi folder> <older pi folder> <shows folder>`: save, back, list; `wall()` as before; everything stops when a run starts.
- `t_wire.py <pi folder> <shows folder>`: how long a command waits behind the show (full paths).
- `ledflash.py`: LED flashes with and without the show. `cost.py`: work per picture. `fuzz.py`: damaged lines. `same.py`: face without a show against an older build (`old/core.dll`). `t_shows.py`: lyrics files and guessed times. `look.py`: pictures of all scenes.
- `t_page3.py <pi folder> <phone|laptop> <port>`: sharp video in the page. `t_sharp.py <pi> <music> <song>`: which picture is on the screen and how late. `fuzz.py` and `t_wire.py <pi> <music> <song>` also work with a sharp show. In `../dance`: `t_stop.py <pi> <port>` (every way the dance must end), `t_moves.py <pi>` (the moves), `t_dance_page.py` (the page).
- `t_words.py <pi> <phone|laptop> <port>`: lyrics whose times come after the end of the song, tapping when the song ends too early, Arabic on dots and sharp video.
- `ui/`: the whole screen program with its pages under a show, as slow as the real chip. `STUB=<tests/beat/stub_f> build.sh <firmware> new.exe`, `lines.py`, `new.exe <page 0-5> lines.txt out.raw`, `check.py`. Run it after every change of ui.cpp, face.cpp or stage.cpp.
