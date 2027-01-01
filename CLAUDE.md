# HTFMORT repository

Public copy of Mohamed Fouda's RoboCup Junior Rescue Line robot. The working originals are in his robot folder on the laptop; this repository is updated from there, never the other way round. It is **public since January 1, 2027**: everybody sees a push at once, so the checks come before it.

## When
After every finished job that changed the program, a printed part or a note. One job = one commit. If nothing changed, no commit.

## How
1. `git pull` first: Mohamed edits texts on the GitHub page. His version of a text wins.
2. `python tools/sync_from_robot.py` shows what is new. The first time it needs `--robot <robot folder> --pack <project pack> --cad <3D ROBOT PARTS>`.
3. `python tools/sync_from_robot.py --write` copies it, replaces private words and paths, and leaves out what must not be here. It never deletes: a file that is gone on the laptop has to be removed here by hand.
4. Files it lists as **by hand** differ on purpose (no fixed user name, no password). Carry over only the real change, then `--done <file>`.
5. "NOT copied, something private in it": add the word to `github_private_words.txt` in the robot folder, or fix the line in the original.
6. Update the matching guide in `docs/` and the table "Where the project stands" in `README.md` with today's date. Write only what was really seen on the robot. Otherwise say "simulator only".
7. Checks: `pio run -d firmware`, `python tests/smoke_test.py`, `python tools/sync_from_robot.py --check`.
8. Look at `git diff --stat` for things that don't belong here, then commit and push to `main`.

Commit as `HTFMORT <183924915+HTFMORT@users.noreply.github.com>`, never with a private e-mail address. If the push asks for a login, Mohamed does it himself in the window that opens. Never ask for his password or a token.

## Never commit
- `pi/config.json`, logs, snapshots, `pi/music`, `found_pi.txt`, `pi_status.txt`, `wifi_report.txt`, `github_private_words.txt`
- Wi-Fi names, passwords, addresses of the home network, private e-mail addresses, links to private Claude pages
- CAD models of bought parts, and full assemblies that contain them
- Songs, lyrics or videos that aren't our own

## Which folder goes where
| Laptop | Here |
|---|---|
| `firmware\include`, `src`, `tools`, `platformio.ini` | `firmware/` |
| `pi\*.py`, `static`, `models` | `pi/` |
| the `.bat`, `.ps1` and `.sh` files | `tools/` |
| `notes`, without decisions, casino and the two film notes | `docs/notes/` |
| `tests` in the project pack | `tests/` |
| `3D ROBOT PARTS`, without `00_whole_robot` and `90_bought_parts_only_to_look_at` | `hardware/cad/` |

A new look of the robot also changes the 3D model on the page and the touch screen: `tests/robot-model/README.md`.
