<p align="center">
  <img src="media/images/hero.jpg" alt="HTFMORT, a tracked rescue robot with an arm, a camera and a screen with a face" width="100%">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/STM32-H753ZI-03234B?logo=stmicroelectronics&logoColor=white" alt="STM32 H753ZI">
  <img src="https://img.shields.io/badge/Raspberry%20Pi-5-C51A4A?logo=raspberrypi&logoColor=white" alt="Raspberry Pi 5">
  <img src="https://img.shields.io/badge/PCB-EasyEDA%20%2B%20JLCPCB-1765F6" alt="PCB made with EasyEDA and JLCPCB">
  <img src="https://img.shields.io/badge/code-MIT-2ea44f" alt="Code: MIT">
  <img src="https://img.shields.io/badge/hardware-CERN--OHL--P%202.0-orange" alt="Hardware: CERN-OHL-P 2.0">
</p>

<p align="center">
  <a href="https://www.tiktok.com/@htfmort.robot"><img src="https://img.shields.io/badge/TikTok-@htfmort.robot-000000?logo=tiktok&logoColor=white" alt="TikTok"></a>
  <a href="https://www.instagram.com/htfmort.robot"><img src="https://img.shields.io/badge/Instagram-@htfmort.robot-E4405F?logo=instagram&logoColor=white" alt="Instagram"></a>
</p>

HTFMORT is the robot I'm building for **RoboCup Junior Rescue Line 2027**. It follows a black line, turns at green squares, drives around obstacles, finds the balls that stand for victims and picks them up with its own arm.

I'm Mohamed Fouda, and this repository holds the whole robot: the circuit board I designed, the 3D-printed parts, the program of both computers, and the notes on what worked and what didn't.

<table>
  <tr>
    <td width="25%"><img src="media/gifs/rescue.gif" alt="The claw closes around a silver ball and lifts it"></td>
    <td width="25%"><img src="media/gifs/line_following.gif" alt="Top: what the robot sees. Bottom: the robot on the line"></td>
    <td width="25%"><img src="media/gifs/from_3d_to_real.gif" alt="The 3D model turns into the real robot"></td>
    <td width="25%"><img src="media/gifs/face.gif" alt="The face reacts when somebody pokes its eye"></td>
  </tr>
  <tr>
    <td align="center">Picks up a victim</td>
    <td align="center">Follows the line</td>
    <td align="center">From CAD to reality</td>
    <td align="center">Doesn't like being poked</td>
  </tr>
</table>

**Watch it:** six short films play in the [gallery](media/README.md). Two longer ones to download: [the whole story](https://github.com/HTFMORT/HTFMORT-Rescue-Line/raw/main/media/videos/0_the_whole_story.mp4) (1:53) and [the assembly in 3D](https://github.com/HTFMORT/HTFMORT-Rescue-Line/raw/main/media/videos/7_assembly_film.mp4) (1:56).

## What it can do

- **Follow the line** with one camera. The picture is turned into a map of the floor in millimetres, so the robot knows how far away every bend is.
- **Turn at green squares**, also two in a row and dead ends, with the gyro closing each turn.
- **Find and collect balls.** A small neural network we trained for silver and black balls looks at the picture, then the geometry is checked, so a printed circle on the floor doesn't fool it.
- **Protect itself.** If a servo pushes against something for a second, all servos let go and the robot says why.
- **Show what it's doing.** A web page has live graphs, the camera, a 3D model that moves with the robot and every setting.
- **Have a personality.** The touch screen on its back shows an animated face that reacts to the run, the camera, music and fingers.

## How it works

Two computers share the work. The Raspberry Pi looks and decides, the STM32 moves and measures.

```mermaid
flowchart LR
  CAM["OAK-D Lite<br/>colour + depth"] -->|USB 3| PI["Raspberry Pi 5<br/>vision, line, web page, sound"]
  PI <-->|"UART 921600 baud"| STM["STM32 H753ZI<br/>on my shield board"]
  PHONE["Phone or laptop"] <-->|"Wi-Fi, port 8080"| PI
  PI --> AMP["Amplifier + speaker"]
  STM --> SCREEN["Touch screen with the face"]
  STM -->|I2C| YB["Motor driver"] --> TRACKS["Tracks + arm piston"]
  STM -->|I2C| PCA["PCA9685"] --> SERVOS["Shoulder, claws, camera tilt"]
  STM --> LEDS["120 LEDs, relays, buzzer"]
  SENSORS["Gyro, 2 current sensors, battery"] --> STM
```

If the Pi goes silent, the STM32 stops the motors after 0.4 seconds. Nothing moves until somebody presses ARM.

## The board

<img src="media/images/board_i2c_bus.jpg" alt="The shield board with its data bus lit up" width="100%">

The shield plugs onto the Nucleo and replaces a nest of jumper wires: 87.6 × 151 mm, two copper layers, 118 nets, 72 parts assembled by JLCPCB. It switches between converter and USB power by itself, measures the current of motors and servos separately, and carries the gyro, memory, level shifter and nine status lights.

Schematic, KiCad files, Gerbers and parts lists: [`hardware/pcb`](hardware/pcb)

| | | |
|---|---|---|
| <img src="media/images/photo_board.jpg" alt="The assembled board"> | <img src="media/images/photo_board_on_robot.jpg" alt="The board mounted on the robot"> | <img src="media/images/photo_wired.jpg" alt="The electronics running"> |
| Assembled | On the robot | Running |

## The build

<img src="media/gifs/assembly.gif" alt="3D animation of the robot being assembled" width="100%">

All supports, the arm, the camera mount, the control panel and the speaker box are printed on a Bambu Lab A1. There are STEP files for changing them, STL files for printing them, and Fusion 360 scripts that rebuild the newest parts from parameters.

<img src="media/images/photo_arm_camera.jpg" alt="The new arm with its blue claws and the new camera mount on the robot" width="100%">

The newest parts on the robot, December 30, 2026: arm v15 and camera mount v15.

CAD files and print settings: [`hardware/cad`](hardware/cad)

## The web page

| | |
|---|---|
| <img src="media/images/web_robot.jpg" alt="Robot tab with the 3D model"> | <img src="media/images/web_line.jpg" alt="Line tab during a simulated run"> |

You can try it without a robot. The server has a simulator with a fake STM32 and a virtual floor:

```bash
git clone https://github.com/HTFMORT/HTFMORT-Rescue-Line.git
cd HTFMORT-Rescue-Line/pi
pip install aiohttp pyserial numpy opencv-python-headless
cp config.example.json config.json
python server.py --sim
```

Then open <http://localhost:8080>.

## Build your own

| Step | Where |
|---|---|
| 1. What you need | [Bill of materials](docs/bill-of-materials.md) |
| 2. Print, assemble and set up | [Build guide](docs/build-guide.md) |
| 3. Connect everything | [Wiring and pinout](docs/wiring.md) |
| 4. Teach it your line, your green and your ball | [Calibration](docs/calibration.md) |

## Where to find things

| Folder | What's in it |
|---|---|
| [`firmware/`](firmware) | STM32 program (PlatformIO, C++): motors, servos, sensors, lights, touch screen, face |
| [`pi/`](pi) | Raspberry Pi program (Python): camera, line following, ball collecting, sound, web page |
| [`hardware/pcb/`](hardware/pcb) | The shield board |
| [`hardware/cad/`](hardware/cad) | The printed parts |
| [`docs/`](docs) | Guides, and the development notes with every mistake we found |
| [`tools/`](tools) | Scripts that set up and update the Pi from a Windows laptop |
| [`tests/`](tests) | Simulators and test programs |
| [`media/`](media) | Pictures, animations and films |

## Where the project stands

| Part | State, December 30, 2026 |
|---|---|
| Shield board v1.0b | Works on the robot |
| Driving, arm, sensors, screen, web page | Work on the robot |
| Picking up a ball | Works on the robot |
| Green squares and dead ends | Work on the robot |
| Octagon with the corner behind it | Works on the robot, about 11 of 12 passes on December 30. The fix for the missed one is simulator only |
| Half squares and zigzags, one way of driving for every bend ("Line map") | Tried on the robot on Dec 30: drove badly, because the robot moves 2 to 4 cm sideways in every turn on the spot. Off by default |
| Obstacles | Work in the simulator, not proven on the robot |
| Ramps | The tracks still slip at the start of the climb |
| Evacuation zone | First version, simulator only |
| Camera mount v15 | Works on the robot, with a small wiggle that we leave for now |
| Arm v15 | Printed and mounted on the robot, first grab with it still to come |
| BallNet, our own network for silver and black balls | Measured on recordings and in the simulator, not on the robot yet |
| Calibrate page, servo and motor limits, touch screen 3.1, song from a video | Built and tested in the simulator, not on the robot yet |

## Built with Claude

RoboCup Junior asks teams to say which AI tools they used and how, and I want to be open about it anyway.

I worked on this robot together with **Claude** (by Anthropic; Opus 5.6 when this was written). The idea, the decisions, the parts, the soldering, the wiring, the printing, the assembly and every test on the real robot are mine. I designed the board and the first mechanical parts, and Claude checked them and suggested fixes. Claude wrote most of the code in this repository from my descriptions, my test videos and the robot's run logs, modelled the newer 3D parts as scripts, and made the 3D animation and these documents.

A typical round looked like this: I test on the mat, film what goes wrong, we find the reason in the logs, Claude changes the program, and I test again. The [development notes](docs/notes) show that work, including the times the first explanation was wrong.

## Thanks

- **[EasyEDA](https://easyeda.com), [OSHWLab](https://oshwlab.com) and [JLCPCB](https://jlcpcb.com)**, who sponsored the board through the OSHWLab Spark 2026 programme.
- The people behind [STM32duino](https://github.com/stm32duino), [LVGL](https://lvgl.io), [DepthAI](https://github.com/luxonis/depthai-core), [OpenCV](https://opencv.org), [three.js](https://threejs.org) and the other open projects listed in [THIRD_PARTY.md](THIRD_PARTY.md).

## Licence

Code: [MIT](LICENSE). Board and printed parts: [CERN-OHL-P 2.0](licenses/CERN-OHL-P-2.0.txt). Documents, pictures and animations: [CC BY 4.0](licenses/CC-BY-4.0.txt). Parts made by others keep their own licence, see [THIRD_PARTY.md](THIRD_PARTY.md).

If you build something with it, tag [@htfmort.robot](https://www.instagram.com/htfmort.robot). I'd love to see it.
