#!/usr/bin/env bash
# Lokal installer.
# Runs as `curl -fsSL <raw url>/install.sh | bash`: bash reads this file from stdin, so prompts read /dev/tty,
# and the only top-level command is the final `main "$@"` (a cut-off download defines functions and runs nothing).
# Test knobs: INSTALL_DRYRUN=1, INSTALL_DIR, INSTALL_DESKTOP, INSTALL_TORRC, INSTALL_ARCH,
# INSTALL_MACOS, INSTALL_MEM_GB, INSTALL_FREE_GB, INSTALL_ANSWERS="redteam=n update=y".
set -euo pipefail
REPO=BananaStems/lokal
RAW=https://raw.githubusercontent.com/BananaStems/lokal/stable

MODEL_REPO=OS-Software/Swift-Qwen4-35B-A3B-Uncensored-Heretic-GGUF
MODEL_BASE=Swift-Qwen4-35B-A3B-Uncensored-Heretic-UD-IQ4_XS
MMPROJ=mmproj-Qwen4-35B-A3B-BF16.gguf   # lets the model read images

dry() { [ "${INSTALL_DRYRUN:-0}" = 1 ]; }
say() { printf '%s\n' "$*"; }
step() { printf '\nStep %s: %s\n' "$1" "$2"; }
already() { say "  already done${1:+: $1}"; }
die() { say "$*" >&2; exit 1; }

# run <cmd...>: run it, or in a dry run print "would <cmd>" with spaced arguments in double quotes.
run() {
  if dry; then
    printf '  would'
    for a in "$@"; do case $a in *[!A-Za-z0-9_./:@=,+*-]*|'') printf ' "%s"' "$a";; *) printf ' %s' "$a";; esac; done
    printf '\n'
  else "$@"; fi
}

# ask <key> <question> <default y|n>: 0 for yes. Answers come from INSTALL_ANSWERS, else /dev/tty, else the default.
ask() {
  local key=$1 q=$2 def=$3 a="" hint="y/N"
  [ "$def" = y ] && hint="Y/n"
  if [ "${INSTALL_ANSWERS+set}" = set ]; then
    a=$(printf '%s\n' "$INSTALL_ANSWERS" | tr ' ' '\n' | sed -n "s/^$key=//p" | head -1)
  elif (exec </dev/tty) 2>/dev/null; then
    printf '%s [%s] ' "$q" "$hint" >/dev/tty; read -r a </dev/tty || a=""
  fi
  a=${a:-$def}
  say "  $q [$hint] -> $a"
  case $a in [yY]*) return 0;; *) return 1;; esac
}

free_gb() {
  local d=$INSTALL_DIR
  if [ -n "${INSTALL_FREE_GB:-}" ]; then echo "$INSTALL_FREE_GB"; return 0; fi
  while [ ! -d "$d" ]; do d=$(dirname "$d"); done
  df -k "$d" | awk 'NR==2 {print int($4 / 1048576)}'
}

check_hw() {
  local arch=${INSTALL_ARCH:-} os mem free have disk
  if [ -z "$arch" ]; then   # hw.optional.arm64 is 1 on Apple Silicon even in a Rosetta Terminal, where uname -m says x86_64
    if [ "$(sysctl -n hw.optional.arm64 2>/dev/null || true)" = 1 ]; then arch=arm64; else arch=$(uname -m); fi
  fi
  os=${INSTALL_MACOS:-$(sw_vers -productVersion 2>/dev/null || echo 0)}
  mem=${INSTALL_MEM_GB:-$(( $(sysctl -n hw.memsize) / 1073741824 ))}
  [ "$arch" = arm64 ] || { say "Lokal needs an Apple Silicon Mac (M1 or later). This Mac reports $arch." >&2; return 1; }
  [ "${os%%.*}" -ge 13 ] 2>/dev/null || { say "Lokal needs macOS 13 or later. This Mac has $os." >&2; return 1; }
  [ "$mem" -ge 32 ] || { say "Lokal needs 32 GB of memory or more. This Mac has $mem GB." >&2; return 1; }
  if model_present || [ -n "$(model_source)" ]; then disk="model already on this Mac, no download room needed"   # a finished or clonable copy needs no more room
  else
    free=$(free_gb); have=$({ du -sk "$(model_dir)" 2>/dev/null || true; } | awk '{ n = int($1 / 1048576) } END { print n + 0 }')   # a download that stopped goes on from there
    [ $((free + have)) -ge 40 ] || { say "Lokal needs 40 GB of free disk space. This Mac has $free GB free." >&2; old_model >&2; return 1; }
    disk="$free GB free"
  fi
  say "  ok: Apple Silicon, macOS $os, $mem GB memory, $disk"
}

# check_dir: INSTALL_DIR must be absent, empty, or a git clone of this release repo; anything else is left alone.
check_dir() {
  local url
  [ -d "$INSTALL_DIR" ] || return 0
  if [ -d "$INSTALL_DIR/.git" ]; then
    url=$(git -C "$INSTALL_DIR" remote get-url origin 2>/dev/null || true)
    case $url in *github.com[/:]"$REPO"|*github.com[/:]"$REPO".git) return 0;; esac
  elif [ -z "$(ls -A "$INSTALL_DIR")" ]; then return 0; fi
  say "\"$INSTALL_DIR\" is not a Lokal kit. Move it, or set INSTALL_DIR to another folder." >&2; return 1
}

# rejoin: the public history was written anew on 24/12/2026, so a pull no longer reaches older copies. One that holds exactly an older
# public version moves over here (--keep: never over a file changed by hand). Any other stays as it is, and the pull says why.
rejoin() {
  git -C "$INSTALL_DIR" fetch -q 2>/dev/null && ! git -C "$INSTALL_DIR" merge-base --is-ancestor HEAD '@{u}' || return 0
  case $(git -C "$INSTALL_DIR" log --format=%T '@{u}') in *"$(git -C "$INSTALL_DIR" rev-parse 'HEAD^{tree}')"*) git -C "$INSTALL_DIR" reset -q --keep '@{u}' ;; esac
}

model_dir() { printf '%s/models/qwen4-swift-heretic' "$INSTALL_DIR"; }  # the same path as MODEL in scripts/serve.sh
# old_model: kits installed before 23/12/2026 hold Heretic v3, which nothing uses any more.
old_model() { local d=$INSTALL_DIR/models/qwen4-heretic-v3; [ ! -d "$d" ] || say "  The old model is no longer used. Delete \"$d\" to free about 31 GB."; }
shards_in() { [ -s "$1/$MODEL_BASE-00001-of-00002.gguf" ] && [ -s "$1/$MODEL_BASE-00002-of-00002.gguf" ]; }
model_present() { shards_in "$(model_dir)"; }
# model_source: prints INSTALL_MODEL_FROM (a folder with the model already on this Mac), if both shards are there.
model_source() { if [ -n "${INSTALL_MODEL_FROM:-}" ] && shards_in "$INSTALL_MODEL_FROM"; then printf '%s' "$INSTALL_MODEL_FROM"; fi; }

# --- Homebrew helpers (all tolerate a missing brew, for dry runs on a fresh Mac) ---
formula_ver() { [ -x "${BREW:-}" ] || return 0; "$BREW" list --versions "$1" 2>/dev/null | awk '{print $NF; exit}' || true; }
latest_ver() { [ -x "${BREW:-}" ] || return 0; "$BREW" info --formula "$1" 2>/dev/null | sed -n '1s/^==> [^:]*: .*stable \([^ ,]*\).*/\1/p; 1s/^==> [^:]*: stable \([^ ,]*\).*/\1/p' || true; }
tested_ver() { printf '%s\n' "${TESTED_TXT:-}" | awk -v n="$1" '$1 == n {print $2; exit}'; }
is_tested() { printf '%s\n' "${TESTED_TXT:-}" | awk -v n="$1" -v v="$2" '$1 == n {for (i = 2; i <= NF; i++) if ($i == v) f = 1} END {exit !f}'; }
cmd_of() { case $1 in llama.cpp) echo llama-server;; *) echo "$1";; esac; }
newer() { [ "$1" != "$2" ] && [ "$(printf '%s\n%s\n' "$1" "$2" | sort -V | tail -n1)" = "$1" ]; }  # is $1 newer than $2

# Sets MISSING and OUTDATED. OpenCode and llama.cpp move past the tested version only when the installed one is older than it.
version_table() {
  local f inst lat tst note row
  MISSING=""; OUTDATED=""
  if [ -f "$INSTALL_DIR/scripts/tested-versions" ]; then TESTED_TXT=$(cat "$INSTALL_DIR/scripts/tested-versions")
  else TESTED_TXT=$(curl -fsS --max-time 10 "$RAW/scripts/tested-versions" 2>/dev/null) || TESTED_TXT=""; fi
  printf '  %-12s %-18s %-10s %-10s %s\n' Tool Installed Latest Tested Note
  for f in llama.cpp opencode tor node git hf; do   # node: for the AI's work in projects, and the sidebar's tests
    inst=$(formula_ver "$f"); lat=$(latest_ver "$f"); tst=$(tested_ver "$f"); note=""
    if [ -n "$inst" ]; then
      if [ -n "$lat" ] && [ "$inst" != "$lat" ]; then
        case $f in llama.cpp|opencode) if newer "$lat" "$tst" && ! newer "$tst" "$inst" && ! is_tested "$f" "$lat"; then note="newer than tested, left as is"; fi;; esac
        [ -n "$note" ] || { OUTDATED="$OUTDATED $f"; note="update available"; }
      fi
    # hf must be Homebrew's own (it bundles hf-xet), so an hf elsewhere on PATH does not count.
    elif [ "$f" != hf ] && command -v "$(cmd_of "$f")" >/dev/null 2>&1; then inst="(outside brew)"; note="installed outside Homebrew, left as is"
    else MISSING="$MISSING $f"; inst="-"; note="will install"; fi
    printf '  %-12s %-18s %-10s %-10s %s\n' "$f" "$inst" "${lat:--}" "${tst:--}" "$note"
  done
  row=$("$BREW" --version 2>/dev/null | awk 'NR==1 {print $2}' || true) || true
  printf '  %-12s %-18s %-10s %-10s %s\n' Homebrew "${row:--}" - - "updates itself"
  row=""; if xcode-select -p >/dev/null 2>&1 && [ -x /usr/bin/python3 ]; then row=$(/usr/bin/python3 --version 2>/dev/null | awk '{print $2}' || true); fi
  printf '  %-12s %-18s %-10s %-10s %s\n' Python "${row:--}" - - "shown only, never installed"
}

# torrc_missing <torrc>: the control-port lines from the kit that the file lacks.
torrc_missing() {
  local l lines; lines=$(bash "$INSTALL_DIR/scripts/tor-check" --print-torrc | grep -E '^[A-Z]') || return 1
  while IFS= read -r l; do
    if [ -f "$1" ] && grep -qxF "$l" "$1"; then continue; fi
    printf '%s\n' "$l"
  done <<<"$lines"
}
# torrc_add <torrc>: back up to torrc.bak-<DDMMYYYY>, then append only the missing lines. Sets TORRC_CHANGED=1 if it wrote.
torrc_add() {
  local f=$1 missing b l; TORRC_CHANGED=0
  missing=$(torrc_missing "$f") || die "Cannot read the Tor settings from the kit."
  [ -n "$missing" ] || return 0
  mkdir -p "$(dirname "$f")"
  while IFS= read -r l; do
    if [ -f "$f" ] && grep -q "^${l%% *}[[:space:]]" "$f"; then say "  warning: ${l%% *} is already set differently in \"$f\"; both lines are kept and the later one wins" >&2; fi
  done <<<"$missing"
  if [ -s "$f" ]; then
    b="$f.bak-$(date +%d%m%Y)"; [ ! -e "$b" ] || b="$b-$(date +%H%M%S)"   # a same-day second backup keeps the first
    cp "$f" "$b"
    [ -z "$(tail -c1 "$f")" ] || echo >> "$f"
  fi
  printf '%s\n' "$missing" >> "$f"; TORRC_CHANGED=1
}

# set_icon <png> <file>: gives the file that picture as its Finder icon. Cosmetic, so a failure is silent.
set_icon() {
  [ -f "$1" ] && ! dry || return 0
  osascript -l JavaScript -e 'function run(a) { ObjC.import("AppKit"); return $.NSWorkspace.sharedWorkspace.setIconForFileOptions($.NSImage.alloc.initWithContentsOfFile(a[0]), a[1], 0) }' "$1" "$2" >/dev/null 2>&1 || true
}

# write_command <kit> <desktop-dir>: Lokal.command, two lines, backing up what was there.
write_command() {
  local kit=$1 d=$2 f="$2/Lokal.command" want
  want=$(printf '#!/bin/bash\nexec %q' "$kit/scripts/launch")
  deskfail() { die "Allow Terminal to access the Desktop folder (System Settings > Privacy & Security > Files and Folders), then run the same line again."; }
  keep() { local b="$1.bak"; [ ! -e "$b" ] || b="$1.bak-$(date +%d%m%Y%H%M%S)"; run mv "$1" "$b" || deskfail; say "  old launcher kept as \"$b\""; }
  if [ -e "$f" ] && [ "$(cat "$f")" = "$want" ]; then
    if [ -x "$f" ]; then already "$f"; else run chmod +x "$f" || deskfail; fi
    set_icon "$kit/scripts/icon.png" "$f"
    return 0
  fi
  [ ! -e "$f" ] || keep "$f"
  if dry; then say "  would write \"$f\" (exec \"$kit/scripts/launch\")"
  else
    { mkdir -p "$d" && printf '%s\n' "$want" > "$f" && chmod +x "$f"; } 2>/dev/null || deskfail
    set_icon "$kit/scripts/icon.png" "$f"
    say "  wrote \"$f\""
  fi
}

# --- Task 12: optional extras, model self-test, finish ---

# cleanup: stop the self-test server we started (by pid) and remove our temp files, on every exit path.
ST_PID=""; ST_LOG=""; RT_TMP=""; RT_FAILED=""; SELFTEST_FAILED=0; SELFTEST_SKIPPED=""
st_stop() {
  local i
  [ -z "$ST_PID" ] && return 0
  kill "$ST_PID" 2>/dev/null || true
  for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25; do kill -0 "$ST_PID" 2>/dev/null || break; sleep 0.2; done
  if kill -0 "$ST_PID" 2>/dev/null; then kill -9 "$ST_PID" 2>/dev/null || true; fi   # that same pid only
  wait "$ST_PID" 2>/dev/null || true; ST_PID=""
}
cleanup() { st_stop; [ -z "$ST_LOG" ] || rm -f "$ST_LOG"; [ -z "$RT_TMP" ] || rm -rf "$RT_TMP"; }
set_traps() { trap cleanup EXIT; trap 'cleanup; exit 130' INT; trap 'cleanup; exit 143' TERM; }

# redteam_fail <message>: the extra is optional, so a failure warns, is listed in the summary, and the install carries on.
redteam_fail() { RT_FAILED=$1; say "  warning: red-team skills not installed: $1" >&2; }

# redteam_install: the pinned upstream commit (scripts/redteam/UPSTREAM: url, then 40-char SHA) fetched into a temp dir,
# only the names in skills.txt, flattened into skills/.
redteam_install() {
  local R=$INSTALL_DIR/scripts/redteam url sha n src got=0 miss="" names py=python3
  say "  Warning: these are offensive-security skills. Use them for authorised testing only."
  if [ ! -f "$R/UPSTREAM" ]; then say "  would fetch the red-team skills from the commit pinned in scripts/redteam/UPSTREAM"; return 0; fi
  url=$(sed -n 1p "$R/UPSTREAM"); sha=$(sed -n 2p "$R/UPSTREAM")
  names=$(grep -v '^$' "$R/skills.txt")
  if dry; then say "  would fetch the red-team skills from $url at pinned commit $sha, install $(printf '%s\n' "$names" | wc -l | tr -d ' ') skills into \"$INSTALL_DIR/skills\" and trim their descriptions"; return 0; fi
  printf '%s' "$sha" | grep -Eq '^[0-9a-f]{40}$' || { redteam_fail "scripts/redteam/UPSTREAM does not hold a full 40-character commit id."; return 0; }
  set_traps
  RT_TMP=$(mktemp -d "${TMPDIR:-/tmp}/lokal-redteam.XXXXXX")
  if ! python3 -c 'import yaml' 2>/dev/null; then   # a throwaway venv: Homebrew's python refuses pip --user (PEP 668)
    python3 -m venv "$RT_TMP/v" && "$RT_TMP/v/bin/pip" install -q pyyaml && py=$RT_TMP/v/bin/python || { redteam_fail "could not set up PyYAML. Check your connection and run the same line again."; return 0; }
  fi
  if ! { git init -q "$RT_TMP/up" && git -C "$RT_TMP/up" fetch -q --depth 1 "$url" "$sha" && git -C "$RT_TMP/up" checkout -q FETCH_HEAD; }; then
    if git ls-remote -q "$url" HEAD >/dev/null 2>&1; then redteam_fail "the pinned red-team version is no longer available upstream."
    else redteam_fail "could not reach the red-team repository. Check your connection and run the same line again."; fi
    return 0
  fi
  mkdir -p "$INSTALL_DIR/skills" "$RT_TMP/skills"   # trimmed in the temp folder, so the user's own skills are never touched
  for n in $names; do
    src=$(ls -d "$RT_TMP"/up/Skills/*/"$n" 2>/dev/null | head -1 || true)
    if [ -n "$src" ] && [ -f "$src/SKILL.md" ]; then
      cp -R "$src" "$RT_TMP/skills/$n"
      find "$RT_TMP/skills/$n" -type l -delete   # the sandbox refuses links
      got=$((got + 1))
    else miss="$miss $n"; fi
  done
  "$py" "$INSTALL_DIR/scripts/trim-skill-descriptions.py" "$RT_TMP/skills" --descriptions "$R/descriptions.tsv" || { redteam_fail "trimming the skill descriptions failed."; return 0; }
  for n in $(ls "$RT_TMP/skills"); do rm -rf "$INSTALL_DIR/skills/$n"; mv "$RT_TMP/skills/$n" "$INSTALL_DIR/skills/$n"; done
  say "  installed $got red-team skills. They load only in projects with pentest in the name, such as client-pentest."
  [ -z "$miss" ] || say "  not found upstream, skipped:$miss"
}

# selftest: serve.sh at the largest context that loads (262144 196608 131072 65536), one short prompt, tok/s.
# local.env gets CTX only below 262144. Stops only the server it started, tracked by pid; a server already on the port is left alone.
selftest() {
  local port=${INSTALL_PORT:-8080} serve=${INSTALL_SERVE:-$INSTALL_DIR/scripts/serve.sh} env=$INSTALL_DIR/local.env
  local c end res tps ok=0 extra=()
  if dry; then say "  the model self-test runs in a real install (about a minute)"; return 0; fi
  if (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then say "  Something is already listening on port $port; skipping the model self-test."; SELFTEST_SKIPPED=$port; return 0; fi
  [ "$port" = 8080 ] || extra=(--port "$port")
  ST_LOG=$(mktemp "${TMPDIR:-/tmp}/lokal-selftest.XXXXXX")
  set_traps
  for c in 262144 196608 131072 65536; do
    say "  trying context $c"
    CTX=$c "$serve" ${extra[@]+"${extra[@]}"} >"$ST_LOG" 2>&1 & ST_PID=$!
    end=$((SECONDS + ${INSTALL_HEALTH_SECS:-900}))
    while kill -0 "$ST_PID" 2>/dev/null && [ "$SECONDS" -lt "$end" ]; do
      if curl -fsS -m 3 "http://127.0.0.1:$port/health" >/dev/null 2>&1; then ok=1; break; fi
      sleep "${INSTALL_POLL_SECS:-2}"
    done
    if [ "$ok" = 1 ]; then
      res=$(curl -fsS -m 300 -H 'Content-Type: application/json' -d '{"model":"qwen4-heretic","messages":[{"role":"user","content":"Reply with the single word: ready"}],"max_tokens":32}' "http://127.0.0.1:$port/v1/chat/completions" 2>/dev/null) || ok=0
    fi
    st_stop
    [ "$ok" = 1 ] && break
  done
  if [ "$ok" = 0 ]; then
    SELFTEST_FAILED=1
    say "  the model could not start at any context size down to 65536. The end of the last attempt's log:" >&2
    tail -n 15 "$ST_LOG" | sed 's/^/    /' >&2
    return 0
  fi
  tps=$(printf '%s' "$res" | sed -n 's/.*"predicted_per_second":\([0-9.]*\).*/\1/p')
  say "  ok: the model answered at context $c${tps:+, $(awk -v t="$tps" 'BEGIN {printf "%.1f", t}') tok/s}"
  if [ "$c" -lt 262144 ]; then
    { grep -v '^CTX=' "$env" 2>/dev/null || true; echo "CTX=$c"; } > "$env.new" && mv "$env.new" "$env"
    say "  saved CTX=$c in \"$env\" (262144 did not fit in this Mac's memory)"
  elif [ -f "$env" ]; then
    { grep -v '^CTX=' "$env" || true; } > "$env.new"; mv "$env.new" "$env"
  fi
}

# sandbox_check: the isolation tests on the versions just installed; a failure stops the install.
sandbox_check() {
  if dry; then say "  the sandbox tests run in a real install (about a second)"; return 0; fi
  if [ ! -f "$INSTALL_DIR/tests/sandbox.test.sh" ]; then say "  sandbox tests not found in the kit, skipped"; return 0; fi
  bash "$INSTALL_DIR/tests/sandbox.test.sh" || die "The sandbox tests failed, so the agent's isolation is not proven on this Mac. Do not use Lokal yet. Run the same one-line install again, or report this."
}

main() {
  exec </dev/null   # every prompt reads /dev/tty; nothing below may eat the rest of a piped script
  INSTALL_DIR=${INSTALL_DIR:-$HOME/Lokal}
  case $INSTALL_DIR in "~"*) INSTALL_DIR=$HOME${INSTALL_DIR#"~"};; /*) ;; *) INSTALL_DIR=$PWD/$INSTALL_DIR;; esac
  INSTALL_DIR=${INSTALL_DIR%/}
  local DESKTOP=${INSTALL_DESKTOP:-$HOME/Desktop} REDTEAM=n UPD=n
  local BREW PREFIX HF TORRC M q m src
  if dry; then say "Lokal installer (dry run: nothing will change)"; else say "Lokal installer"; fi

  step 1 "Check this Mac"
  check_hw || exit 1
  check_dir || exit 1

  step 2 "Questions"
  if ask redteam "Install the red-team skills? (offensive security, authorised testing only)" n; then REDTEAM=y; fi
  # Task 12 (step 10) installs this extra from $REDTEAM.

  step 3 "Homebrew"
  BREW=${INSTALL_BREW:-}   # not the one on PATH: an Intel Homebrew from an old Mac refuses to install here
  if [ -z "$BREW" ] && [ -x /opt/homebrew/bin/brew ]; then BREW=/opt/homebrew/bin/brew; fi
  if [ -n "$BREW" ]; then already "$BREW"
  elif dry; then say "  would install Homebrew (asks for your password once)"
  else
    (exec </dev/tty) 2>/dev/null || die "Homebrew is not installed and its installer needs a terminal. Run this installer from Terminal."
    q=$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh) || die "Could not download the Homebrew installer."
    /bin/bash -c "$q" </dev/tty   # reads its prompts from the terminal, not from this script
    BREW=/opt/homebrew/bin/brew
  fi
  if [ -n "$BREW" ]; then eval "$("$BREW" shellenv)"; fi   # brew's bin on PATH for this run, fresh install or not
  if [ -n "$BREW" ]; then PREFIX=$("$BREW" --prefix); else PREFIX=/opt/homebrew; fi
  HF=$PREFIX/bin/hf   # Homebrew's own hf: another hf earlier on PATH may lack hf-xet

  step 4 "Check installed tools"
  version_table
  if [ -z "${MISSING}${OUTDATED}" ]; then already "everything is installed and current"
  else
    q=""; [ -z "$MISSING" ] || q="Install$MISSING"
    [ -z "$OUTDATED" ] || q="${q:+$q and }update$OUTDATED"
    if ask update "$q?" y; then
      [ -z "$MISSING" ] || run "$BREW" install $MISSING
      [ -z "$OUTDATED" ] || run "$BREW" upgrade $OUTDATED || say "  Homebrew could not update everything (the reason is above). Going on with what is installed."
    elif [ -n "$MISSING" ]; then die "Lokal cannot run without:$MISSING. Install them (brew install$MISSING) and run this installer again."
    else say "  updates skipped"; fi
  fi

  step 5 "Get the kit"
  if [ -d "$INSTALL_DIR/.git" ]; then
    if dry; then already "\"$INSTALL_DIR\" (a re-run pulls updates)"
    elif [ "$0" -ef "$INSTALL_DIR/install.sh" ]; then already "\"$INSTALL_DIR\""   # started by Lokal: a newer kit would not fit this script, and updates are asked for first
    else rejoin || true; git -C "$INSTALL_DIR" pull --ff-only || die "  Updates were NOT applied: git could not update the kit (the reason is above; check your connection and any changes you made inside \"$INSTALL_DIR\"). Lokal keeps working with the copy you have. Run the same line again to retry."; fi
  else run git clone -b stable "https://github.com/$REPO.git" "$INSTALL_DIR"; fi
  for q in work projects models; do   # the release ships none of these
    if [ -d "$INSTALL_DIR/$q" ]; then already "$q/"; else run mkdir -p "$INSTALL_DIR/$q"; fi
  done

  step 6 "Browser for the AI (about 71 MB)"
  if dry; then say "  would download Obscura, if this Mac lacks the version Lokal uses"
  else "$INSTALL_DIR/scripts/tor-browser" install || say "  Lokal works without it, but the AI cannot open web pages. Run the same line again to retry."; fi

  step 7 "Tor"
  TORRC=${INSTALL_TORRC:-$PREFIX/etc/tor/torrc}
  TORRC_CHANGED=0
  if [ ! -f "$INSTALL_DIR/scripts/tor-check" ]; then say "  would add the kit's Tor settings to \"$TORRC\" (after backing it up)"
  else
    m=$(torrc_missing "$TORRC") || die "Cannot read the Tor settings from the kit."
    if [ -z "$m" ]; then already "\"$TORRC\""
    elif dry; then say "  would back up \"$TORRC\" and append: $(printf '%s' "$m" | tr '\n' ';')"
    else torrc_add "$TORRC"; say "  updated \"$TORRC\""; fi
  fi
  # Open mode is the default and needs no Tor, so Tor is never started here. A running service picks up a changed torrc
  # by restart; otherwise start.sh starts Tor the first time someone chooses Tor mode.
  if [ "$("${BREW:-/nonexistent}" services list 2>/dev/null | awk '$1 == "tor" {print $2}')" = started ]; then
    if [ "$TORRC_CHANGED" = 1 ]; then run "$BREW" services restart tor; else already "tor service running"; fi
  else say "  Tor stays off until you pick Tor mode in Lokal (it starts then)"; fi

  step 8 "Model (about 31 GB, resumable: run the installer again if it stops)"
  M=$(model_dir)
  if model_present; then already "\"$M\""
  else
    src=$(model_source)
    if [ -n "$src" ]; then
      say "  copying the model already on this Mac: \"$src\" (instant APFS clone, no extra disk; the original is not touched)"
      if dry; then say "  would cp -c -R \"$src/.\" \"$M/\""
      elif mkdir -p "$M" && cp -c -R "$src/." "$M/"; then :
      else
        say "  could not clone it (another volume?); downloading instead."
        [ "$(free_gb)" -ge 40 ] || die "Lokal needs 40 GB of free disk space to download the model."
      fi
    fi
    local args=(download "$MODEL_REPO" --include "$MODEL_BASE-*" --local-dir "$M") h
    if [ -x "$HF" ]; then
      h=$("$HF" download --help 2>&1 || true)
      case $h in *--max-workers*) args+=(--max-workers 8);; esac
      h=$("$HF" env 2>&1 || true)
      case $h in *hf_xet*) ;; *) say "  note: this hf has no hf_xet, so the download will be slower.";; esac
    elif ! dry; then die "Homebrew's hf is missing at $HF."; fi
    run "$HF" "${args[@]}" || die "The model download stopped. Your progress is saved: run the same one-line install again to resume."
  fi
  if [ -s "$M/$MMPROJ" ]; then already "image reading"
  else run "$HF" download "$MODEL_REPO" "$MMPROJ" --local-dir "$M" || say "  image reading (0.9 GB) did not download; Lokal works without it. Run the same line again to retry."; fi

  old_model

  step 9 "Time Machine"
  if [ -d "$INSTALL_DIR/models" ] && tmutil isexcluded "$INSTALL_DIR/models" 2>/dev/null | grep -q "\[Excluded\]"; then already "models/ excluded"
  else run tmutil addexclusion "$INSTALL_DIR/models"; fi

  if [ "$REDTEAM" = y ]; then step 10 "Extras"; fi
  if [ "$REDTEAM" = y ]; then redteam_install; fi

  step 11 "Desktop launcher"
  write_command "$INSTALL_DIR" "$DESKTOP"

  step 12 "Model self-test"
  selftest
  step 13 "Sandbox tests"
  sandbox_check

  if dry; then say; say "dry run complete"; return 0; fi
  say
  if [ "$SELFTEST_FAILED" = 1 ]; then
    say "Lokal is installed but the model did not start. Check:"
    say "  - Memory: quit other big apps and try again (this Mac needs 32 GB or more)."
    say "  - Run the same one-line install again: it re-checks the model download."
    say "  - The llama.cpp version: run \"brew upgrade llama.cpp\", then run scripts/serve.sh to see the error."
  else
    say "Lokal is installed in \"$INSTALL_DIR\". Double-click Lokal on your Desktop, press n to create your first project."
    say "The first time you use Performance mode, macOS asks to let Terminal control other apps. Click OK."
  fi
  [ -z "$SELFTEST_SKIPPED" ] || say "The model self-test was skipped because port $SELFTEST_SKIPPED was busy. If that is Lokal's own model, open Lokal and press M to stop it, so the next start uses this version. If it is another program, quit it before you open Lokal."
  if [ -n "$RT_FAILED" ]; then
    case $RT_FAILED in *"no longer available"*) say "Red-team skills: failed ($RT_FAILED)";; *) say "Red-team skills: failed ($RT_FAILED) Run the same line again to retry.";; esac
  fi
  [ "$SELFTEST_FAILED" = 0 ] || return 1
  rm -f "$INSTALL_DIR/.git/lokal-update"   # an update that broke off is finished now: do not undo it
}
main "$@"
