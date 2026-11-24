#!/usr/bin/env bash
# Start a whole factory run with one command: a fresh result repository and seat clones, a fresh
# room with every Band Desktop seat in it, and then the one human message: the dispatch.
#
#   usage: launch.sh <run name> <track> "<room title>"
#   e.g.   launch.sh dossier-c3 dossier "Dossier factory"
#
# Seats, models and efforts are the ones their mandates name (the Harness/Model/Effort lines).
# The checking seat is `quality-gate`. Nothing is sent to the room except the dispatch.
set -euo pipefail
HOME_DIR="${FACTORY_HOME:-/work}"
RUN_NAME="$1"; TRACK="$2"; TITLE="$3"
PY="$HOME_DIR/seat-venv/bin/python"
RUN="$HOME_DIR/factory/run"
SEATS=(team-lead spec-analyst builder-one builder-two quality-gate cost-economist)
CHECKER=quality-gate

# Refuse to start a run the seats cannot do: one real model call with the seats' login.
preflight=$(cd /tmp && env -u ANTHROPIC_API_KEY CLAUDE_CODE_OAUTH_TOKEN="$(sed -n 's/^CLAUDE_CODE_OAUTH_TOKEN=//p' "$HOME_DIR/secrets/claude.env")" \
  timeout 120 claude -p "Reply with exactly: READY" --model claude-sonnet-5-5 2>&1 | tail -1)
[ "$preflight" = "READY" ] || { echo "model login check failed; not starting the run"; exit 1; }

bash "$RUN/prepare_run.sh" "$RUN_NAME" "$TRACK" "$CHECKER" "${SEATS[@]}"
R="$HOME_DIR/runs/$RUN_NAME"

# seat:model:effort, read from each mandate's header
specs=()
for s in "${SEATS[@]}"; do
  m="$R/result/mandates/$s.md"
  model=$(sed -n 's/^Model: *//p' "$m" | head -1)
  effort=$(sed -n 's/^Effort: *//p' "$m" | head -1)
  specs+=("$s:$model:$effort")
done

bash "$RUN/seats.sh" up "$R" "${specs[@]}"

ROOM=$("$PY" "$RUN/room.py" create "$TITLE")
echo "$ROOM" > "$R/room-id"
"$PY" "$RUN/room.py" add "$ROOM" "${SEATS[@]}"
sleep 5

bash "$RUN/dispatch.sh" "$R" "$ROOM"
echo "run $RUN_NAME dispatched at $(cat "$R/dispatch-at") in room $ROOM"
