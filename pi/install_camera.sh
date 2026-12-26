#!/usr/bin/env bash
# One-time setup on the Raspberry Pi 5 for the OAK-D Lite camera.
#   cd ~/htfmort/pi && bash install_camera.sh
# Makes a Python environment in ~/htf-venv with DepthAI + OpenCV, and lets
# normal users open the OAK over USB. The old packages (aiohttp, pyserial)
# still come from apt and are shared with the venv.
set -e
echo "== apt packages"
sudo apt update
sudo apt install -y python3-venv python3-aiohttp python3-serial libusb-1.0-0

echo "== Python environment in ~/htf-venv"
python3 -m venv --system-site-packages ~/htf-venv
~/htf-venv/bin/pip install --upgrade pip
~/htf-venv/bin/pip install "depthai==3.13.0" opencv-python-headless numpy

echo "== USB permission for the OAK (Movidius, vendor 03e7)"
echo 'SUBSYSTEM=="usb", ATTRS{idVendor}=="03e7", MODE="0666"' | sudo tee /etc/udev/rules.d/80-movidius.rules >/dev/null
sudo udevadm control --reload-rules && sudo udevadm trigger

echo "== check"
~/htf-venv/bin/python -c "import depthai, cv2, numpy; print('depthai', depthai.__version__, '| opencv', cv2.__version__, '| numpy', numpy.__version__)"
~/htf-venv/bin/python -c "import depthai as dai; print('OAK devices found:', len(dai.Device.getAllAvailableDevices()))"
cat <<'TXT'

Done. Start the panel with:
    cd ~/htfmort/pi && ~/htf-venv/bin/python server.py

If the OAK keeps disconnecting ("X_LINK_ERROR", "device lost"):
  The Pi 5 only gives 600 mA to its USB ports unless it knows the supply is strong.
  Your 5.2 V buck can give more, so add this line to /boot/firmware/config.txt and reboot:
      usb_max_current_enable=1
  Also use a USB 3 (blue) port and the cable that came with the camera.
TXT
