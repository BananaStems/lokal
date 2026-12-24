#!/usr/bin/env bash
# The launcher's U key: gets the new version, runs its installer without questions, opens Lokal again.
# If that fails or is stopped, the kit goes back to the version it had, so the next launch offers the update again.
#   scripts/update.sh --undo    undoes an update that a crash or power cut broke off (scripts/launch, when MARK is there)
ROOT=$(cd "$(dirname "$0")/.." && pwd -P)
cd "$ROOT" || exit 1
MARK=.git/lokal-update   # "<old commit> <pid>", from before the first change until the update is finished or undone
KEPT=.git/lokal-node_modules   # the old Node packages, as a failed npm ci leaves none

# In a session of its own, where Ctrl-C does not reach it: git stopped half way leaves a mix of two versions.
apart() { perl -MPOSIX=setsid -e 'setsid; exec @ARGV' "$@"; }
version() { sed -n 's/^## \([0-9.]*\).*/\1/p' CHANGELOG.md | head -1; }
busy() { local pid; read -r _ pid 2>/dev/null <"$MARK" && ps -o command= -p "$pid" | grep -q 'update\.sh'; }
undo() {
  local old
  trap "" INT TERM HUP
  read -r old _ 2>/dev/null <"$MARK" || return 0
  if apart git reset -q --keep "$old"; then   # --keep: never overwrites a file changed by hand
    [ ! -d "$KEPT" ] || { rm -rf node_modules; mv "$KEPT" node_modules; }
    printf '\nThe update did not finish. Lokal is still on version %s. Open it to use that or to try again.\n' "$(version)"
  else
    [ -d node_modules ] || [ ! -d "$KEPT" ] || mv "$KEPT" node_modules
    printf '\nThe update did not finish and cannot be undone; the reason is above. To finish it, run the install line from README.md.\n'
  fi
  rm -rf "$KEPT" "$MARK"   # last: until here the next launch tries again
}

main() {  # a function, so bash has read all of it before git replaces this file
  if busy; then echo "Lokal is being updated in another window. Wait until that is done."; exit 1; fi
  undo; trap - INT TERM HUP
  [ "${1:-}" != --undo ] || exit 0
  echo "Getting the new version of Lokal..."
  GIT_TERMINAL_PROMPT=0 git fetch || { printf '\nNothing was changed. Lokal is still on version %s.\n' "$(version)"; exit 1; }
  (set -C; echo "$(git rev-parse HEAD) $$" >"$MARK") || exit 1   # set -C: fails if another window got here first
  trap undo EXIT; trap 'trap "" INT TERM HUP; exit 130' INT TERM HUP   # a second Ctrl-C must not skip the undo
  apart git merge --ff-only '@{u}' || exit 1
  if [ -d node_modules ] && ! git diff --quiet "$(cut -d' ' -f1 "$MARK")" HEAD -- package-lock.json; then mv node_modules "$KEPT"; fi
  scripts/start.sh --stop-model  # else the installer cannot test the model
  INSTALL_ANSWERS="" INSTALL_DIR="$ROOT" bash install.sh || exit 1  # empty: every question gets its default
  rm -f "$MARK"; trap - EXIT INT TERM HUP; rm -rf "$KEPT"
  read -r -p "Lokal is updated. Press Enter to open it. "
  exec scripts/launch
}
main "$@"
