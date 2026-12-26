# Laptop tools (Windows)

| File | What it does |
|---|---|
| `update_pi.bat` | Finds the Pi in the network, copies the program, sets up the services. `-User name` for another user than `pi`, `-Ip address` to skip the search |
| `speaker_setup.bat` | The same, plus the driver of the speaker amplifier. Needed once |
| `add_wifi.bat` | Adds a Wi-Fi network to the robot. The password is typed on the Pi and never written into a file of the laptop |
| `find_pi.bat` | Shows the address of the robot |
| `pi_setup.sh`, `pi_status.sh`, `pi_wifi_fix.sh`, `speaker_setup.sh` | The parts that run on the Pi |

The robot opens its own network **HTFMORT** when it finds none it knows. Its password is made at random and shown once during the setup. Choose your own with the variable `HTFMORT_AP_PASSWORD`.

At a competition, switch this network off if the rules ask for it.
