# Calibration

Charge the battery first. A weak battery changes how the robot drives and turns.

The **Calibrate** tab of the web page has a card for everything, with the camera picture next to it. Every card shows the old and the new value and has an Undo. The touch screen has the same cards, except the driven distance. (Built on December 29, 2026; tested on recordings and in the simulator, the first try on the mat is still open.)

## 1. Camera position

1. **Line > Camera & arm:** tilt the camera until the map starts close in front of the robot, then save the tilt.
2. Put the robot centred on a straight line and press the button on **Camera position**. It measures height and angles from the floor. This is the only card that needs a straight line, so do it at home.

With **Preview** on, the picture shows the length of the black line in centimetres. Lay a ruler beside it to see if the camera position is right.

## 2. Colours

Switch the run lights on first, they change the colours.

| Card | What to put in front of the camera |
|---|---|
| Black line | At least 6 cm of line, mostly floor around it |
| Green squares | One or more squares |
| Red goal strip | The strip, no carpet beside it |
| Silver strip | The strip straight ahead, after calibrating black |

## 3. Driven distance

Press **Start here**, drive exactly 1 m on the Drive tab, press **Save**.

## 4. Turning point

After a green turn, the new line should be exactly under the robot. If it turned too late, make **Turn after crossing** smaller. **Learn turn point** does this by itself during runs.

## 5. Servos, arm and claw

1. **Workshop > Servos:** check the channels, then find the minimum and maximum of every servo, one hand on STOP.
2. In the same place, move each servo with its slider and save the positions: arm down, arm up, claw open, claw closed.
3. Put a ball where the claw closes and press **Teach pickup spot** (Rescue tab).
4. **Test grab** runs the movement without the camera.

After changing the arm or the camera mount, teach all of it again.

## Change one thing at a time

Watch the recording after each run (**Line > Seeing > Run logs and pictures**) before you touch a slider. The interactive guide at `/guide` explains every setting and has a list of symptoms.

The robot's settings are saved in `pi/config.json`. Make a copy of that file: it holds the taught poses.
