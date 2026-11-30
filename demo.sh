#!/usr/bin/env bash
# Try the service the factory built: one command, one dossier, every field with its source.
#
#   ./demo.sh                          a sample company on the organisers' mock web (no key needed)
#   ./demo.sh quillmate.test           another sample company (any name in the kit's sample corpus)
#   NIMBLE_API_KEY=... ./demo.sh stripe.com     a real company on the live web (a build takes about 4 minutes)
#
# Needs Docker, git, curl and python3. The first run builds two images (a minute or two); after that a sample
# company comes back in well under a minute. Everything it starts is removed when it ends.
#   KEEP=1 ./demo.sh    keeps the service running so you can open its browser screens
set -euo pipefail
cd "$(dirname "$0")"
DOMAIN=${1:-mosaic-freight.test}; PORT=${PORT:-8765}; NET=dossier-demo; BASE=http://localhost:$PORT
cleanup() { docker rm -f dossier-demo dossier-demo-web >/dev/null 2>&1 || true; docker network rm $NET >/dev/null 2>&1 || true; }
trap cleanup EXIT; cleanup

echo "building the frozen stage-4 service ..."
docker build -q -t dossier-demo-image stage-4 >/dev/null
if [[ "$DOMAIN" == *.test ]]; then
  KIT=${KIT:-${TMPDIR:-/tmp}/sf-buildathon-2026}
  [ -d "$KIT/challenges/dossier/web" ] || git clone -q --depth 1 https://github.com/band-ai/sf-buildathon-2026.git "$KIT"
  [ -e "$KIT/challenges/dossier/web/corpus/sample/$DOMAIN.json" ] || {
    echo "no such sample company; choose one of:"; ls "$KIT/challenges/dossier/web/corpus/sample" | sed -n 's/\.test\.json$/.test/p'; exit 2; }
  echo "starting the organisers' mock web ..."
  docker build -q -t dossier-demo-web-image "$KIT/challenges/dossier/web" >/dev/null
  docker network create $NET >/dev/null
  docker run -d --name dossier-demo-web --network $NET -e MOCK_ADMIN_TOKEN=local-admin \
    -v "$KIT/challenges/dossier/web/corpus/sample:/data/corpus:ro" dossier-demo-web-image >/dev/null
  W=http://dossier-demo-web:8080
  docker run -d --name dossier-demo --network $NET -p 127.0.0.1:$PORT:$PORT -e PORT=$PORT \
    -e NIMBLE_API_KEY=local -e NIMBLE_BASE_URL=$W/nimble -e TAVILY_API_KEY=local -e TAVILY_BASE_URL=$W/tavily \
    -e KERNEL_API_KEY=local -e KERNEL_BASE_URL=$W/kernel -e BROWSERBASE_API_KEY=local -e BROWSERBASE_BASE_URL=$W/browserbase \
    dossier-demo-image >/dev/null
else
  : "${NIMBLE_API_KEY:?a real company needs NIMBLE_API_KEY; without a key use a sample company, e.g. ./demo.sh quillmate.test}"
  docker run -d --name dossier-demo -p 127.0.0.1:$PORT:$PORT -e PORT=$PORT \
    -e NIMBLE_API_KEY -e NIMBLE_BASE_URL=https://sdk.nimbleway.com \
    -e TAVILY_API_KEY=unavailable -e TAVILY_BASE_URL=https://api.tavily.com \
    -e KERNEL_API_KEY=unavailable -e KERNEL_BASE_URL=https://api.onkernel.com \
    -e BROWSERBASE_API_KEY=unavailable -e BROWSERBASE_BASE_URL=https://api.browserbase.com \
    dossier-demo-image >/dev/null
fi
for _ in $(seq 1 60); do curl -sf $BASE/health >/dev/null && break; sleep 1; done
curl -sf $BASE/health >/dev/null || { echo "the service did not start"; docker logs dossier-demo 2>&1 | tail -5; exit 1; }

TOKEN=$(curl -s -X POST $BASE/auth/signup -H "Content-Type: application/json" \
  -d '{"email": "demo@example.com", "password": "demo-dossier", "display_name": "Demo"}' \
  | python3 -c 'import json, sys; print(json.load(sys.stdin)["token"])')
START=$(date +%s)
echo "researching $DOMAIN ..."
curl -s -X POST $BASE/dossiers -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -H "Idempotency-Key: $(python3 -c 'import uuid; print(uuid.uuid4())')" -d "{\"domain\": \"$DOMAIN\"}" >/dev/null
for _ in $(seq 1 120); do
  curl -s $BASE/dossiers/$DOMAIN -H "Authorization: Bearer $TOKEN" | grep -q '"state": *"building"' || break; sleep 2
done
OUT=$(mktemp); curl -s $BASE/dossiers/$DOMAIN -H "Authorization: Bearer $TOKEN" > "$OUT"
python3 - "$OUT" "$(( $(date +%s) - START ))" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
print(f"\n{d.get('domain')}: {d.get('state')}, {d.get('spent_units')} research units, {sys.argv[2]} s\n")
for name, f in d.get("fields", {}).items():
    v = f.get("value")
    if isinstance(v, list):
        v = "; ".join((x.get("title", "") + " " + str(x.get("name", ""))).strip() if isinstance(x, dict) else str(x) for x in v)
    print(f"{name:16} {v if v is not None else '(unknown: no supporting source)'}   [{f.get('status')}]")
    for c in (f.get("citations") or [])[:2]:
        print(" " * 19 + "source: " + str(c.get("url")))
        print(" " * 19 + '"' + str(c.get("excerpt", ""))[:150] + '"')
    others = sorted({str(c.get("value")) for c in f.get("candidates") or [] if c.get("value") != f.get("value")})
    if f.get("status") == "contested" and others:
        print(" " * 19 + "sources also state: " + " | ".join(others[:4]))
PY
rm -f "$OUT"
if [ "${KEEP:-}" = 1 ]; then
  read -r -p "The browser screens are at $BASE (sign up with any email). Press Enter to stop. " _
else
  echo; echo "Run with KEEP=1 to leave the service up and open its browser screens."
fi
