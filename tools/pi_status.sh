#!/bin/bash
# What the Pi is doing (network, services). update_pi.bat saves this as pi_status.txt on the laptop.
echo "== $(date)   addresses: $(hostname -I)"
echo "== services (active / enabled)"
for s in htfmort-panel htf-wifi-fallback; do echo "$s: $(systemctl is-active $s) / $(systemctl is-enabled $s 2>/dev/null)"; done
echo "== devices"; nmcli dev
echo "== saved connections"; nmcli -t -f NAME,TYPE,AUTOCONNECT,DEVICE con show
echo "== wifi seen"; nmcli -t -f SSID,CHAN,SIGNAL,SECURITY dev wifi list 2>/dev/null | head -15
echo "== country / iw"; command -v iw >/dev/null && iw reg get 2>/dev/null | grep -m1 country || echo "no iw"
echo "== speaker (Pi running since $(uptime -s 2>/dev/null))"
grep -nE '^[[:space:]]*dtoverlay=(hifiberry|max98357a|googlevoicehat|iqaudio|audremap)' /boot/firmware/config.txt /boot/config.txt 2>/dev/null || echo "config.txt: NO driver line for the speaker"
aplay -l 2>&1 | grep -E '^card|no soundcards|not found'
for s in /proc/asound/card*/pcm*p/sub*/status; do
  [ -f "$s" ] || continue
  o=$(awk '/owner_pid/{print $3}' "$s"); echo "$(cat "${s%/pcm*}/id" 2>/dev/null): $(head -1 "$s")${o:+ by $(ps -o comm= -p "$o" 2>/dev/null) ($o)}"
done
echo "sound programs of the desktop: $(ps -eo comm= | grep -E '^(pipewire|wireplumber|pulseaudio)' | sort | uniq -c | xargs)"
id -nG | grep -qw audio && echo "user in the group audio: yes" || echo "user in the group audio: NO"
(sudo -n journalctl -u htfmort-panel -b --no-pager || journalctl -u htfmort-panel -b --no-pager) 2>/dev/null | grep -i "speaker" | tail -12
echo "== fallback log"; (sudo -n journalctl -u htf-wifi-fallback -n 40 --no-pager || journalctl -u htf-wifi-fallback -n 40 --no-pager) 2>&1 | tail -40
echo "== server log"; (sudo -n journalctl -u htfmort-panel -n 15 --no-pager || journalctl -u htfmort-panel -n 15 --no-pager) 2>&1 | tail -15
