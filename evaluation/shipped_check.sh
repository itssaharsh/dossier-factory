#!/usr/bin/env bash
# Run the kickoff package's shipped checks for one stage against a (possibly mutated) stage folder.
# Exit 0 when that stage's suite passes, 1 when it does not.
#   usage: shipped_check.sh <stage folder> <stage number> <frozen repo for earlier stages> <track>
set -u
DIR="$1"; N="$2"; FROZEN="$3"; TRACK="${4:-dossier}"
KIT="${KIT_FULL:-/work/sf-buildathon-2026}"
tmp=$(mktemp -d); mkdir -p "$tmp/repo"
for k in $(seq 1 $((N - 1))); do cp -r "$FROZEN/stage-$k" "$tmp/repo/stage-$k"; done
cp -r "$DIR" "$tmp/repo/stage-$N"
( cd "$KIT" && .venv/bin/python -m harness run --track "$TRACK" --repo "$tmp/repo" --stage "$N" \
    --out "$tmp/out" > "$tmp/log" 2>&1 )
grep -q "  stage $N: pass" "$tmp/log"; rc=$?
rm -rf "$tmp"
exit $rc
