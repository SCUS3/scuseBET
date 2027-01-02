#!/bin/bash
# Advisor auto-merge (owner, 12/19: "self-learning enhancements applied without my intervention"; 1/2: "have it automated").
# The daily advisor check-in pushes bug fixes to branches named advisor/*. Each night, after grading, this merges any
# such branch into the local main ONLY if:
#   1. it touches no rule, stake or weight file (those stay under the owner's freeze and the 3-night 95% weight gate),
#   2. it merges into main without conflicts and doesn't clash with uncommitted local changes,
#   3. the full test suite passes on the merged result.
# The merge is tried on a scratch branch first; main moves only after the tests pass. (A plain merge, not fast-forward
# only: the noon status commit always lands after the morning check-in pushes, so branches are never fast-forwards.)
# Anything that fails a check is left unmerged and listed in status/ADVISOR.md for the next check-in to see.
# No betting API is called. Safe to run when there are no advisor branches (it does nothing).
cd "$(dirname "$0")/.." || exit 1
PY=/Library/Frameworks/Python.framework/Versions/3.11/bin/python3
[ -x "$PY" ] || PY=python3
PROTECTED='^(nbaprops/config\.py|sam_weights\.json|sam_weights_history\.json|bp_learn\.py|nbaprops/rules/tonight\.py|nbaprops/pricing/samscore\.py|nbaprops/pricing/samfit\.py|CLAUDE\.md|\.env|scripts/advisor_merge\.sh)$'
LOG=status/ADVISOR.md
TMP=advisor-merge-tmp
note() {  # log a rejection once per branch head, not every night
  grep -qF "$B@$SHA:" "$LOG" || echo "- $NOW $B@$SHA: $1" >> "$LOG"
}
git fetch -q --prune origin '+refs/heads/advisor/*:refs/remotes/origin/advisor/*' 2>/dev/null || { echo "advisor: fetch failed"; exit 0; }
[ "$(git rev-parse --abbrev-ref HEAD)" = "main" ] || { echo "advisor: not on main, skipped"; exit 0; }
mkdir -p status; [ -f "$LOG" ] || printf '# Advisor auto-merge log\n\nOne line per advisor/* branch the nightly job merged or left unmerged.\n\n' > "$LOG"
for B in $(git for-each-ref --format='%(refname:short)' refs/remotes/origin/advisor/); do
  if git merge-base --is-ancestor "$B" HEAD; then continue; fi                      # already merged
  NOW=$(date "+%Y-%m-%d %H:%M")
  SHA=$(git rev-parse --short "$B")
  BASE=$(git merge-base HEAD "$B")
  BAD=$(git diff --name-only "$BASE" "$B" | grep -E "$PROTECTED")
  if [ -n "$BAD" ]; then
    note "not merged (touches protected files: $(echo $BAD | tr '\n' ' '); owner must merge it by hand)"; continue
  fi
  DIRTY=$( { git diff --name-only; git diff --cached --name-only; } | sort -u)
  CLASH=$(comm -12 <(echo "$DIRTY") <(git diff --name-only "$BASE" "$B" | sort -u))
  if [ -n "$CLASH" ]; then
    note "not merged (files changed locally and on the branch: $(echo $CLASH | tr '\n' ' '))"; continue
  fi
  git branch -q -f "$TMP" HEAD
  git checkout -q "$TMP" 2>/dev/null || { echo "- $NOW $B: checkout failed" >> "$LOG"; continue; }
  if ! git merge -q --no-edit -m "Merge $B (advisor auto-merge, tests passed)" "$B" >/dev/null 2>&1; then
    git merge --abort 2>/dev/null; git checkout -q main; git branch -q -D "$TMP"
    note "not merged (conflicts with main; needs a rebase)"; continue
  fi
  PYC=$(mktemp -d)                                   # fresh bytecode cache: no stale .pyc from another branch
  runtests() { PYTHONPYCACHEPREFIX="$PYC" "$PY" -m pytest -q -p no:cacheprovider > /tmp/advisor_tests.log 2>&1; }
  # one retry: the real-data check can trip when a prescan writes data during the run (seen 1/2)
  if runtests || { sleep 60; runtests; }; then
    git checkout -q main && git merge -q --ff-only "$TMP" \
      && echo "- $NOW $B@$SHA: merged ($(git log -1 --format=%s "$B"))" >> "$LOG"
  else
    git checkout -q main
    note "not merged (tests failed: $(tail -1 /tmp/advisor_tests.log))"
  fi
  rm -rf "$PYC"
  git branch -q -D "$TMP" 2>/dev/null
done
exit 0
