#!/usr/bin/env bash
# Usage: export-release.sh <target-dir> <owner>/<repo>   (SRC=<git repo> overrides the source; used by tests)
# Copies the tracked files to <target-dir> for the public repo. Does not push.
SRC=${SRC:-$(cd "$(dirname "$0")/.." && pwd -P)}
T=$1; REPO=$2
usage() { echo "usage: $0 <target-dir> <owner>/<repo>" >&2; exit 2; }
[ -n "$T" ] && [ -n "$REPO" ] || usage
[[ $REPO =~ ^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$ ]] || usage
[ -z "$(ls -A "$T" 2>/dev/null)" ] || { echo "target $T is not empty" >&2; exit 2; }
[[ "/$T/" != */../* ]] || { echo "target must not contain .." >&2; exit 2; }
# Resolve the target through its nearest existing ancestor, then refuse the repo or anywhere inside it.
p=$T; rest=
while [ ! -d "$p" ]; do rest=/$(basename "$p")$rest; p=$(dirname "$p"); done
T=$(cd "$p" && pwd -P)$rest
SRCR=$(cd "$SRC" && pwd -P)
case "$T/" in "$SRCR"/*) echo "target must be outside the repo" >&2; exit 2;; esac
[ -n "$T" ] && [ "$T" != / ] || exit 2
mkdir -p "$T" || exit 2

git -C "$SRC" ls-files -z | while IFS= read -r -d '' f; do
  case $f in brain/*|docs/*|work/*|projects/*|.superpowers/*|.claude/*|models/*|local.env) continue;; esac
  case $f in tests/sandbox.test.sh) ;; tests/*) continue;; esac  # the release proves isolation on the installer's Mac; the other tests need the owner's setup
  case $f in skills/*/*)
    n=${f#skills/}; n=${n%%/*}
    grep -qxF "$n" "$SRC/scripts/redteam/skills.txt" 2>/dev/null && continue;;
  esac
  mkdir -p "$T/$(dirname "$f")" && cp -pP "$SRC/$f" "$T/$f" || exit 1
done || exit 1

cat "$SRC/scripts/release/gitignore-extra" >> "$T/.gitignore"
for f in install.sh README.md; do
  [ -f "$T/$f" ] || continue
  if sed "s|@REPO@|$REPO|g" "$T/$f" > "$T/$f.tmp"; then mv "$T/$f.tmp" "$T/$f"; else rm -f "$T/$f.tmp"; echo "rewrite of $f failed" >&2; exit 1; fi
done

# The release is public: refuse anything carrying the exporter's home path, user name, git email or a project name.
# On a hit the copied tree is deleted ($T is non-empty and outside the repo here, and we created or required it empty).
email=$(git -C "$SRC" config user.email)
[ -n "$email" ] || echo "warning: git user.email is empty, email check skipped" >&2
user=${EXPORT_USER:-$(id -un)}
bad=
for v in "$HOME" "$user" "$email"; do
  [ -n "$v" ] || continue
  while IFS= read -r l; do bad=${l#$T/}; echo "private value found in: $bad" >&2; done < <(grep -rilaF -e "$v" "$T")
  # symlink targets and entry names are not covered by grep -r
  while IFS= read -r l; do
    if readlink "$l" | grep -qiF -e "$v"; then bad=${l#$T/}; echo "private value found in link: $bad" >&2; fi
  done < <(find "$T" -type l)
  case $v in /*) ;; *) while IFS= read -r l; do bad=${l#$T/}; echo "private value found in name: $bad" >&2; done < <(find "$T" -iname "*$v*");; esac
done
# The owner's project folder names (ls only, never contents) must not appear anywhere in the release, as whole words.
if [ -d "$SRC/projects" ]; then
  while IFS= read -r n; do
    [ -n "$n" ] || continue
    while IFS= read -r l; do bad=${l#$T/}; echo "project name found in: $bad" >&2; done < <(grep -rilaFw -e "$n" "$T")
  done < <(ls "$SRC/projects" 2>/dev/null)
fi
if [ -n "$bad" ]; then
  find "$T" -mindepth 1 -delete
  echo "export removed: $bad contains private data; do not publish" >&2
  exit 1
fi
echo "exported $(find "$T" -type f | wc -l | tr -d ' ') files to $T"
