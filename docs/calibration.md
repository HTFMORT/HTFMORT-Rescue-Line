# Calibration

Charge the battery first. A weak battery changes how the robot drives and turns.

## 1. Camera angle

1. **Line > Camera & arm:** tilt the camera until the map starts close in front of the robot, then save the tilt.
2. Put the robot centred on a straight line and press **Calibrate**. It measures height and angles from the floor.

## 2. Black and green

1. Switch the run lights on, they change the colours.
2. Move **Black below x floor** until the line is fully marked and the seams of the mat are not.
3. Put a green square into view and press **Calibrate green**.

## 3. Turning point

After a green turn, the new line should be exactly under the robot. If it turned too late, make **Turn after crossing** smaller. **Learn turn point** does this by itself during runs.

## 4. Arm and claw

1. **Rescue:** move each servo with its slider and save the poses: arm down, arm up, claw open, claw closed.
2. Put a ball where the claw closes and press **Teach pickup spot**.
3. **Test grab** runs the movement without the camera.

After changing the arm or the camera mount, teach all of it again.

## Change one thing at a time

Watch the recording after each run (**Line > Seeing > Run logs and pictures**) before you touch a slider. The interactive guide at `/guide` explains every setting and has a list of symptoms.

The robot's settings are saved in `pi/config.json`. Make a copy of that file: it holds the taught poses.
