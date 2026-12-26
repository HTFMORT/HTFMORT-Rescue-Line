# HTFMORT repository

Public copy of Mohamed Fouda's RoboCup Junior Rescue Line robot. The working originals are in his robot folder on the laptop; this repository is updated from there.

## Keeping it up to date
| Robot folder | Here |
|---|---|
| `firmware\include`, `src`, `tools`, `platformio.ini` | `firmware/` |
| `pi\*.py`, `static`, `models` | `pi/` |
| notes in the project pack | `docs/notes/` |
| `3D ROBOT PARTS` | `hardware/cad/`, without `00_whole_robot` and `90_bought_parts_only_to_look_at` |

- After a change that reached the robot, also update the matching guide in `docs/` and the table "Where the project stands" in `README.md`. Write there only what was really seen on the robot. Say "simulator only" when it was only simulated.
- `tools/`, `pi/htfmort-panel.service` and `pi/install_camera.sh` differ on purpose from the robot folder: no fixed user name, no fixed password. Carry changes over by hand.

## Never commit
- `pi/config.json`, logs, snapshots, `pi/music`, `found_pi.txt`, `pi_status.txt`, `wifi_report.txt`
- Wi-Fi names, passwords, addresses of the home network, private e-mail addresses, links to private Claude pages
- CAD models of bought parts, and full assemblies that contain them
- Songs, lyrics or videos that aren't our own

## Checks before a commit
- `pio run -d firmware`
- `python tests/smoke_test.py`

Commit with the GitHub noreply address, never with a private e-mail address.
