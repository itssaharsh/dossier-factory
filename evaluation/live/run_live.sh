#!/usr/bin/env bash
# Build the frozen stage-4 service, research each domain once against the live web through Nimble, and save
# every GET /dossiers/<domain> response unedited. One build per domain, no retries, no edits.
#   usage (from the repository root):  NIMBLE_API_KEY=... evaluation/live/run_live.sh <domain> [<domain> ...]
#   output: evaluation/live/dossier-<domain>.json   (an existing file is never overwritten)
set -u
: "${NIMBLE_API_KEY:?set NIMBLE_API_KEY}"
[ $# -gt 0 ] || { echo "usage: $0 <domain> [<domain> ...]" >&2; exit 2; }
OUT=evaluation/live; PORT=${PORT:-8000}; BASE=http://localhost:$PORT; NAME=${NAME:-dossier-live}
docker rm -f "$NAME" >/dev/null 2>&1
docker build -q -t "$NAME-image" stage-4 >/dev/null || { echo "build failed" >&2; exit 1; }
docker run -d --name "$NAME" -p 127.0.0.1:$PORT:$PORT -e PORT=$PORT \
  -e NIMBLE_API_KEY -e NIMBLE_BASE_URL=https://sdk.nimbleway.com \
  -e TAVILY_API_KEY=unavailable -e TAVILY_BASE_URL=https://api.tavily.com \
  -e KERNEL_API_KEY=unavailable -e KERNEL_BASE_URL=https://api.onkernel.com \
  -e BROWSERBASE_API_KEY=unavailable -e BROWSERBASE_BASE_URL=https://api.browserbase.com \
  "$NAME-image" >/dev/null
trap 'docker rm -f "$NAME" >/dev/null 2>&1' EXIT
for _ in $(seq 1 60); do curl -sf $BASE/health >/dev/null && break; sleep 1; done
TOKEN=$(curl -s -X POST $BASE/auth/signup -H "Content-Type: application/json" \
  -d '{"email": "live@example.com", "password": "live-dossier", "display_name": "Live"}' \
  | python3 -c 'import json, sys; print(json.load(sys.stdin)["token"])')
for D in "$@"; do
  [ -e "$OUT/dossier-$D.json" ] && { echo "$D: already saved, skipped"; continue; }
  curl -s -X POST $BASE/dossiers -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
    -H "Idempotency-Key: $(python3 -c 'import uuid; print(uuid.uuid4())')" -d "{\"domain\": \"$D\"}" >/dev/null
  for _ in $(seq 1 96); do   # a build is bounded; poll for up to 8 minutes
    curl -s $BASE/dossiers/$D -H "Authorization: Bearer $TOKEN" | grep -q '"state": *"building"' || break
    sleep 5
  done
  curl -s $BASE/dossiers/$D -H "Authorization: Bearer $TOKEN" > "$OUT/dossier-$D.json"
  echo "$D: $(python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d.get("state"), d.get("spent_units"), "units")' "$OUT/dossier-$D.json")"
done
