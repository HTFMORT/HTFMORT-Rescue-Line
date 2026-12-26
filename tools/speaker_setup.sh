#!/bin/bash
# HTFMORT speaker: driver for an I2S amplifier (MAX98357A or similar) on the Raspberry Pi 5.
# speaker_setup.bat on the laptop runs it; by hand on the Pi:  bash ~/speaker_setup.sh
# Wiring:  VIN pin 2 (5 V) | GND pin 6 | BCLK pin 12 (GPIO18) | LRC pin 35 (GPIO19) | DIN pin 40 (GPIO21)
set -u
CONFIG=${CONFIG:-/boot/firmware/config.txt}; [ -f "$CONFIG" ] || CONFIG=/boot/config.txt
[ -f "$CONFIG" ] || { echo "config.txt not found: is this the Raspberry Pi?"; exit 1; }
echo "== 1/3 aplay (plays the sound)"
if command -v aplay >/dev/null; then echo "   already there"
else timeout 180 sudo apt-get install -y alsa-utils >/dev/null 2>&1 && echo "   installed" || echo "   could NOT install alsa-utils: is the Pi on the internet? Run this again then."; fi
sudo usermod -aG audio "$(id -un)" 2>/dev/null
echo "== 2/3 driver in $CONFIG"
if grep -Eq '^[[:space:]]*dtoverlay=(hifiberry|max98357a|googlevoicehat|iqaudio|audremap)' "$CONFIG"; then
  echo "   already there: $(grep -E '^[[:space:]]*dtoverlay=(hifiberry|max98357a|googlevoicehat|iqaudio|audremap)' "$CONFIG" | head -1)"; NEW=0
else
  sudo cp -n "$CONFIG" "$CONFIG.before_speaker"
  printf '\n[all]\n# HTFMORT speaker: I2S amplifier on GPIO18 (BCLK), GPIO19 (LRC), GPIO21 (DIN)\ndtoverlay=hifiberry-dac\n' | sudo tee -a "$CONFIG" >/dev/null && echo "   added (the old file is $CONFIG.before_speaker)"; NEW=1
fi
echo "== 3/3 sound card"
if aplay -l 2>/dev/null | grep '^card' | grep -viq hdmi; then
  echo "   ready: $(aplay -l | grep '^card' | grep -vi hdmi | head -1)"; sudo systemctl restart htfmort-panel 2>/dev/null; echo "   Page: Music > Test the speaker"; exit 0
fi
echo "   The driver starts with the next restart of the Pi."
[ "$NEW" = 0 ] && echo "   (If you already restarted it, send me this text.)"
read -r -p "   Is the robot standing still? Restart the Pi now? [y/n] " A
case "$A" in y|Y|yes|s|S|si) echo "   Restarting: the page is back in about a minute."; sudo reboot ;; *) echo "   OK. Restart it when you want (button B, or: sudo reboot)." ;; esac
