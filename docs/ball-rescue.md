# Ball rescue

<img src="../media/gifs/rescue.gif" alt="Top: camera of the robot. Bottom: the claw closes around the ball" width="320">

## Finding a ball

Two methods look at every picture:

- **Shape:** circles in the colour picture that have a real outline.
- **Depth:** bumps that stick out of the floor.

A circle that is flat in the depth picture is only printed on the floor and is thrown away. What's left is tracked from picture to picture, so one bad frame doesn't lose it. Close to the claw the camera has no depth, so the locked ball is followed by its look.

## Collecting it

1. **Aim:** short turns. The robot learns how far one pulse turns it on this floor.
2. **Approach:** it drives until the ball sits exactly where a ball sat when the pickup spot was taught.
3. **Grab:** claw open, arm down, piston out, claw closed, piston in, arm up.

The arm positions are taught by moving the real arm with sliders and saving them, see [Calibration](calibration.md).

The claw is a sphere cut in half, so a ball can't roll out once it's closed.

## Not done yet

The evacuation zone needs its own strategy: searching the room, telling silver from black, finding the corners and the exit. A first version exists, but it only ran in the simulator.
