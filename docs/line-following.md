# Line following

One camera does the whole job. There are no reflectance sensors under the robot.

<img src="../media/gifs/line_following.gif" alt="Top: map of the floor with the marked line. Bottom: the robot" width="320">

## From picture to steering

1. **Floor map.** The camera's height, angle and place are known, so every picture is turned into a view from above, 4 mm per pixel, measured from the point the robot turns around.
2. **Black.** A pixel counts as black compared with the floor's brightness in the same row. That copes with shadows and with the robot's own light.
3. **The robot's line.** Of all black pieces, the one that continues the line under the robot is followed. Printed letters are rejected, because only part of them is as wide as the tape.
4. **Bends.** The line is traced and simplified, which gives a list of bends with angle and distance.
5. **Memory.** The camera can't see the last 19 cm in front of the turning point. The line is remembered there, using the measured way and the gyro.
6. **Steering** follows a point on that line 17 cm ahead.

## Special cases

| Situation | What the robot does |
|---|---|
| Green square before a crossing | Drives until the crossing is under its turning point, then turns 90 degrees with the gyro |
| Green on both sides | Turns around |
| Green behind the crossing | Ignores it |
| Sharp corner | Drives to its tip and turns, instead of cutting it |
| Zigzag and soft curves | Steers through |
| Gap | Keeps its heading until the line comes back |
| Line lost | Turns to the side it left the picture, then searches |
| Obstacle on the line | Drives around it, sized by the depth picture |
| Wall or block beside the line | Ignores it |
| Red strip across the line | Stops, end of the run |
| Silver strip | Starts the evacuation zone program (first version) |

## The way driven

The encoder of the left track measures how far the robot drives, the gyro how much it turns. The right encoder of our robot is dead, so its track is worked out from those two. If the encoder fails too, the program looks at how the edges on the floor move from one picture to the next, and as a last way it estimates from motor power and battery voltage.

The robot also remembers the line it came along, so it doesn't drive back when it loses the line.

## Every run is recorded

Each run leaves a CSV file, pictures of the key moments and a small video with the map in `pi/logs`. That's how most of the mistakes in the [notes](notes/line-following.md) were found.

## Simulated runs

<img src="../media/images/sim_paths.jpg" alt="Two simulated runs, the driven path is purple" width="100%">

The purple line is the path of the turning point, driven with the default settings. Left: green turns, a crossing and a corner. Right: an octagon with a 90 degree corner. More about it in [Testing](testing.md).
