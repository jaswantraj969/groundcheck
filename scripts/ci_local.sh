#!/usr/bin/env bash
# Local mirror of .github/workflows/ci.yml. Runs every step even after a failure, so one log
# shows the whole state, and ends with CI_LOCAL_EXIT=<number of failed steps>. This is not a
# GitHub Actions run: it uses this machine's OS, tools and services.
set -u
cd "$(dirname "$0")/.." || exit 2
# Git Bash on Windows: use an upper-case drive letter (/C/...). With /c/..., Vitest can load its
# internals twice and every suite fails with "Cannot read properties of undefined (reading
# 'config')" (seen on this machine, 2026-11-24).
case "$PWD" in /[a-z]/*) cd "/$(printf '%s' "${PWD:1:1}" | tr '[:lower:]' '[:upper:]')${PWD:2}" || exit 2 ;; esac
root=$PWD
failures=0

step() {
  local label=$1; shift
  printf '\n=== %s\n$ %s\n' "$label" "$*"
  "$@"
  local code=$?
  echo "STEP_EXIT[$label]=$code"
  [ "$code" -eq 0 ] || failures=$((failures + 1))
}

step lint bash scripts/tasks.sh lint
step typecheck bash scripts/tasks.sh typecheck
step tests bash scripts/tasks.sh test
step tests-integration bash scripts/tasks.sh test-integration
step attribution bash scripts/check_attribution.sh
step numbers-traced bash scripts/tasks.sh check-numbers

if [ -f frontend/package.json ]; then
  cd "$root/frontend" || exit 2
  step npm-lint npm run lint
  step npm-typecheck npm run typecheck
  step npm-build npm run build
  cd "$root" || exit 2
fi

GITLEAKS=$(command -v gitleaks || find "$HOME/.cache/pre-commit" -path '*/bin/gitleaks*' -type f 2>/dev/null | head -1)
if [ -n "$GITLEAKS" ]; then
  step gitleaks-full-history "$GITLEAKS" detect --source . --no-banner --redact --log-opts=--all
else
  echo "STEP_EXIT[gitleaks-full-history]=not-found"
  failures=$((failures + 1))
fi

echo
echo "CI_LOCAL_EXIT=$failures"
exit "$failures"
