#!/usr/bin/env bash
# Stage-4 acceptance probes. One command runs them all (from the repository root):
#   stage-4/acceptance/run_probes.sh                 every probe: carried-over stage-1 probes with
#                                                    stage-4 rules, stage-4 API (origins, investors, batches, provider failure), upgrades from frozen stage-1/2/3, restart drills with running builds, browser (UI)
#   stage-4/acceptance/run_probes.sh -k U_           only browser probes (-k/--skip match probe ids)
# Needs docker and a Python with playwright (default /work/probe-venv/bin/python; override with
# PROBE_PYTHON). Builds the kit mock web (MOCK_WEB_DIR), the service from stage-4/ and, for the
# upgrade probes, the frozen stage-1/, stage-2/ and stage-3/ services. Exit 0 = every non-advisory probe passed.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${PROBE_PYTHON:-/work/probe-venv/bin/python}"
[ -x "$PY" ] || PY=python3
"$PY" -I "$HERE/probes/oracle_selftest.py"
exec timeout --kill-after=30 3200 "$PY" -I -u "$HERE/probes/run.py" "$@"
