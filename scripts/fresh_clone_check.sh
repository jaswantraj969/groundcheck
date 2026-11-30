#!/usr/bin/env bash
# Fresh-clone check (P12): clone the committed HEAD into a short path and run the README's
# commands in the README's order (Quickstart, end-to-end test, Development). Ends with
# FAILED_STEPS=<n>; the pytest summaries are in the log; the last step checks that no tracked
# file was modified. Writes docs/progress/logs/fresh-clone-check.txt in this repository.
#
# Isolation (not README steps, recorded in the log):
# - COMPOSE_PROJECT_NAME=gcfresh, so the clone gets its own database, model and demo volumes;
# - .env is created from .env.example with random values for every change-me entry, as the
#   README asks the reader to do;
# - the clone and its volumes are removed at the end.
# Needs: Docker Desktop running, Ollama with llama3.2:3b on the host, ports 5433, 6380 and 8180
# free (stop this repository's stack first: bash scripts/tasks.sh stack-down; db-down).
set -u
cd "$(dirname "$0")/.." || exit 2
case "$PWD" in /[a-z]/*) cd "/$(printf '%s' "${PWD:1:1}" | tr '[:lower:]' '[:upper:]')${PWD:2}" || exit 2 ;; esac
src=$PWD
dest=${FRESH_CLONE_DIR:-/C/gcfc}
log="$src/docs/progress/logs/fresh-clone-check.txt"
failures=0
export COMPOSE_PROJECT_NAME=gcfresh

exec > >(tee "$log") 2>&1

step() {
  local label=$1; shift
  printf '\n=== %s\n$ %s\n' "$label" "$*"
  local start=$SECONDS
  "$@"
  local code=$?
  echo "STEP_EXIT[$label]=$code ($((SECONDS - start)) s)"
  [ "$code" -eq 0 ] || failures=$((failures + 1))
}

echo "fresh-clone check, $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "source commit $(git -C "$src" rev-parse HEAD); clone at $dest; COMPOSE_PROJECT_NAME=$COMPOSE_PROJECT_NAME"
if [ -e "$dest" ]; then
  if [ -f "$dest/.git/fresh-clone-check-marker" ]; then
    rm -rf "$dest"
  else
    echo "STOPPED: $dest exists and was not made by this check"; exit 2
  fi
fi
step clone git clone --quiet "$src" "$dest"
cd "$dest" || exit 2
touch .git/fresh-clone-check-marker

# Quickstart
step env-file bash -c 'cp .env.example .env && python - <<EOF
import re, secrets
text = open(".env", encoding="utf-8").read()
text = re.sub(r"change-me[\w-]*", lambda m: secrets.token_urlsafe(18), text)
open(".env", "w", encoding="utf-8", newline="\n").write(text)
EOF
grep -c change-me .env | grep -qx 0'
step stack-up bash scripts/tasks.sh stack-up
step seed-demo bash scripts/tasks.sh seed-demo
# End-to-end test
step npm-ci npm --prefix frontend ci --no-audit --no-fund
step playwright-install npx --prefix frontend playwright install chromium
step e2e bash scripts/tasks.sh e2e
# Development
step uv-sync bash -c 'cd backend && uv sync && cd ..'
step lint bash scripts/tasks.sh lint
step typecheck bash scripts/tasks.sh typecheck
step test bash scripts/tasks.sh test
step db-up bash scripts/tasks.sh db-up
step test-integration bash scripts/tasks.sh test-integration
# No tracked file may have changed.
step tracked-files-unchanged bash -c 'out=$(git status --porcelain --untracked-files=no); echo "${out:-clean}"; [ -z "$out" ]'
step stack-down bash scripts/tasks.sh stack-down

echo
echo "cleanup: removing the clone's volumes and the clone"
docker compose -p "$COMPOSE_PROJECT_NAME" -f infra/docker-compose.yml --profile app down -v >/dev/null 2>&1
cd "$src" || exit 2
rm -rf "$dest"
echo "FAILED_STEPS=$failures"
exit "$failures"
