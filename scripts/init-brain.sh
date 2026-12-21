#!/usr/bin/env bash
# Makes <brain-dir> a git repo with notes/, INDEX.md and the kit's commit check (core.hooksPath).
# Usage: scripts/init-brain.sh <brain-dir>. Exit 0 ready, 1 first commit blocked, 2 symlink refused.
ROOT=$(cd "$(dirname "$0")/.." && pwd -P)
B=${1:-}
[ -n "$B" ] || { echo "usage: init-brain.sh <brain-dir>" >&2; exit 2; }  # an empty path would make git act on the current repo
# This runs outside the sandbox: a symlink the agent planted would steer its writes anywhere.
for f in "$B" "$B/.git" "$B/INDEX.md" "$B/notes"; do
  [ -L "$f" ] && { echo "refusing: $f is a symlink" >&2; exit 2; }
done
mkdir -p "$B/notes"
[ -f "$B/INDEX.md" ] || cp "$ROOT/scripts/project/INDEX.template.md" "$B/INDEX.md"
if [ -d "$B/.git" ]; then
  git -C "$B" config core.hooksPath "$ROOT/scripts/hooks"  # re-arm the commit check if it was lost
  exit 0
fi
git -C "$B" init -q && git -C "$B" config core.hooksPath "$ROOT/scripts/hooks" && git -C "$B" add -A
if ! git -C "$B" commit -qm "Brain created"; then
  rm -rf "$B/.git"  # only the repo just made here; the brain files stay as they were
  echo "fix $B/INDEX.md as above, then run again" >&2; exit 1
fi
