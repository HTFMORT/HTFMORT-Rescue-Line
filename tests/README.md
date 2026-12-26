# Tests

`smoke_test.py` is ready to run, see [docs/testing.md](../docs/testing.md).

Everything else are the workshop tools behind the [development notes](../docs/notes). They were written for one job each, on two different computers. Paths such as `/path/to/repo` and `/tmp/...` have to be changed before they run on yours.

| Folder | What it checks |
|---|---|
| `line/` | Simulated competition fields. Start with [`real-robot/`](line/real-robot), it behaves like the real robot |
| `collect/` | Ball collecting with a simulated robot, replay of recorded pictures |
| `screen-simulator/` | Menu and face on a PC: the real `ui.cpp` and `face.cpp` with LVGL, random taps |
| `m7-emulator/` | The face as real Cortex-M7 code, to count time and memory |
| `beat/` | Face, lights and music on the beat, damaged serial lines, LED signal |
| `show/` | Song shows from upload to screen. `build.sh` makes `show.wasm` for the web page |
| `dance/` | Dance moves, and that STOP really stops them |
| `speaker/` | A sound card that is busy, late or gone |
| `fake_stm32.py` | Pretends to be the STM32 on a serial port |
