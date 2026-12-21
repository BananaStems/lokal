#!/usr/bin/env bash
# Creates or repairs a project under <kit>/projects/: brain/ (own git, kit commit check), output/, .sessions/.
# Usage: scripts/new-project.sh <project-dir>. Exit 0 ready, 1 first brain commit blocked, 2 not a project path.
ROOT=$(cd "$(dirname "$0")/.." && pwd -P)
name=$(basename "$1")
parent=$(cd "$(dirname "$1")" 2>/dev/null && pwd -P)
if [ "$parent" != "$ROOT/projects" ] || [ "$name" = . ] || [ "$name" = .. ]; then
  echo "not a project folder: $1 (use projects/<name>)" >&2; exit 2
fi
P="$parent/$name"
# This runs outside the sandbox: a symlink the agent planted would steer its writes anywhere.
for f in "$P" "$P/.git" "$P/brain" "$P/brain/.git" "$P/brain/INDEX.md" "$P/output" "$P/.sessions"; do
  [ -L "$f" ] && { echo "refusing: $f is a symlink" >&2; exit 2; }
done
mkdir -p "$P/brain" "$P/output" "$P/.sessions"
# An empty repo that tracks nothing makes OpenCode take the project, not the kit, as its root.
[ -d "$P/.git" ] || { git -C "$P" init -q && echo '*' >> "$P/.git/info/exclude"; }
exec "$ROOT/scripts/init-brain.sh" "$P/brain"
