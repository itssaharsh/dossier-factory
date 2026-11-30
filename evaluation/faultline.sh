#!/usr/bin/env bash
# Reproduce the planted-fault numbers (FACTORY.md section 3) from a clone of this repository.
# For each stage: plant 10 faults (seed 7) in a copy of the stage's product code, run the factory's probes and the
# public kit's checks against every copy, then run the probes three times on unmodified code.
#
#   usage (from the repository root):
#     KIT=<kickoff checkout with .venv> PROBE_PYTHON=<python with playwright> evaluation/faultline.sh [out dir] [stages]
#   needs: Docker; the kickoff package's own .venv (its harness requirements); Playwright's Chromium for PROBE_PYTHON.
#   takes about 3 h 45 min on 8 vCPU. Output: <out dir>/result-<stage>.json and <out dir>/pristine.tsv
#
# A frozen stage folder never changed after its freeze, so stage N of this checkout is what was measured.
set -u
: "${KIT:?set KIT to the kickoff checkout}" "${PROBE_PYTHON:?set PROBE_PYTHON to a python with playwright}"
REPO=$(pwd); V=$(realpath -m "${1:-/tmp/faultline-out}"); STAGES=${2:-"1 2 3 4"}
mkdir -p "$V"
export KIT_FULL="$KIT" MOCK_WEB_DIR="$KIT/challenges/dossier/web" PROBE_PYTHON
for k in $STAGES; do
  F="$V/frozen-$k"; rm -rf "$F"; mkdir -p "$F"; cp -r "$REPO/tools" "$F/tools"
  for j in $(seq 1 "$k"); do cp -r "$REPO/stage-$j" "$F/stage-$j"; done
  python3 tools/faultline.py plan --src "$F/stage-$k" --n 10 --seed 7 --skip-dir acceptance --out "$V/plan-$k.json" > "$V/plan-$k.log" 2>&1
  python3 tools/faultline.py run --plan "$V/plan-$k.json" --src "$F/stage-$k" \
    --check "bash $REPO/evaluation/probe_check.sh {dir} $k $F" \
    --check "bash $REPO/evaluation/shipped_check.sh {dir} $k $F dossier" \
    --label probes,shipped --timeout 3600 --jobs 2 --out "$V/result-$k.json" > "$V/log-$k" 2>&1
  echo "stage $k: $(python3 -c 'import json, sys; s = json.load(open(sys.argv[1]))["summary"]; print("probes", s["caught_by"]["probes"], "shipped", s["caught_by"]["shipped"], "of", s["counted"])' "$V/result-$k.json")"
done
for rep in 1 2 3; do for k in $STAGES; do
  S=$(date +%s); bash "$REPO/evaluation/probe_check.sh" "$V/frozen-$k/stage-$k" "$k" "$V/frozen-$k"; rc=$?
  printf "%s\t%s\t%s\t%s\n" "$k" "$rep" "$rc" "$(( $(date +%s) - S ))" >> "$V/pristine.tsv"
done; done
echo "done: $V"
