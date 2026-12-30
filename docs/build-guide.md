# Build guide

<img src="../media/images/robot_see_through.jpg" alt="See-through picture of the robot with its cables" width="100%">

## Safety first

- An 8000 mAh LiPo can deliver hundreds of amps. Put a fuse behind it, insulate every open contact, and disconnect it before you change a wire.
- Set both converters with a multimeter **before** anything is connected: 5.15 to 5.2 V for the electronics (never above 5.3 V, that's the limit of the shield's power switch) and 6 V for the servos.
- For the first tests, put the robot on a box so the tracks turn in the air. Keep fingers away from the claw and the shoulder.
- STOP cuts the servo power too. The arm goes loose and can sink.

## 1. Print the parts

Use the STL files in [`hardware/cad`](../hardware/cad). They already lie the right way round. 0.2 mm layers, 3 walls and 15 % infill were used on the robot. Press the M3 inserts in with a soldering iron: the holes are 4.85 mm wide for the first 3.2 mm, then 4.2 mm.

## 2. Lower level

1. Motors and tracks on the chassis.
2. LED strip: one piece around the inside of the side plates, one under the base plate.
3. Battery and the two converters between the tracks.

## 3. Middle deck

1. Raspberry Pi on its rail and two pedestals, M2 x 8 with nuts.
2. Motor driver on its two rails.
3. Printed face on the front edge.

## 4. Upper deck

1. STM32 plate on its two rails, Nucleo in the pocket, shield on top.
2. PCA9685 on its two beams, relay module on its two rails.
3. Arm: base, shoulder servo, spine, piston, carriage, claw shells. The [picture guide](../hardware/cad/01_arm/v15_on_the_robot/assembly_guide/HTFMORT_arm_v15_assembly_guide.pdf) shows every screw.
4. Camera mount and OAK-D Lite, also with a [picture guide](../hardware/cad/02_camera/v15_on_the_robot/assembly_guide/HTFMORT_camera_assembly_guide.pdf).
5. Control panel at the back, speaker box below it.

<img src="../media/images/cad_speaker_mounting.jpg" alt="Mounting the speaker in its box" width="45%"> <img src="../media/images/cad_camera_support.jpg" alt="Assembling the new camera mount" width="50%">

The [animation](../media/gifs/assembly.gif) shows the same order.

## 5. Wire it

Follow [Wiring and pinout](wiring.md). Two mistakes are easy to make:

- The 14-pin screen cable is **not** one to one.
- The red wire of the motor driver's I2C cable stays unconnected.

## 6. Load the STM32

1. Open the `firmware` folder in VS Code with PlatformIO.
2. Check `include/config.h`: pins, motor channels, servo limits, number of LEDs.
3. Connect the ST-LINK USB of the Nucleo and press Upload.
4. Open the serial monitor at 115200 baud and type `HELP`.

Keep `set DUAL_BANK 1` in `platformio.ini`. The program is larger than 1 MB, and without that line the upload stops with "Verify Failed".

## 7. Set up the Raspberry Pi

1. Install Raspberry Pi OS (64 bit). In `raspi-config`, turn the serial login shell off and the serial port on.
2. From a Windows laptop in the same network, run `tools\update_pi.bat`. It finds the Pi, copies the program and installs two services: the web page starts with the Pi, and the robot opens its own Wi-Fi called HTFMORT when it knows none nearby. The password of that network is shown once.
   - Another user name than `pi`: `update_pi.bat -User yourname`
3. On the Pi, install the camera software once: `cd ~/htfmort/pi && bash install_camera.sh`
4. For the speaker, run `tools\speaker_setup.bat` once.

By hand instead: copy the `pi` folder to `~/htfmort/pi`, run `install_camera.sh`, copy `config.example.json` to `config.json`, then `~/htf-venv/bin/python server.py`.

The page is at `http://<address of the Pi>:8080`. The address is also on the robot's screen.

## 8. First check

1. The pills for page and STM32 are green and the battery voltage shows.
2. **Workshop > I2C scan** lists 0x40, 0x41, 0x44, 0x50 and 0x6A on bus 1. The motor driver (0x26) on bus 2 appears once its power is on.
3. Press ARM. Both relays click.
4. Move one motor channel at a time and note which is which. The numbers go into `config.h`.
5. Move each servo slowly to find its safe range, then save it under **Workshop > Servos**. Our first shoulder servo burned because it kept pushing against the chassis.

Then go on with [Calibration](calibration.md).
