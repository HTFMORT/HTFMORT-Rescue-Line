#!/bin/bash
# The permission part of pi_setup.sh with a stand-in sudo. t_setup.sh <pi_setup.sh>
S=$(mktemp -d); sed -n '/^# SHUTDOWN in the page/,/NOT allowed/p' "$1" > $S/part.sh
for free in 0 1; do
  sudo() { case "$*" in "-k -n true") [ $free = 1 ];; "visudo -cqf "*) grep -qE '^[^ ]+ ALL=\(root\) NOPASSWD: /usr/bin/systemctl poweroff$' "$3";;
    "install -m 0440 -o root -g root "*) cp "$8" $S/rule$free; echo "   rule -> $9: $(cat "$8")";; *"-l /usr/bin/systemctl poweroff") [ $free = 1 ] || [ -f $S/rule$free ];; *) echo "UNEXPECTED sudo $*";; esac; }
  echo "-- sudo without password: $free"; set -u; . $S/part.sh
done; rm -r $S
