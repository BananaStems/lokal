#!/usr/bin/env bash
# Keeps brain/INDEX.md small, complete and free of repeated items.
# Usage: brain-check.sh [file [size]]. Exit 0 ok, 1 needs fixing, 2 file missing.
f=${1:-brain/INDEX.md}
cap=1500
[ -f "$f" ] || { echo "missing: $f"; exit 2; }
# Its size in bytes, for the hook and brain-fit.sh too. The goal does not count: it is the user's, and may not be cut to make room.
size=$(LC_ALL=C awk '!goal || /^## / {n += length($0) + 1} /^## / {goal = /^## Goal[ \t\r]*$/} END {print n + 0}' "$f")
[ "${2-}" != size ] || { echo "$size"; exit 0; }

tokens=$((size / 4))  # rough: ~4 characters per token
[ "$tokens" -le "$cap" ] || {
  longest=$(LC_ALL=C awk '/^## / {s = $0} s != "" && s !~ /^## Goal[ \t\r]*$/ {n[s] += length($0) + 1} END {for (s in n) if (n[s] > max) {max = n[s]; m = s}; printf "%s is the longest (~%d)", m, max / 4}' "$f")
  echo "INDEX.md is still over budget (~$tokens/$cap tokens). $longest. Move detail from there into brain/notes/ and commit again."; exit 1; }

for s in Goal Doing Next Done Decisions Notes; do
  grep -qx "## $s" "$f" || { echo "missing section: ## $s"; exit 1; }
done

# shortcut: catches case/punctuation repeats only, not reworded ones; the agent merges those.
dup=$(LC_ALL=C awk '/^## / {goal = /^## Goal[ \t\r]*$/} !goal && /^- / {k = tolower($0); gsub(/[[:punct:]\r]/, "", k); if (k in seen) {print "lines " seen[k] " and " NR " of INDEX.md say the same. Delete one of them and commit again: " $0; exit} seen[k] = NR}' "$f")  # C: other settings take all lines of a foreign script for the same
[ -z "$dup" ] || { echo "duplicate item: $dup"; exit 1; }

echo "INDEX.md ~$tokens/$cap tokens"
