# Tests

`smoke_test.py` is ready to run, see [docs/testing.md](../docs/testing.md).

Everything else are the workshop tools behind the [development notes](../docs/notes). They were written for one job each, on two different computers. Paths such as `/path/to/repo` and `/tmp/...` have to be changed before they run on yours.

| Folder | What it checks |
|---|---|
| `line/` | Simulated competition fields. Start with [`real-robot/`](line/real-robot), it behaves like the real robot |
| `calibrate/`, `encoders/` | The Calibrate page on simulated fields and recordings, the encoder readings |
| `ball-network/` | Makes the training pictures, trains and measures BallNet |
| `collect/` | Ball collecting with a simulated robot, replay of recorded pictures |
| `touch-screen/` | **The touch screen as it is today** on a PC: the real `ui.cpp`, `face.cpp` and `comms.cpp` with LVGL, random taps. With `both.py` together with the real web server |
| `screen-simulator/` | The version before that |
| `servo-guard/`, `servo-channels/`, `workshop/` | Current protection, servo channels and limits: the real firmware files on simulated chips, plus the page |
| `m7-emulator/` | The face as real Cortex-M7 code, to count time and memory |
| `beat/` | Face, lights and music on the beat, damaged serial lines, LED signal |
| `show/` | Song shows from upload to screen. `build.sh` makes `show.wasm` for the web page |
| `dance/` | Dance moves, and that STOP really stops them |
| `page/`, `shutdown/` | Web page in a browser: song from a video, animations, SHUTDOWN |
| `guide/` | The interactive settings guide at `/guide`: reads the robot's values, sends a change, undo |
| `robot-model/` | Makes the 3D robot of the page and the pictures on the touch screen from the CAD parts |
| `speaker/` | A sound card that is busy, late or gone |
| `fake_stm32.py` | Pretends to be the STM32 on a serial port |
