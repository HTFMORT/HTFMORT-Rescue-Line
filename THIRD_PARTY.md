# Work by others

| What | Where | Licence |
|---|---|---|
| [LVGL](https://github.com/lvgl/lvgl) 9.2.2 | downloaded by PlatformIO, settings in `firmware/include/lv_conf.h` | MIT |
| [Adafruit NeoPixel](https://github.com/adafruit/Adafruit_NeoPixel) | downloaded by PlatformIO | LGPL-3.0 |
| [STM32duino core](https://github.com/stm32duino/Arduino_Core_STM32) | downloaded by PlatformIO | several, see the project |
| [three.js](https://github.com/mrdoob/three.js) | bundled in `pi/static/game/robot3d.js` | MIT, Copyright 2010-2026 Three.js Authors |
| [YuNet](https://github.com/opencv/opencv_zoo) face detector | `pi/models/yunet.onnx` | MIT, `pi/models/LICENSE_yunet.txt` |
| [NanoDet](https://github.com/opencv/opencv_zoo) object detector | `pi/models/nanodet.onnx` | Apache 2.0, `pi/models/LICENSE_nanodet.txt` |
| "Evacuation Zone" pictures by the team Overengineering, on Roboflow | 2896 training pictures for `pi/models/ballnet.onnx`. The pictures are not in this repository | CC BY 4.0 |
| [Chakra Petch](https://github.com/m4rc1e/Chakra-Petch) font | `pi/static/game/*.woff2`, `firmware/src/ui_font_cp*.c` | SIL OFL 1.1, `pi/static/game/FONT_LICENSE.txt` |
| [Noto Sans Arabic](https://fonts.google.com/noto) font | `pi/static/game/noto-sans-arabic.woff2` | SIL OFL 1.1, `pi/static/game/FONT_LICENSE.txt` |
| [DepthAI](https://github.com/luxonis/depthai-core), [OpenCV](https://github.com/opencv/opencv), [NumPy](https://github.com/numpy/numpy), [aiohttp](https://github.com/aio-libs/aiohttp), [pySerial](https://github.com/pyserial/pyserial) | installed on the Pi | see each project |

The buzzer tunes in `firmware/include/songs.h` are own arrangements of old melodies (folk songs, carols and classical pieces) whose composers' rights have expired.

## Bought parts

The CAD models of bought parts (chassis, Nucleo board, camera, motor driver, servos, linear actuator) belong to their makers and are **not** in this repository. The simplified robot on the web page (`pi/static/game/robot.bin`) and the pictures show their outer shape.

- STM32 Nucleo-H753ZI: ST, board MB1364
- OAK-D Lite: [Luxonis hardware files](https://github.com/luxonis/depthai-hardware)
- Tracked chassis: Hiwonder
- 4-channel motor driver: Yahboom

All product names and logos belong to their owners.
