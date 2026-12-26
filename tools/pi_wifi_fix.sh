#!/bin/bash
# HTFMORT: add a WiFi network to the robot (or change a network's password). Run add_wifi.bat on the laptop.
# Each network gets its own profile, so running it again adds another one; the robot then joins whichever
# known WiFi is around. Profiles live in NetworkManager's own folder (they survive reboots).
# The report (no passwords in it) is saved as ~/wifi_report.txt and copied to the laptop.
set -u
R=~/wifi_report.txt
exec > >(tee "$R") 2>&1
AP=htfmort-ap
echo "== $(date)   addresses: $(hostname -I)"
sudo -v || { echo "sudo failed"; exit 1; }
wifi_profiles() {   # "name|ssid" for every known WiFi (not the robot's own network)
  nmcli -t -f NAME,TYPE con show | while IFS=: read -r name type; do
    [ "$type" = "802-11-wireless" ] && [ "$name" != "$AP" ] || continue
    echo "$name|$(nmcli -g 802-11-wireless.ssid con show "$name" 2>/dev/null)"
  done
}
echo "== WiFi networks the robot already knows"
wifi_profiles | while IFS='|' read -r n s; do printf '   %-26s (profile %s)\n' "$s" "$n"; done
client=${SSH_CONNECTION%% *}
iface=$(ip route get "$client" 2>/dev/null | grep -o 'dev [^ ]*' | head -1 | cut -d' ' -f2)
wl=$(nmcli -t -f DEVICE,STATE,CONNECTION dev | grep '^wlan0:')
on_ap=0; echo "$wl" | grep -q ":connected:$AP$" && on_ap=1
on_wifi=0; echo "$wl" | grep -q "^wlan0:connected:" && [ $on_ap = 0 ] && on_wifi=1
echo "== you reach the robot through: ${iface:-?}    robot WiFi now: $(echo "$wl" | cut -d: -f2-)"
switch_now=0
if [ "$iface" != "wlan0" ] && [ $on_wifi = 0 ]; then
  # through the cable and the robot is on its own network (or none): free the chip, scan, connect now
  switch_now=1
  sudo systemctl stop htf-wifi-fallback
  sudo nmcli con down "$AP" > /dev/null 2>&1
  for i in $(seq 1 10); do nmcli -t -f DEVICE,STATE dev | grep -q "^wlan0:disconnected" && break; sleep 1; done
fi
scan=""
if [ $on_ap = 0 ] || [ $switch_now = 1 ]; then
  scan=$(nmcli -t -f SSID,SECURITY,SIGNAL,CHAN dev wifi list --rescan yes 2>/dev/null | grep -v '^:' | sort -t: -k3 -nr)
  echo "== WiFi networks the robot can see now (name : security : signal : channel)"
  echo "$scan" | head -15 | sed 's/^/   /'
else
  echo "(the robot's WiFi is busy running HTFMORT, so it can't list the networks around: type the name exactly)"
fi
echo
read -r -p "WiFi name to add (exactly as written, capitals matter): " ssid < /dev/tty
if [ -z "$ssid" ]; then
  echo "no name typed: nothing changed"
  [ $switch_now = 1 ] && sudo systemctl start htf-wifi-fallback
  exit 0
fi
read -r -s -p "Its password (nothing shows while you type, then Enter): " psk < /dev/tty; echo
sec=$(echo "$scan" | awk -F: -v s="$ssid" '$1==s {print $2; exit}')
km=wpa-psk; echo "$sec" | grep -q "WPA[12]" || { echo "$sec" | grep -q WPA3 && km=sae; }
# one profile per network: if this network is already known (e.g. new password), rewrite that profile
name=""; uuid=""
while IFS='|' read -r n s; do
  [ "$s" = "$ssid" ] || continue
  f0=$(nmcli -t -f NAME,UUID,FILENAME con show | awk -F: -v n="$n" '$1==n {print $3; exit}')
  case "$f0" in
    /etc/NetworkManager/system-connections/*) name=$n; uuid=$(nmcli -g connection.uuid con show "$n");;
    *) echo "removing the old profile $n (stored outside NetworkManager's folder)"; sudo nmcli con delete "$n" > /dev/null 2>&1;;
  esac
done < <(wifi_profiles)
if [ -z "$name" ]; then
  name="wifi-$(printf '%s' "$ssid" | tr -c 'A-Za-z0-9_-' '_' | cut -c1-24)"
  uuid=$(cat /proc/sys/kernel/random/uuid)
  action="added"
else
  action="updated (same network, new password)"
fi
# Written straight into NetworkManager's folder, so the password never appears on a command line or in a
# log. Backslashes are doubled for the file format.
esc() { local v=${1//\\/\\\\}; printf '%s' "$v"; }
f=$(nmcli -t -f NAME,FILENAME con show | awk -F: -v n="$name" '$1==n {print $2; exit}')
[ -n "$f" ] || f="/etc/NetworkManager/system-connections/$name.nmconnection"
{
  printf '[connection]\nid=%s\nuuid=%s\ntype=wifi\ninterface-name=wlan0\n' "$name" "$uuid"
  printf 'autoconnect=true\nautoconnect-priority=10\nautoconnect-retries=0\n\n'
  printf '[wifi]\nmode=infrastructure\nssid=%s\n\n' "$(esc "$ssid")"
  printf '[wifi-security]\nkey-mgmt=%s\npsk=%s\n\n' "$km" "$(esc "$psk")"
  printf '[ipv4]\nmethod=auto\n\n[ipv6]\naddr-gen-mode=default\nmethod=auto\n'
} | sudo tee "$f" > /dev/null
unset psk
sudo chown root:root "$f"; sudo chmod 600 "$f"
sudo nmcli con reload
if nmcli -t -f NAME con show | grep -qxF "$name"; then echo "'$ssid' $action (profile $name)"; else echo "could not save '$ssid'"; fi
if [ $switch_now = 1 ]; then
  if [ -n "$sec" ]; then
    echo "connecting ..."
    if sudo nmcli --wait 40 con up "$name" > /tmp/up.txt 2>&1; then
      echo "CONNECTED to '$ssid'. Robot's WiFi address: $(ip -4 -o addr show wlan0 | awk '{print $4}' | cut -d/ -f1)"
    else
      echo "NOT connected: $(tail -2 /tmp/up.txt)"
      echo "(wrong password? Run add_wifi.bat again with the same name and retype it.)"
    fi
  else
    echo "'$ssid' is not in range right now: the robot will join it by itself when it is."
  fi
  sudo systemctl start htf-wifi-fallback
else
  echo "SAVED. The robot joins it by itself whenever it's in range and not already on another known WiFi."
  [ $on_ap = 1 ] && echo "(right now it runs HTFMORT: once nobody is connected to HTFMORT it looks for known WiFis every minute)"
fi
echo "== WiFi networks the robot knows now"
wifi_profiles | while IFS='|' read -r n s; do printf '   %-26s (profile %s)\n' "$s" "$n"; done
