#!/usr/bin/env bash
# Send the one human message of a run: the dispatch for its track, with this run's paths filled in.
#   usage: dispatch.sh <run dir> <room id>
set -euo pipefail
R="$1"; ROOM="$2"
. "$R/run.env"
TEXT="$(sed -e "s#{KIT_FULL}#$KIT_FULL#g" -e "s#{KIT}#$KIT_SPEC#g" -e "s#{RUN}#$R#g" -e "s#{PROBE_PY}#${FACTORY_HOME:-/work}/probe-venv/bin/python#g" "$R/result/dispatch/$TRACK.md")"
printf '%s\n' "$TEXT" > "$R/dispatch-sent.md"
"${FACTORY_HOME:-/work}/seat-venv/bin/python" "${FACTORY_HOME:-/work}/factory/run/room.py" send "$ROOM" "$R/dispatch-sent.md" --to team-lead
date -u +%FT%TZ > "$R/dispatch-at"
