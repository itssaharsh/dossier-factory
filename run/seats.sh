#!/usr/bin/env bash
# Start, stop and list the factory's seats. Each seat is a Band Desktop owned runtime: a headless
# Claude Code session that the Band daemon (jamd) starts and connects to the room.
#
# Separation is enforced by the operating system, not only by the mandates:
#   - the checking seat runs under a daemon owned by Unix user `gate`, the only seat user that can read
#     the kickoff package's shipped checks, harness and answer keys;
#   - every other seat runs under a daemon owned by Unix user `seat`, which cannot read them;
#   - neither user can read the human's secrets folder; each daemon receives the model login through a
#     systemd credential.
#
# A seat keeps one workspace path ($FACTORY_HOME/desk/<seat>); each run bind-mounts its clone there.
#
#   usage: seats.sh up <run dir> <seat:model:effort> [...]   e.g. team-lead:claude-sonnet-5-5:high
#          seats.sh stop | status
set -euo pipefail
HOME_DIR="${FACTORY_HOME:-/work}"
DESK="$HOME_DIR/desk"
PY="$HOME_DIR/seat-venv/bin/python"
REGISTRY="$HOME_DIR/desktop_seats.yaml"
cmd="${1:-status}"

as() { local u="$1"; shift; sudo -u "$u" -H env HOME="/home/$u" PATH=/usr/local/bin:/usr/bin:/bin "$@"; }

describe() {
  case "$1" in
    team-lead) echo "Plans each stage into work items, keeps stages in order and freezes them. Writes no product code." ;;
    spec-analyst) echo "Turns each specification into a requirement ledger, a trap list and black-box acceptance probes. Never reads product code." ;;
    builder-one|builder-two) echo "Implements work items in the product with unit tests and hands them to the gate. Never judges its own work." ;;
    quality-gate) echo "Runs every check on the exact revision handed off and decides. Only its ACCEPT moves work forward. Never edits code." ;;
    cost-economist) echo "Owns every metered resource in the specification: measures spend per correct output on a fixed workload and blocks cost regressions." ;;
    *) echo "A seat of this factory." ;;
  esac
}

daemon() {
  local u="$1"
  if ! systemctl is-active --quiet "band-daemon-$u"; then
    sudo systemctl reset-failed "band-daemon-$u" 2>/dev/null || true
    sudo systemd-run --quiet --unit "band-daemon-$u" --uid="$u" --gid=factory \
      -p Restart=on-failure -p RestartSec=5 -p UMask=0002 \
      -p "LoadCredential=claude:$HOME_DIR/secrets/claude.env" \
      --setenv=HOME="/home/$u" --setenv=FACTORY_HOME="$HOME_DIR" \
      --setenv=PATH=/usr/local/bin:/usr/bin:/bin --setenv=PLAYWRIGHT_BROWSERS_PATH="$HOME_DIR/pw-browsers" \
      --working-directory="/home/$u" "$HOME_DIR/factory/run/band_daemon.sh"
    for _ in $(seq 1 20); do as "$u" band daemon status >/dev/null 2>&1 && break; sleep 1; done
  fi
  # a daemon that has just started answers "starting" for a while: wait until it serves the account
  for _ in $(seq 1 60); do as "$u" band whoami >/dev/null 2>&1 && break; sleep 2; done
  as "$u" band whoami >/dev/null 2>&1 || as "$u" band init --auth api-key \
    --user-api-key "$(sed -n 's/^BAND_USER_API_KEY=//p' "$HOME_DIR/secrets/band.env")" >/dev/null
  for _ in $(seq 1 30); do as "$u" band list >/dev/null 2>&1 && break; sleep 2; done
}

allow_tools() {  # "don't ask" mode: these tools run, and anything else is refused without asking a person
  as "$1" python3 -c '
import json, os, pathlib
p = pathlib.Path(os.environ["HOME"], ".claude", "settings.json")
p.parent.mkdir(exist_ok=True)
d = json.loads(p.read_text()) if p.exists() else {}
d.setdefault("permissions", {})["allow"] = ["Bash", "Read", "Edit", "Write", "MultiEdit", "Glob", "Grep",
    "NotebookEdit", "TodoWrite", "Task", "Agent", "ToolSearch", "mcp__jam"]
p.write_text(json.dumps(d, indent=1) + "\n")
'
}

known() {
  "$PY" -c 'import sys, yaml, pathlib; p = pathlib.Path(sys.argv[1]); d = yaml.safe_load(p.read_text()) if p.exists() else {}; sys.exit(0 if sys.argv[2] in (d or {}) else 1)' "$REGISTRY" "$1"
}

remember() {  # seat, JSON result of `band agent create` on stdin
  "$PY" -c '
import json, pathlib, sys, yaml
seat, path = sys.argv[1], pathlib.Path(sys.argv[2])
got = json.load(sys.stdin)
if not got.get("ok"):
    sys.exit("could not create " + seat + ": " + str(got.get("error")))
data = yaml.safe_load(path.read_text()) if path.exists() else {}
data = data or {}
data[seat] = {"agent_id": got["created"]["peer"]["agent_id"]}
path.write_text(yaml.safe_dump(data))
' "$1" "$REGISTRY"
}

case "$cmd" in
up)
  R="$2"; shift 2
  . "$R/run.env"
  sudo install -d -o "$(id -un)" -g factory -m 2755 "$DESK"  # seats work inside their own folder only
  for u in seat gate; do daemon "$u"; allow_tools "$u"; done
  for spec in "$@"; do
    IFS=: read -r seat model effort <<<"$spec"
    u=seat; [ "$seat" = "$CHECKER" ] && u=gate
    w="$DESK/$seat"
    mountpoint -q "$w" && sudo umount -l "$w"
    sudo install -d -o "$(id -un)" -g factory -m 2775 "$w"
    sudo mount --bind "$R/seats/$seat" "$w"
    if known "$seat"; then
      as "$u" band agent instructions set --session "$seat" --instructions-file "$w/mandates/$seat.md" >/dev/null
      as "$u" band runtime template set --session "$seat" --claude-permission-mode dontAsk >/dev/null
      as "$u" band restart --session "$seat" >/dev/null 2>&1 || true
    else
      as "$u" band agent create --session "$seat" --name "$seat" --description "$(describe "$seat")" --cwd "$w" \
        --transport claude-code-cli --runtime-model "$model" ${effort:+--runtime-effort "$effort"} \
        --runtime-auth inherit --runtime-env CLAUDE_CODE_OAUTH_TOKEN \
        --runtime-env CLAUDE_CODE_DISABLE_BACKGROUND_TASKS --runtime-env CLAUDE_CODE_DISABLE_AUTO_MEMORY \
        --runtime-env BASH_DEFAULT_TIMEOUT_MS --runtime-env BASH_MAX_TIMEOUT_MS \
        --runtime-env PLAYWRIGHT_BROWSERS_PATH --runtime-env NO_COLOR \
        --claude-permission-mode dontAsk --claude-context-mode local_config --claude-strict-mcp-config \
        --instructions-file "$w/mandates/$seat.md" --json | remember "$seat"
    fi
    echo "seat $seat ready as $u ($model${effort:+, $effort})"
  done
  ;;
stop)
  for u in seat gate; do timeout 420 sudo -u "$u" -H env HOME="/home/$u" band stop --all >/dev/null 2>&1 || true; done
  # a run leaves nothing behind for the next one: no helper servers, no scratch files
  for u in seat gate; do
    { ps -u "$u" -o pid=,args= | grep -vE 'jamd|band daemon|band_daemon|/usr/bin/(jam|band)' | awk '{print $1}' \
      | xargs -r sudo kill; } 2>/dev/null || true
    sudo find /tmp -mindepth 1 -maxdepth 1 -user "$u" -exec rm -rf {} + 2>/dev/null || true
  done
  for w in "$DESK"/*; do
    [ -d "$w" ] && mountpoint -q "$w" && sudo umount -l "$w"
  done
  echo "seats stopped"
  ;;
status)
  for u in seat gate; do echo "--- $u"; as "$u" band list || true; done
  ;;
*) echo "unknown command $cmd"; exit 2 ;;
esac
