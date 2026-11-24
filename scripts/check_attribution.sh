#!/usr/bin/env bash
# Fails if a tracked file, a commit message or a commit identity contains a tool-attribution
# string, or if any commit is not authored and committed by the project identity (rule R4).
# Patterns are stored base64-encoded so this file does not match itself.
set -u
cd "$(dirname "$0")/.." || exit 2

IDENTITY="jaswantraj969 <jaswantraj969@gmail.com>"
ENCODED="Y28tYXV0aG9yZWQtYnk= Y2xhdWRl YW50aHJvcGlj Y29waWxvdA== Y2hhdGdwdA== bm9yZXBseUA="
status=0

for encoded in $ENCODED; do
  pattern=$(printf '%s' "$encoded" | base64 -d)
  hits=$(git grep -I -i -l -F -e "$pattern" -- . 2>/dev/null || true)
  if [ -n "$hits" ]; then
    echo "FOUND in tracked files (pattern #$encoded):"; echo "$hits"; status=1
  fi
  if git rev-parse --verify -q HEAD >/dev/null; then
    msgs=$(git log --all --format='%H %B' | grep -i -F -e "$pattern" || true)
    if [ -n "$msgs" ]; then
      echo "FOUND in commit messages (pattern #$encoded):"; echo "$msgs"; status=1
    fi
  fi
done

if git rev-parse --verify -q HEAD >/dev/null; then
  bad=$(git log --all --format='%H|%an <%ae>|%cn <%ce>' |
    awk -F'|' -v id="$IDENTITY" '$2 != id || $3 != id')
  if [ -n "$bad" ]; then
    echo "Commits with another author or committer identity:"; echo "$bad"; status=1
  fi
fi

[ "$status" -eq 0 ] && echo "ATTRIBUTION_CHECK=clean"
exit "$status"
