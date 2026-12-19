#!/bin/bash
# Advisor auto-merge (owner, 12/19: "self-learning enhancements applied without my intervention").
# The daily advisor check-in pushes bug fixes to branches named advisor/*. Each night, after grading, this merges
# any such branch into the local main ONLY if:
#   1. it is a fast-forward of main (no rewritten history),
#   2. it touches no rule, stake or weight file (those stay under the owner's freeze and the 3-night 95% weight gate),
#   3. the full test suite passes on it.
# Anything that fails a check is left unmerged and listed in status/ADVISOR.md for the next check-in to see.
# No betting API is called. Safe to run when there are no advisor branches (it does nothing).
cd "$(dirname "$0")/.." || exit 1
PY=/Library/Frameworks/Python.framework/Versions/3.11/bin/python3
PROTECTED='^(nbaprops/config\.py|sam_weights\.json|sam_weights_history\.json|bp_learn\.py|nbaprops/rules/tonight\.py|nbaprops/pricing/samscore\.py|nbaprops/pricing/samfit\.py|CLAUDE\.md|\.env|scripts/advisor_merge\.sh)$'
LOG=status/ADVISOR.md
git fetch -q origin '+refs/heads/advisor/*:refs/remotes/origin/advisor/*' 2>/dev/null || { echo "advisor: fetch failed"; exit 0; }
[ "$(git rev-parse --abbrev-ref HEAD)" = "main" ] || { echo "advisor: not on main, skipped"; exit 0; }
for B in $(git for-each-ref --format='%(refname:short)' refs/remotes/origin/advisor/); do
  if git merge-base --is-ancestor "$B" HEAD; then continue; fi                      # already merged
  NOW=$(date "+%Y-%m-%d %H:%M")
  if ! git merge-base --is-ancestor HEAD "$B"; then
    echo "- $NOW $B: not merged (not a fast-forward of main; needs a rebase)" >> "$LOG"; continue
  fi
  BAD=$(git diff --name-only HEAD "$B" | grep -E "$PROTECTED")
  if [ -n "$BAD" ]; then
    echo "- $NOW $B: not merged (touches protected files: $(echo $BAD | tr '\n' ' '); owner must approve)" >> "$LOG"; continue
  fi
  DIRTY=$( { git diff --name-only; git diff --cached --name-only; } | sort -u)
  CLASH=$(comm -12 <(echo "$DIRTY") <(git diff --name-only HEAD "$B" | sort -u))
  if [ -n "$CLASH" ]; then
    echo "- $NOW $B: not merged (files changed locally and on the branch: $(echo $CLASH | tr '\n' ' '))" >> "$LOG"; continue
  fi
  git checkout -q "$B" 2>/dev/null || { echo "- $NOW $B: checkout failed" >> "$LOG"; continue; }
  if "$PY" -m pytest -q -p no:cacheprovider > /tmp/advisor_tests.log 2>&1; then
    git checkout -q main && git merge -q --ff-only "$B" \
      && echo "- $NOW $B: merged ($(git log -1 --format=%s "$B"))" >> "$LOG"
  else
    git checkout -q main
    echo "- $NOW $B: not merged (tests failed: $(tail -1 /tmp/advisor_tests.log))" >> "$LOG"
  fi
done
exit 0
