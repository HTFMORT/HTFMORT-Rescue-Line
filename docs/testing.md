# Testing without the robot

| Command | What it does |
|---|---|
| `python tests/smoke_test.py` | Starts the web server with a simulated robot and checks pages and telemetry. GitHub runs this after every change |
| `pio run -d firmware` | Builds the STM32 program. GitHub runs this too |
| `python server.py --sim` in `pi` | The whole web page with a simulated robot, floor and balls |

## Simulated line fields

`pi/simfield.py` draws competition fields: curves, crossings, green squares, gaps, obstacles, corners, an octagon and more. A virtual robot drives on them with the real program. It can be made as weak and as slow as the real one was in its run logs.

```bash
cp -r pi /tmp/pi && cp pi/config.example.json /tmp/pi/config.json
cd tests/line/real-robot
python runf.py /tmp/pi f_octa90 cam /tmp/out
```

The last folder then holds a picture of the driven path, the log and the result. `runf.py` takes a **copy** of the `pi` folder because it writes there.

What the simulator can't show: slipping tracks, ramps, seesaws, reflections and loose cables. A change counts as finished only after it worked on the mat.

## The other test programs

[`tests/README.md`](../tests/README.md) lists them: the touch screen on a PC, the face as Cortex-M7 code in an emulator, damaged serial lines, a sound card that disappears.
