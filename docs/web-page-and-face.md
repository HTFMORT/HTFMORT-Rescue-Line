# Web page, touch screen and face

## Web page

`http://<address of the Pi>:8080`, on a phone or a laptop.

<img src="../media/images/web_robot.jpg" alt="Robot tab" width="100%">

| Tab | What's there |
|---|---|
| Robot | 3D model that moves with the robot, battery, currents, temperatures, state of every module |
| Line | Floor map in true size, run counters, live graphs, all settings |
| Calibrate | Black, green, red, silver, camera position and driven distance, each with Undo |
| Drive | Drive pad, arm, piston, encoder readings |
| Rescue | Camera with the detected balls, teach and collect |
| Workshop | Everything about the servos (channels, limits, positions), motor limit, face, LEDs, I2C scan, console |
| Arcade, Music, War | Mini games with play chips, music player with own songs, a small animated story |

ARM, STOP, battery and temperatures are always visible. During a run, everything that isn't needed for driving stops.

`/guide` opens an interactive guide to all line settings. It draws what each slider changes and can send the values to the robot. It starts with a list of what is new and says for each point if it was seen on the real robot or only in the simulator. A small simulated robot drives six test courses with the line map on or off.

Two small pixel robots, Mort and Vita, live on the page. They never send a command, and they can be switched off.

## Touch screen

<img src="../media/images/robot_face_on.jpg" alt="Control panel with the face" width="100%">

Pages for robot, line, monitor, calibrate, arcade and tools, all made for watching and analysing. After 30 seconds without a touch, or at the start of a run, the face appears. Three quick taps bring the menu back.

## The face

- During a run it shows what the program thinks: eyes to the side of the turn, surprise at a green square, worry when the line is gone.
- When the robot is idle, it looks around: movement, a waving hand, a cup, a cat. Pictures are not saved, and it doesn't recognise people.
- Poke its eye and it complains. Stroke it and it purrs.
- With music on, it dances to the beat. The LED strip follows too.
- A song can get its own show with lyrics, also in Arabic.

<img src="../media/images/song_show_scenes.jpg" alt="Scenes of a song show" width="60%">

The face is not made with a graphics library. Every shape is calculated on the STM32, and only the tiles that changed are sent to the screen.
