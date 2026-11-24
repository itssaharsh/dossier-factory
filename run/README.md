# How the seats run

Each seat is a Band Desktop agent with an owned, headless Claude Code runtime. The Band daemon (`jamd`)
starts the runtime and connects it to the room, with the seat's file from `mandates/` as its standing
instructions. Everything runs on one x86-64 Linux machine.

| File | What it does |
|---|---|
| `band_daemon.sh` | runs one Band daemon for a Unix user, with the model login and the seats' settings |
| `seats.sh` | starts the daemons, creates or restarts the seats, gives each its workspace, and stops them |
| `prepare_run.sh` | a fresh result repository, one clone per seat, and a spec-only copy of the kickoff package |
| `room.py` | the human's side: make a room, add or remove seats, send the dispatch, read the room |
| `dispatch.sh` | sends the one human message of a run, with the run's paths filled in |
| `launch.sh` | all of the above in one command |
| `watch.py` | read-only watcher: freezes, verdicts, silences; never posts |
| `end_run.sh` | after the final report: stop the seats, take them out of the room and keep their session logs |

## One-time setup

```sh
# Docker, Python 3.12, Node 22 + Claude Code; then Band Desktop, which bundles the band CLI and jamd
curl -fsSLO https://downloads.band.ai/desktop/latest/linux/jam-amd64.deb && sudo apt-get install -y ./jam-amd64.deb
python3.12 -m venv /work/seat-venv && /work/seat-venv/bin/pip install "band-sdk" pyyaml
python3.12 -m venv /work/probe-venv && /work/probe-venv/bin/pip install playwright requests httpx pytest
PLAYWRIGHT_BROWSERS_PATH=/work/pw-browsers /work/probe-venv/bin/python -m playwright install chromium

# the information boundary: only the checking seat's user can read the shipped checks and answer keys
sudo groupadd -f factory; sudo groupadd -f kitread
sudo useradd -m -G factory,docker seat
sudo useradd -m -G factory,docker,kitread gate
K=/work/sf-buildathon-2026                      # the kickoff checkout
sudo chgrp -R kitread $K/challenges/*/test $K/harness && sudo chmod -R o-rwx $K/challenges/*/test $K/harness
sudo find $K -name key.json -exec chgrp kitread {} \; -exec chmod 640 {} \;
sudo git config --system --add safe.directory '*'
```

Secrets live in `/work/secrets/` (mode 700, never in a repository): `band.env` (`BAND_USER_API_KEY`),
`claude.env` (`CLAUDE_CODE_OAUTH_TOKEN` from `claude setup-token`), and `nimble.env` for the live run. A seat
cannot read that folder. `seats.sh` signs each daemon in to Band, and systemd hands it the model login.

## A run

```sh
bash run/launch.sh dossier-c5 dossier "Dossier factory run 5"     # the submitted run used exactly this
FACTORY_HOME=/work /work/seat-venv/bin/python run/watch.py "$(cat /work/runs/dossier-c5/room-id)"
bash run/end_run.sh /work/runs/dossier-c5
```

Then download the room from the Band console (room ⋮ → Open in Band → ⋮ → Download → Download full
session) and save it unchanged as `room.json` at the root of the result repository.
