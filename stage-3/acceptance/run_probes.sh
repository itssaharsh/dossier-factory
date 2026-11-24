#!/usr/bin/env bash
# Stage-2 acceptance probes. One command runs them all (from the repository root):
#   stage-2/acceptance/run_probes.sh                 every probe: carried-over stage-1 probes with
#                                                    stage-2 rules, stage-2 API, upgrade, browser (UI)
#   stage-2/acceptance/run_probes.sh -k U_           only browser probes (-k/--skip match probe ids)
# Needs docker and a Python with playwright (default /work/probe-venv/bin/python; override with
# PROBE_PYTHON). Builds the kit mock web (MOCK_WEB_DIR), the service from stage-2/ and, for the
# upgrade probe, the frozen stage-1/ service. Exit 0 = every non-advisory probe passed.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${PROBE_PYTHON:-/work/probe-venv/bin/python}"
[ -x "$PY" ] || PY=python3
"$PY" -I "$HERE/probes/oracle_selftest.py"
exec timeout --kill-after=30 3200 "$PY" -I -u "$HERE/probes/run.py" "$@"
