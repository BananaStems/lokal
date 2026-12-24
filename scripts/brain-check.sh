#!/usr/bin/env bash
# Keeps brain/INDEX.md small, complete and free of repeated items.
# Exit 0 ok, 1 needs condensing/fixing, 2 file missing.
f=${1:-brain/INDEX.md}
cap=1500
[ -f "$f" ] || { echo "missing: $f"; exit 2; }

tokens=$(( $(wc -c < "$f") / 4 ))  # rough: ~4 characters per token
[ "$tokens" -le "$cap" ] || { echo "over budget: ~$tokens/$cap tokens, condense INDEX.md"; exit 1; }

for s in Goal Doing Next Done Decisions Notes; do
  grep -qx "## $s" "$f" || { echo "missing section: ## $s"; exit 1; }
done

# shortcut: catches case/punctuation repeats only, not reworded ones; the agent condenses those.
dup=$(grep '^- ' "$f" | tr '[:upper:]' '[:lower:]' | tr -d '[:punct:]' | LC_ALL=C sort | LC_ALL=C uniq -d | head -1)  # C: other settings take all lines of a foreign script for the same
[ -z "$dup" ] || { echo "duplicate item: $dup"; exit 1; }

echo "INDEX.md ~$tokens/$cap tokens"
