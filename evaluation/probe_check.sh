#!/usr/bin/env bash
# Run a stage's probes on a (possibly mutated) copy, with the frozen earlier stages beside it.
set -u
DIR="$1"; K="$2"; F="$3"
T=$(mktemp -d /tmp/c4fl.XXXXXX)
for j in $(seq 1 $((K - 1))); do cp -r "$F/stage-$j" "$T/stage-$j"; done
cp -r "$DIR" "$T/stage-$K"; cp -r "$F/tools" "$T/tools"
MOCK_WEB_DIR="${MOCK_WEB_DIR:?set it to challenges/dossier/web}" PROBE_PYTHON="${PROBE_PYTHON:?set it to a python with playwright}" \
  bash "$T/stage-$K/acceptance/run_probes.sh" > "$T/out" 2>&1
rc=$?
rm -rf "$T"
exit $rc
