#!/usr/bin/env bash
# Close a finished run: let the seats finish their turns, stop them, take them out of the run's room
# and keep their session logs with the run. Sends nothing to the room.
#
#   usage: end_run.sh <run dir>
set -euo pipefail
HOME_DIR="${FACTORY_HOME:-/work}"
R="$1"
PY="$HOME_DIR/seat-venv/bin/python"
. "$R/run.env"
ROOM="$(cat "$R/room-id")"
# stopping a seat mid-turn posts an error to the room: wait for a quiet minute, at most three
for _ in $(seq 1 18); do
  age=$("$PY" "$HOME_DIR/factory/run/room.py" last "$ROOM" 2>/dev/null || echo 0)
  [ "$age" -ge 60 ] && break
  sleep 10
done
bash "$HOME_DIR/factory/run/seats.sh" stop
# shellcheck disable=SC2086  # SEATS is a space-separated list
"$PY" "$HOME_DIR/factory/run/room.py" remove "$ROOM" $SEATS
# keep each seat's session log and Band's spend estimate; the next run starts with no session history
for u in seat gate; do timeout 180 sudo -u "$u" -H env HOME="/home/$u" band usage refresh >/dev/null 2>&1 || true; done
for s in $SEATS; do
  u=seat; [ "$s" = "$CHECKER" ] && u=gate
  from="/home/$u/.claude/projects/$(printf '%s' "$HOME_DIR/desk/$s" | sed 's#[/.]#-#g')"
  if sudo test -d "$from"; then
    sudo mkdir -p "$R/session-logs/$s"
    sudo cp -a "$from/." "$R/session-logs/$s/"
    for f in $(sudo find "$from" -maxdepth 1 -name '*.jsonl'); do
      sid="$(basename "$f" .jsonl)"
      timeout 30 sudo -u "$u" -H env HOME="/home/$u" band usage session "$sid" --json 2>/dev/null \
        | sudo tee "$R/session-logs/$s/usage-$sid.json" >/dev/null || true
    done
    sudo rm -rf "$from"
  fi
done
date -u +%FT%TZ > "$R/ended-at"
echo "run $(basename "$R") closed at $(cat "$R/ended-at")"
