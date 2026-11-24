#!/usr/bin/env bash
# Prepare a fresh run: a new result repository, one clone per seat, and a spec-only copy of the
# kickoff package (its shipped test files removed) for every seat except the one that runs checks.
#
#   usage: prepare_run.sh <run name> <track> <checking seat> <seat> [<seat> ...]
#   e.g.   prepare_run.sh dossier-r1 dossier gate lead analyst builder-a builder-b gate economist
#
# Layout under $FACTORY_HOME/runs/<run name>/:
#   result/          the repository that is submitted; seats push here (main)
#   seats/<seat>/    each seat's own clone and working folder
#   kit-spec/        kickoff package without challenges/*/test (what seats read)
#   logs/            seat logs
# The checking seat also reads the full kickoff checkout ($FACTORY_HOME/sf-buildathon-2026), which
# holds the harness and the shipped checks.
set -euo pipefail
HOME_DIR="${FACTORY_HOME:-/work}"
RUN="$1"; TRACK="$2"; CHECKER="$3"; shift 3
SEATS=("$@")
R="$HOME_DIR/runs/$RUN"
KIT="$HOME_DIR/sf-buildathon-2026"
FACTORY="$HOME_DIR/factory"

[ -e "$R" ] && { echo "$R exists; a run is never reused"; exit 1; }
mkdir -p "$R/seats" "$R/logs" "$R/checks"

# spec-only kit
rsync -a --exclude '.venv' --exclude '.git' --exclude 'challenges/*/test' --exclude 'harness' --exclude 'key.json' \
  "$KIT/" "$R/kit-spec/"
chmod -R a-w,a+rX "$R/kit-spec"

# result repository: the factory files are the human's first commit
git init -q -b main --shared=group "$R/result"
git -C "$R/result" config receive.denyCurrentBranch updateInstead
mkdir -p "$R/result/mandates" "$R/result/tools" "$R/result/run" "$R/result/dispatch"
cp "$FACTORY"/mandates/*.md "$R/result/mandates/"
cp -r "$FACTORY"/tools/. "$R/result/tools/"
cp -r "$FACTORY"/run/. "$R/result/run/"
cp "$FACTORY"/dispatch/"$TRACK".md "$R/result/dispatch/" 2>/dev/null || true
[ -d "$FACTORY/standards" ] && cp -r "$FACTORY/standards" "$R/result/standards"
find "$R/result" -name '__pycache__' -prune -exec rm -rf {} +
cat > "$R/result/.gitignore" <<'EOF'
__pycache__/
*.pyc
.venv/
node_modules/
.pytest_cache/
*.log
.env
EOF
mkdir -p "$R/result/.git/frozen" "$R/state"
cat > "$R/result/.git/hooks/update" <<'HOOK'
#!/usr/bin/env bash
# Refuse any push that changes a frozen folder. tools/freeze.py records <folder> -> <revision>.
new="$3"
[ "$new" = "0000000000000000000000000000000000000000" ] && exit 0
for f in "$GIT_DIR"/frozen/*; do
  [ -f "$f" ] || continue
  folder=$(basename "$f"); rev=$(cat "$f")
  if ! git diff --quiet "$rev" "$new" -- "$folder"; then
    echo "refused: $folder is frozen at $rev and this push changes it" >&2; exit 1
  fi
done
HOOK
chmod 775 "$R/result/.git/hooks/update"
git -C "$R/result" add -A
git -C "$R/result" -c user.name=human -c user.email=human@factory.invalid commit -q -m "Factory: mandates, tools, run scripts"

for seat in "${SEATS[@]}"; do
  git clone -q "$R/result" "$R/seats/$seat"
  git -C "$R/seats/$seat" config user.name "$seat"
  git -C "$R/seats/$seat" config user.email "$seat@factory.invalid"
  git -C "$R/seats/$seat" config pull.rebase false
  git -C "$R/seats/$seat" config core.sharedRepository group
  mkdir -p "$R/seats/$seat/.scratch"
  echo ".scratch/" >> "$R/seats/$seat/.git/info/exclude"
done

# seats run as two users (gate, seat) in group factory: the run folder is group-writable
sudo chgrp -R factory "$R"
sudo chmod -R g+rwX "$R"
sudo find "$R" -type d -exec chmod g+s {} +
chmod -R a-w,a+rX "$R/kit-spec"

cat > "$R/run.env" <<EOF
RUN=$RUN
TRACK=$TRACK
CHECKER=$CHECKER
SEATS="${SEATS[*]}"
RESULT=$R/result
KIT_SPEC=$R/kit-spec
KIT_FULL=$KIT
EOF
echo "prepared $R"
