#!/usr/bin/env bash
# Brings <brain-dir>/INDEX.md within the cap by moving items, word for word, into notes/: Done first, then Decisions, then Notes.
# Usage: scripts/brain-fit.sh <brain-dir>. Exit 0 within the cap, 1 still over it, 2 refused or failed. Each section keeps one item.
B=${1:?usage: brain-fit.sh <brain-dir>}
CHECK=$(dirname "$0")/brain-check.sh
cap=$(sed -n 's/^cap=//p' "$CHECK")
[ $(($("$CHECK" "$B/INDEX.md" size) / 4)) -gt "$cap" ] || exit 0
die() { echo "brain-fit: $*" >&2; exit 2; }
# A link planted by the agent would steer the writes.
for f in "$B/.git" "$B/INDEX.md" "$B/notes" "$B/notes/done.md" "$B/notes/decisions.md" "$B/notes/list.md"; do
  [ -L "$f" ] && die "refusing: $f is a symlink"
done
for f in done.md decisions.md list.md; do
  [ ! -e "$B/notes/$f" ] || [ -f "$B/notes/$f" ] || die "refusing: $B/notes/$f is not a file"
done
# In .git: on the notes' own volume, so each rename is whole, and what a kill leaves there is never committed.
export W; W=$(mktemp -d "$B/.git/fit.XXXXXX") || die "no temporary folder"
trap 'rm -rf "$W"' EXIT
git -C "$B" show HEAD:./INDEX.md > "$W/old" 2>/dev/null  # tells which items this commit adds; none without a commit

MAX=$((cap * 4 + 3)) LC_ALL=C awk '
function name(s) { sub(/^## /, "", s); sub(/[ \t\r]+$/, "", s); return s }
BEGIN {
  W = ENVIRON["W"]; file["Done"] = "done.md"; file["Decisions"] = "decisions.md"; file["Notes"] = "list.md"
  while ((getline l < (W "/old")) > 0) if (l ~ /^## /) s = name(l); else was[s, l] = 1
  s = ""
}
function starts(l) { return l ~ /^([-*+]|[0-9]+[.)])[ \t]/ }
{
  line[NR] = $0; if (s != "Goal" || $0 ~ /^## /) size += length($0) + 1  # as brain-check.sh counts
  if ($0 ~ /^#+ /) { if ($0 ~ /^## /) s = name($0); cur = 0; sec[NR] = s; next }
  sec[NR] = s
  if (!(s in file)) next
  if ($0 ~ "^- older: notes/" file[s] "[ \t\r]*$") { mark[s] = NR; cur = 0; next }
  if (starts($0)) { cur = ++n[s]; item[NR] = cur; first[s, cur] = last[s, cur] = NR; next }
  if (!cur || $0 ~ /^[ \t\r]*$/) next
  if (NR > last[s, cur] + 1 && $0 !~ /^[ \t]/) { cur = 0; next }  # after a blank line only an indented line is still the item
  for (i = last[s, cur] + 1; i <= NR; i++) item[i] = cur
  last[s, cur] = NR
}
END {
  split("Done Decisions Notes", order, " ")
  for (o = 1; o <= 3; o++) {
    s = order[o]; m = n[s]
    if (m < 2) continue
    top = !((s, line[first[s, 1]]) in was) && ((s, line[first[s, m]]) in was)  # the newest is at the top: take from the bottom
    for (k = 1; k < m && size > ENVIRON["MAX"]; k++) {
      i = top ? m - k + 1 : k; gone[s, i] = 1
      for (j = first[s, i]; j <= last[s, i]; j++) size -= length(line[j]) + 1
      if (!moved[s]++ && !mark[s]) size += length("- older: notes/" file[s]) + 1
    }
  }
  for (j = 1; j <= NR; j++) if (!((sec[j], item[j]) in gone) && j != mark[sec[j]] && line[j] !~ /^[ \t\r]*$/) end[sec[j]] = j
  for (j = 1; j <= NR; j++) {
    s = sec[j]
    if ((s, item[j]) in gone) { print line[j] > (W "/" file[s]); continue }
    if (moved[s] && j == mark[s]) continue
    print line[j] > (W "/INDEX.md")
    if (moved[s] && j == end[s]) print (mark[s] ? line[mark[s]] : "- older: notes/" file[s]) > (W "/INDEX.md")
  }
}' "$B/INDEX.md" || die "could not read INDEX.md"

# Nothing may be lost on the way: the same lines must come out as went in.
lines() { cat "$@" | grep -av '^- older: notes/' | LC_ALL=C sort | cksum; }
set --; for f in done.md decisions.md list.md; do [ -f "$W/$f" ] && set -- "$@" "$f"; done
if [ $# -gt 0 ]; then
  [ "$(lines "$B/INDEX.md")" = "$(cd "$W" && lines INDEX.md "$@")" ] || die "lines would be lost, nothing written"
  # All new files first, then only renames. The notes go first: a stop in between leaves a line in both places, never in none.
  # shortcut: a kill between two renames leaves the moved lines twice, nothing is lost; upgrade if that is ever seen
  mkdir -p "$B/notes" || die "cannot write in $B"
  for f; do
    if [ -e "$B/notes/$f" ]; then
      cp "$B/notes/$f" "$W/$f.bak" && cp "$B/notes/$f" "$W/$f.new" || die "could not copy notes/$f"
      [ -z "$(tail -c 1 "$W/$f.new")" ] || echo >> "$W/$f.new" || die "could not write notes/$f"
    fi
    cat "$W/$f" >> "$W/$f.new" && chmod 644 "$W/$f.new" || die "could not write notes/$f"
  done
  chmod 644 "$W/INDEX.md" || die "could not write INDEX.md"
  renamed=()
  back() {  # the notes as they were
    local f
    for f in ${renamed[@]+"${renamed[@]}"}; do
      if [ -e "$W/$f.bak" ]; then mv -f "$W/$f.bak" "$B/notes/$f"; else rm -f "$B/notes/$f"; fi
    done
    die "could not write $1, nothing moved"
  }
  for f; do mv -f "$W/$f.new" "$B/notes/$f" || back "notes/$f"; renamed+=("$f"); done
  mv -f "$W/INDEX.md" "$B/INDEX.md" || back INDEX.md
  for f; do echo "moved $(($(wc -l < "$W/$f"))) lines to notes/$f"; done
fi
[ $(($("$CHECK" "$B/INDEX.md" size) / 4)) -le "$cap" ]
