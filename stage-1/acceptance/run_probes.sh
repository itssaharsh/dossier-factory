#!/usr/bin/env bash
# Stage-1 acceptance probes. One command runs them all:
#   stage-1/acceptance/run_probes.sh            (from the repository root)
#   stage-1/acceptance/run_probes.sh -k P_IDEM  (only probes whose id contains P_IDEM)
# Needs docker and python3 (standard library only). Builds the mock web from MOCK_WEB_DIR
# (default: the kit's challenges/dossier/web) and the service from stage-1/, starts both on a
# private docker network, runs every probe, removes the containers. Exit 0 = all probes pass.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
python3 -I "$HERE/probes/oracle_selftest.py"
exec timeout --kill-after=30 3000 python3 -I -u "$HERE/probes/run.py" "$@"
