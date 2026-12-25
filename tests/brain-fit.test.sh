#!/usr/bin/env bash
# The commit check makes room in INDEX.md by moving lines into notes. Run: bash tests/brain-fit.test.sh
ROOT=$(cd "$(dirname "$0")/.." && pwd -P)
export GIT_CONFIG_GLOBAL=/dev/null
T=$(mktemp -d "${TMPDIR:-/tmp}/brain-fit.XXXXXX") && [ -d "$T" ] || exit 1
trap 'rm -rf "$T"' EXIT
fails=0
ok() { local n=$1; shift; if "$@" >/dev/null 2>&1; then echo "PASS $n"; else echo "FAIL $n"; fails=$((fails + 1)); fi; }
new() { B="$T/$1/brain"; "$ROOT/scripts/init-brain.sh" "$B" >/dev/null 2>&1 || exit 1; }
# items <word> <count>: items of about 100 bytes each.
items() { local i; for ((i = 1; i <= $2; i++)); do printf -- '- %s item %03d %080d\n' "$1" "$i" 0; done; }
# index <goal> <doing> <next> <done> <decisions> <notes>: writes $B/INDEX.md, each part a block of lines.
index() { local s; { printf '# Brain index\n'; for s in Goal Doing Next Done Decisions Notes; do printf '\n## %s\n' "$s"; [ -z "$1" ] || printf '%s\n' "$1"; shift; done; } > "$B/INDEX.md"; }
commit() { git -C "$B" add -A && git -C "$B" commit -qm c 2>&1; }
base() { git -C "$B" add -A && git -C "$B" -c core.hooksPath=/dev/null commit -qm base --allow-empty; }  # what HEAD holds, over the cap or not
has() { grep -qxF -- "$1" "$B/$2"; }
lacks() { ! has "$@"; }
small() { [ $(($(wc -c < "$B/INDEX.md") / 4)) -le 1500 ]; }
clean() { [ -z "$(git -C "$B" status --porcelain)" ]; }
# The commit holds in INDEX.md and the notes exactly the lines of $T/before: none lost, none twice.
kept() { [ "$(grep -av '^- older: notes/' "$T/before" | LC_ALL=C sort)" = "$({ git -C "$B" show HEAD:INDEX.md; local f; for f in done decisions list; do git -C "$B" show "HEAD:notes/$f.md" 2>/dev/null; done; } | grep -av '^- older: notes/' | LC_ALL=C sort)" ]; }
older() { [ "$(grep -cxF -- "- older: notes/$1.md" "$B/INDEX.md")" = 1 ] && [ "$(awk -v s="## $2" '$0 == s {on=1; next} /^## / {on=0} on && NF {l=$0} END {print l}' "$B/INDEX.md")" = "- older: notes/$1.md" ]; }

# A long Done goes through at the first try, and nothing changes on the way.
new long
odd=$'- odd \\n \\\\ "q" $x  Größe 図面  \n\tfurther line with a tab\n\n  after a blank line\nand a lazy one'
index "" "" "" "$odd
$(items done 90)" "" ""
cp "$B/INDEX.md" "$T/before"
ok long_committed_first_try commit
ok long_within_cap small
ok long_every_line_kept kept
ok long_tree_clean clean
ok long_older_once older done Done
ok odd_lines_moved_together eval '[ "$(head -5 "$B/notes/done.md")" = "$odd" ]'
ok last_item_stays has "$(items done 90 | tail -1)" INDEX.md
items done 40 | sed 's/done/more/' > "$T/more"
awk -v f="$T/more" '/^## Decisions/ { while ((getline l < f) > 0) print l } { print }' "$B/INDEX.md" > "$T/i" && cp "$T/i" "$B/INDEX.md"
cat "$B/INDEX.md" "$B/notes/done.md" > "$T/before"
ok second_run_committed commit
ok second_run_within_cap small
ok second_run_every_line_kept kept
ok second_run_older_once_at_the_end older done Done
ok second_run_marker_not_moved lacks "- older: notes/done.md" notes/done.md

# Within the cap: not touched.
new short; index "" "" "" "$(items done 5)" "" ""; cp "$B/INDEX.md" "$T/before"
ok short_committed commit
ok short_untouched cmp "$T/before" "$B/INDEX.md"
ok short_no_note eval '[ ! -e "$B/notes/done.md" ]'

# Order: Done, then Decisions, then Notes.
new order; index "" "" "" "$(items done 10)" "$(items decision 40)" "$(items note 20)"
ok order_committed commit
ok order_done_one_left eval '[ "$(grep -c "^- done item" "$B/INDEX.md")" = 1 ]'
ok order_decisions_moved has "$(items decision 1)" notes/decisions.md
ok order_decisions_older older decisions Decisions
ok order_notes_untouched eval '[ ! -e "$B/notes/list.md" ] && [ "$(grep -c "^- note item" "$B/INDEX.md")" = 20 ]'
new order2; index "" "" "" "$(items done 80)" "$(items decision 10)" ""
ok done_first commit
ok decisions_untouched_while_done_has_two eval '[ ! -e "$B/notes/decisions.md" ]'
new notes; index "" "" "" "$(items done 3)" "$(items decision 3)" "$(items note 80)"
ok notes_last commit
ok notes_to_list older list Notes
ok notes_within_cap small

# The item that this commit adds stays, at the top or at the bottom.
new top; index "" "" "" "$(items done 70)" "" ""; base
index "" "" "" "- just now
  and its second line
$(items done 70)" "" ""
ok top_committed commit
ok top_newest_stays has "  and its second line" INDEX.md
ok top_furthest_goes_first has "$(items done 70 | tail -1)" notes/done.md
ok top_nearest_stays has "$(items done 1)" INDEX.md
new bottom; index "" "" "" "$(items done 70)" "" ""; base
index "" "" "" "$(items done 70)
- just now" "" ""
ok bottom_committed commit
ok bottom_newest_stays has "- just now" INDEX.md
ok bottom_furthest_goes_first has "$(items done 1)" notes/done.md
new neither; index "" "" "" "$(items done 70)" "" ""; base; printf 'x\n' >> "$B/INDEX.md"
ok neither_committed commit
ok neither_last_stays has "$(items done 70 | tail -1)" INDEX.md

# Every way to commit, and the index is as the commit afterwards.
big() { new "$1"; index "" "" "" "$(items done 3)" "" ""; commit >/dev/null; index "" "" "" "$(items done 90)" "" ""; cp "$B/INDEX.md" "$T/before"; }
big paths; ok commit_paths git -C "$B" commit -qm c -- INDEX.md
ok commit_paths_kept kept
ok commit_paths_clean clean
big all; ok commit_all git -C "$B" commit -qam c
ok commit_all_kept kept
ok commit_all_clean clean
big cd; ok commit_from_inside eval '(cd "$B" && git add INDEX.md && git commit -qm c)'
ok commit_from_inside_clean clean

# Staged and on disk differ: blocked, nothing written.
big part; git -C "$B" add INDEX.md; echo "not staged" >> "$B/INDEX.md"; cp "$B/INDEX.md" "$T/disk"
out=$(git -C "$B" commit -qm c 2>&1); ok unstaged_index_blocked eval '[[ $out == *"INDEX.md differs from what is staged"* ]]'
ok unstaged_index_left cmp "$T/disk" "$B/INDEX.md"
ok unstaged_index_no_note eval '[ ! -e "$B/notes/done.md" ]'
big partn; git -C "$B" add INDEX.md; echo mine > "$B/notes/done.md"
out=$(git -C "$B" commit -qm c 2>&1); ok unstaged_note_blocked eval '[[ $out == *"notes/done.md differs from what is staged"* ]]'
ok unstaged_note_left eval '[ "$(cat "$B/notes/done.md")" = mine ]'

# The goal does not count: long in another script (3 bytes a character), and with everything else at the cap.
long=$(printf -- '- '; for ((i = 0; i < 4000; i++)); do printf 図; done)
new goal; index "$long" "- a task" "" "$(items done 5)" "" ""; cp "$B/INDEX.md" "$T/before"
ok goal_long_committed commit
ok goal_long_nothing_moved cmp "$T/before" "$B/INDEX.md"
ok goal_long_no_note eval '[ ! -e "$B/notes/done.md" ]'
ok goal_long_fit_says_0 "$ROOT/scripts/brain-fit.sh" "$B"
new goalfit; index "$long" "" "" "$(items done 90)" "" ""; cp "$B/INDEX.md" "$T/before"
ok goal_long_makes_room commit
ok goal_long_every_line_kept kept
ok goal_long_moves_no_more_than_without_it eval 'k=$(grep -c "^- done" "$B/INDEX.md"); [ "$k" -ge 50 ] && [ "$k" -lt 65 ]'
ok goal_long_stays has "$long" INDEX.md
new goalover; index "$long" "$(items doing 70)" "" "" "" ""
out=$(commit); ok goal_long_not_the_longest eval '[[ $out == *"(~17"[0-9][0-9]"/1500 tokens). ## Doing is the longest"* ]]'
index "" "" "" "" "" ""; awk -v f="$T/i" '/^## Doing/ { print "## Goals we dropped"; for (i = 0; i < 70; i++) print "- pool " i, sprintf("%090d", i) } { print }' "$B/INDEX.md" > "$T/i" && cp "$T/i" "$B/INDEX.md"
out=$(commit); ok goal_like_section_counts eval '[[ $out == *"## Goals we dropped is the longest"* ]]'

# Doing and Next alone over the cap.
new stuck; index "$(items goal 20)" "$(items doing 60)" "$(items next 10)" "$(items done 5)" "" ""
out=$(commit); ok stuck_blocked eval '[[ $out =~ "INDEX.md is still over budget (~"[0-9]+"/1500 tokens). ## Doing is the longest (~"[0-9]+"). Move detail from there into brain/notes/ and commit again." ]]'
cp "$B/notes/done.md" "$T/done"
commit >/dev/null; ok stuck_nothing_moved_twice cmp "$T/done" "$B/notes/done.md"
ok stuck_goal_stays eval '[ "$(grep -c "^- goal item" "$B/INDEX.md")" = 20 ]'
"$ROOT/scripts/brain-fit.sh" "$B" >/dev/null 2>&1; ok fit_says_1_when_over eval "[ $? = 1 ]"

# Links are refused, and nothing is written.
for at in notes notes/done.md notes/list.md; do
  new "link-$((++l))"; index "" "" "" "$(items done 90)" "" ""; cp "$B/INDEX.md" "$T/before"
  out="$T/out-$l"; mkdir "$out"; : > "$out/f"
  if [ "$at" = notes ]; then rm -rf "$B/notes"; ln -s "$out" "$B/notes"; else ln -s "$out/f" "$B/$at"; fi
  "$ROOT/scripts/brain-fit.sh" "$B" >/dev/null 2>&1; ok "link_${at}_refused" eval "[ $? = 2 ]"
  ok "link_${at}_index_untouched" cmp "$T/before" "$B/INDEX.md"
  ok "link_${at}_nothing_through" eval '[ ! -s "$out/f" ] && [ "$(ls -A "$out")" = f ]'
  ok "link_${at}_commit_blocked" eval '! commit'
done

# A failed run leaves no line twice; a killed one loses none.
fit() { "$ROOT/scripts/brain-fit.sh" "$B" 2>&1; }
own() { items done 30 | sed 's/done/own/'; }
new fail; index "" "" "" "$(items done 90)" "" ""; own > "$B/notes/done.md"; cp "$B/INDEX.md" "$T/before"; own >> "$T/before"
git -C "$B" add -A; chflags uchg "$B/INDEX.md"
out=$(git -C "$B" commit -qm c 2>&1); rc=$?; chflags nouchg "$B/INDEX.md"
ok rename_fails_blocked eval '[ $rc != 0 ] && [[ $out != *"is the longest"* ]]'
ok rename_fails_note_put_back eval '[ "$(cat "$B/notes/done.md")" = "$(own)" ]'
ok rename_fails_then_committed commit
ok rename_fails_nothing_twice kept
ok rename_fails_no_leftovers eval '[ -z "$(find "$B" -name "*fit*")" ]'
new fail2; index "" "" "" "$(items done 3)" "$(items decision 90)" ""; : > "$B/notes/decisions.md"; chflags uchg "$B/notes/decisions.md"
cp "$B/INDEX.md" "$T/before"; fit >/dev/null; rc=$?; chflags nouchg "$B/notes/decisions.md"
ok second_note_fails eval '[ $rc = 2 ] && [ ! -e "$B/notes/done.md" ] && cmp "$T/before" "$B/INDEX.md"'
new dirnote; index "" "" "" "$(items done 90)" "" ""; mkdir "$B/notes/done.md"; cp "$B/INDEX.md" "$T/before"
fit >/dev/null; rc=$?; ok note_that_is_a_folder_refused eval '[ $rc = 2 ] && cmp "$T/before" "$B/INDEX.md" && [ -z "$(ls -A "$B/notes/done.md")" ]'
# An mv that kills brain-fit.sh at the rename of INDEX.md, before it ($KILL empty: between the renames) or after it.
mkdir "$T/bin"; printf '#!/bin/sh\nfor last; do :; done\ncase $last in */INDEX.md) [ -z "$KILL" ] || /bin/mv "$@"; kill -9 $PPID; exit 1;; esac\nexec /bin/mv "$@"\n' > "$T/bin/mv"; chmod +x "$T/bin/mv"
killed() { PATH="$T/bin:$PATH" fit >/dev/null 2>&1; [ $? = 137 ]; }
# Every line of $T/before is in INDEX.md or a note of the commit at least as often.
there() { [ -z "$(LC_ALL=C comm -23 <(grep -av '^- older: notes/' "$T/before" | LC_ALL=C sort) <({ git -C "$B" show HEAD:INDEX.md; git -C "$B" ls-files notes | while read -r f; do git -C "$B" show "HEAD:$f"; done; } | LC_ALL=C sort))" ]; }
new kill; index "" "" "" "$(items done 90)" "" ""; cp "$B/INDEX.md" "$T/before"
ok killed_between_the_writes killed
ok after_a_kill_committed commit
ok after_a_kill_every_line_there there
ok after_a_kill_clean clean
# A repeat of a moved item, added after a kill, is a line of its own.
for note in done Done; do
  new "repeat-$((++r))"; index "" "" "" "$(items done 3)" "" ""; echo "my own" > "$B/notes/$note.md"; commit >/dev/null
  index "" "" "" "$(items done 90)" "" ""; KILL=after killed
  [ $note = done ] || commit >/dev/null  # done.md: the repeat comes before any commit; Done.md: after one
  index "" "" "" "$(items done 1)
$(sed -n '/^## Done/,/^## Decisions/p' "$B/INDEX.md" | grep '^- done')
$(items done 40 | sed 's/done/more/')" "" ""
  cat "$B/INDEX.md" "$B/notes/$note.md" > "$T/before"
  ok "repeat_${note}_committed" commit
  ok "repeat_${note}_kept" there
done

# What a blocked commit moved is not left out of the next one.
# blocked <name> <goal> <doing>: a brain where a commit with -a moves lines and is then blocked.
blocked() { new "$1"; index "" "" "" "$(items done 3)" "" ""; commit >/dev/null; index "$2" "$3" "" "$(items done 90)" "" ""; cp "$B/INDEX.md" "$T/before"; git -C "$B" commit -qam c >/dev/null 2>&1; }
blocked again "" $'- same\n- Same!'
grep -v '^- Same!' "$B/INDEX.md" > "$T/i"; cp "$T/i" "$B/INDEX.md"
out=$(git -C "$B" commit -qam c2 2>&1); ok without_the_note_blocked eval '[[ $out == *"notes/done.md"*"git add"* ]]'
grep -v '^- Same!' "$T/before" > "$T/b" && cp "$T/b" "$T/before"
ok after_the_advice_committed commit
ok after_the_advice_every_line kept
blocked trim "" "$(items doing 70)"
index "" "" "" "$(sed -n '/^## Done/,/^## Decisions/p' "$B/INDEX.md" | grep '^- ')" "" ""
out=$(git -C "$B" commit -qam c2 2>&1); ok trimmed_without_the_note_blocked eval '[[ $out == *"notes/done.md"*"git add"* ]]'
out=$(git -C "$B" commit -qm c2 -- INDEX.md 2>&1); ok paths_without_the_note_blocked eval '[[ $out == *"notes/done.md"*"git add"* ]]'
ok trimmed_then_committed commit
ok trimmed_note_in_head git -C "$B" cat-file -e HEAD:notes/done.md

# A note tracked under another case: the disk takes it for the same file.
new case; index "" "" "" "$(items done 5)" "" ""; echo "my own" > "$B/notes/Done.md"; commit >/dev/null
index "" "" "" "$(items done 90)" "" ""; cp "$B/INDEX.md" "$T/before"; echo "my own" >> "$T/before"
ok other_case_committed commit
ok other_case_clean clean
ok other_case_in_that_file eval '[ "$(git -C "$B" ls-files notes)" = notes/Done.md ] && git -C "$B" show HEAD:notes/Done.md | grep -q "^- done item 001"'

# Reported as before.
new dup; index "" "" "" $'- same thing\n- Same thing!' "" ""
out=$(commit); ok repeat_reported eval '[[ $out == *"duplicate item: lines "[0-9]*" and "[0-9]*" of INDEX.md say the same. Delete one of them"*"ame thing"* ]]'
# The goal is the user's words: they may repeat an item, or themselves.
new goaldup; index $'- a task\n- a step\n- A step!' "- a task" "" "" "" ""
ok goal_repeats_no_duplicate commit
new missing; printf '# Brain index\n\n## Goal\n' > "$B/INDEX.md"
out=$(commit); ok section_reported eval '[[ $out == *"missing section: ## Doing"* ]]'

echo; [ "$fails" = 0 ] && echo "all passed" || echo "$fails failed"
exit $((fails > 0))
