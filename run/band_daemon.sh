#!/usr/bin/env bash
# Run one Band Desktop daemon (jamd) for a Unix user, with the model login and the settings its seats
# need. Started by seats.sh as a systemd service; the login arrives as a systemd credential.
set -euo pipefail
set -a
. "${CREDENTIALS_DIRECTORY:?run through systemd}/claude"
set +a
# A job left in the background wakes nobody when it ends, so checks run inside the turn.
export CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1 CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 BASH_DEFAULT_TIMEOUT_MS=600000 BASH_MAX_TIMEOUT_MS=3300000
export NO_COLOR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
exec /usr/bin/band daemon run
