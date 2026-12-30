#!/bin/bash
# HTFMORT Pi setup: start the panel server at boot + own WiFi "HTFMORT" when no known WiFi is around.
# Run on the Pi:  bash ~/pi_setup.sh     (update_pi.bat on the laptop does it for you)
set -u
HERE=${HTFMORT_DIR:-$HOME/htfmort/pi}   # folder with server.py
echo "== 1/3 server at boot (htfmort-panel)"
sudo tee /etc/systemd/system/htfmort-panel.service > /dev/null <<EOF
[Unit]
Description=HTFMORT robot panel
Wants=network-online.target
After=network-online.target

[Service]
User=$(id -un)
WorkingDirectory=$HERE
ExecStart=$HOME/htf-venv/bin/python server.py
Environment=PYTHONUNBUFFERED=1
Restart=always
RestartSec=2
TimeoutStopSec=5

[Install]
WantedBy=multi-user.target
EOF

echo "== 2/3 own WiFi HTFMORT when no known WiFi (htf-wifi-fallback)"
if ! nmcli -t -f NAME con show | grep -qx htfmort-ap; then
  # password of the robot's own network: HTFMORT_AP_PASSWORD, or a new random one (shown once)
  AP_PASSWORD=${HTFMORT_AP_PASSWORD:-$(tr -dc 'a-z2-9' < /dev/urandom | head -c 12)}
  echo "   network HTFMORT, password: $AP_PASSWORD   (write it down)"
  sudo nmcli con add type wifi ifname wlan0 con-name htfmort-ap autoconnect no ssid HTFMORT \
    802-11-wireless.mode ap 802-11-wireless.band bg 802-11-wireless.channel 6 \
    ipv4.method shared ipv4.addresses 10.42.0.1/24 \
    wifi-sec.key-mgmt wpa-psk wifi-sec.psk "$AP_PASSWORD" wifi-sec.pmf disable > /dev/null
fi
command -v iw >/dev/null || timeout 120 sudo apt-get install -y iw > /dev/null 2>&1 || echo "   (could not install iw: no internet? it works without it too)"
sudo tee /usr/local/bin/htf-wifi-fallback.sh > /dev/null <<'EOF'
#!/bin/bash
# HTFMORT: if 90 s after boot the Pi is not on a known WiFi (home, phone hotspot), it opens its own
# network "HTFMORT" (password: see pi_setup.sh), page on http://10.42.0.1:8080.
# While its own network is on and nobody is using it, every minute it tries the known WiFis again.
# Everything it does is written to the log:  journalctl -u htf-wifi-fallback
AP=htfmort-ap
wifi_con() { nmcli -t -f DEVICE,STATE,CONNECTION dev 2>/dev/null | grep "^wlan0:"; }
on_known() { wifi_con | grep -q "^wlan0:connected:" && ! wifi_con | grep -q ":$AP$"; }
ap_on() { wifi_con | grep -q "^wlan0:connected:$AP$"; }
nobody_on_ap() {
  # iw lists the devices joined to HTFMORT; without iw: nobody has talked to the Pi over WiFi lately
  if command -v iw >/dev/null; then ! iw dev wlan0 station dump 2>/dev/null | grep -q "^Station"; return; fi
  ! ip -4 neigh show dev wlan0 nud reachable nud delay nud probe 2>/dev/null | grep -q .
}
known_profiles() {
  nmcli -t -f NAME,TYPE con show | while IFS=: read -r name type; do
    [ "$type" = "802-11-wireless" ] && [ "$name" != "$AP" ] && echo "$name"
  done
}
try_known() {
  # wait until the WiFi chip is free again after switching HTFMORT off, then scan properly
  for i in $(seq 1 10); do wifi_con | grep -q "^wlan0:disconnected:" && break; sleep 1; done
  visible=""
  for i in 1 2 3; do
    visible=$(nmcli -t -f SSID dev wifi list --rescan yes 2>/dev/null | grep -v '^$' | sort -u)
    [ -n "$visible" ] && break; sleep 3
  done
  echo "networks seen: $(echo "$visible" | grep -c .) ($(echo "$visible" | head -8 | tr '\n' ' '))"
  tried=0
  while read -r name; do
    [ -n "$name" ] || continue
    ssid=$(nmcli -g 802-11-wireless.ssid con show "$name" 2>/dev/null)
    if echo "$visible" | grep -qxF "$ssid"; then
      tried=1; echo "joining $ssid ($name)"
      if nmcli --wait 30 con up "$name" >/dev/null 2>&1; then echo "joined $ssid"; return 0; fi
      echo "could not join $ssid"
    fi
  done < <(known_profiles)
  if [ $tried = 0 ] && [ -z "$visible" ]; then
    # the scan came back empty (WiFi chip not ready?): try every known WiFi directly anyway
    while read -r name; do
      [ -n "$name" ] || continue
      echo "not in the scan, trying anyway: $name"
      nmcli --wait 25 con up "$name" >/dev/null 2>&1 && { echo "joined $name"; return 0; }
    done < <(known_profiles)
  fi
  return 1
}
echo "started: waiting up to 90 s for a known WiFi"
for i in $(seq 1 90); do on_known && break; sleep 1; done
on_known && echo "on $(wifi_con | cut -d: -f3)"
while true; do
  if on_known; then sleep 20; continue; fi
  if ! ap_on; then
    echo "no known WiFi: trying once more before opening HTFMORT"
    try_known && continue
    echo "opening the HTFMORT network"
    nmcli con up "$AP" >/dev/null 2>&1 || echo "could not start $AP"
  elif nobody_on_ap; then
    echo "nobody on HTFMORT: trying the known WiFis"
    nmcli con down "$AP" >/dev/null 2>&1
    if ! try_known; then echo "still no known WiFi: HTFMORT back on"; nmcli con up "$AP" >/dev/null 2>&1; fi
  fi
  sleep 60
done
EOF
sudo chmod +x /usr/local/bin/htf-wifi-fallback.sh
sudo tee /etc/systemd/system/htf-wifi-fallback.service > /dev/null <<'EOF'
[Unit]
Description=HTFMORT: own WiFi network when no known WiFi is around
After=NetworkManager.service
Wants=NetworkManager.service

[Service]
ExecStart=/usr/local/bin/htf-wifi-fallback.sh
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

# SHUTDOWN in the page's console: the server may switch the Pi off without a password (this one command, nothing else)
if ! sudo -k -n true 2>/dev/null; then
  T=$(mktemp); echo "$(id -un) ALL=(root) NOPASSWD: /usr/bin/systemctl poweroff" > "$T"
  if sudo visudo -cqf "$T"; then sudo install -m 0440 -o root -g root "$T" /etc/sudoers.d/090_htfmort-shutdown
  else echo "   SHUTDOWN: could not set the permission"; fi
  rm -f "$T"
fi
sudo -k -n -l /usr/bin/systemctl poweroff > /dev/null 2>&1 && echo "   SHUTDOWN in the console: allowed" || echo "   SHUTDOWN in the console: NOT allowed"

echo "== 3/3 (re)start"
sudo systemctl daemon-reload
sudo systemctl stop htfmort-panel 2>/dev/null
pkill -f "server.py" 2>/dev/null; sleep 1
sudo systemctl enable --now htfmort-panel > /dev/null 2>&1
sudo systemctl enable htf-wifi-fallback > /dev/null 2>&1
sudo systemctl restart htf-wifi-fallback
sleep 4
echo
echo "server:        $(systemctl is-active htfmort-panel)   (log: journalctl -u htfmort-panel -f)"
echo "wifi fallback: $(systemctl is-active htf-wifi-fallback)"
echo "addresses:     $(hostname -I)"
