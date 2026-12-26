# Raspberry Pi program

Python web server with camera, line following, ball collecting and sound.

```bash
cp config.example.json config.json
python server.py --sim                  # on any computer, without a robot
~/htf-venv/bin/python server.py         # on the robot
```

`--no-camera` starts without the camera, `--port` and `--baud` choose the serial port, `--http` the port of the page.

- `config.json` holds the taught arm poses and the pickup spot of **your** robot. It's not in this repository, and it should never be overwritten by an update.
- Setup on a new Pi: [build guide](../docs/build-guide.md), step 7.
- What each file does: [software overview](../docs/software.md)
