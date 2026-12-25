#!/usr/bin/env bash
# Desktop launcher, run outside the sandbox: pick a project, Tor or open mode, performance or normal mode,
# start Tor and the model, then open OpenCode through scripts/agent.sh. START_TOR, START_PERF = y|n skip the prompts.
#   scripts/start.sh [projects/<name>]   START_DRYRUN=1 prints the agent.sh line instead of acting
#   scripts/start.sh --stop-model        stops the hidden model server (the launcher's M key)
#   scripts/start.sh --note-tor-chats <pid>  notes that chats saved to disk from now on are a Tor session's
#   scripts/start.sh --end-tor-chats     deletes those, unless a session is still open: stops the model, which saves its chats first
#   scripts/start.sh --lpm-restore       turns Low Power Mode back on where PERF_RESTORE_LPM_AC, _BATT = 1 (the launcher, once)
set -u
ROOT=$(cd "$(dirname "$0")/.." && pwd -P)
cd "$ROOT" || exit 1
TOR_CHECK="$ROOT/scripts/tor-check"

# The only processes this script may stop, matched on the program path at the start of the command
# (so an editor or grep naming these paths never matches). Kinds: ego, tor-browser, tor-agent, agent, model.
match_procs() {
  awk -v ego="/Applications/ego lite.app/Contents/MacOS/ego lite" \
      -v browser="$HOME/Library/Application Support/Lokal/browser/obscura-" -v filter="$ROOT/scripts/browser-filter.py 9224 tor " '
    { c = $0; sub(/^ *[0-9]+ +[0-9]+ /, "", c); cmd[$1] = c; par[$1] = $2 }
    END {
      for (p in cmd) {
        c = cmd[p]
        if (index(c, ego) == 1) print p, "ego"
        else if (index(c, browser) == 1 && index(c, " mcp --http --port 9222 ")) print p, "tor-browser"
        else if (c ~ /^[^ ]*\/[Pp]ython[0-9.]* -I / && index(c, filter)) print p, "tor-browser"
        else if (c ~ /^([^ ]*\/)?opencode --standalone/ && cmd[par[p]] ~ /agent\.sh( .*)? --tor( |$)/) print p, "tor-agent"
        else if (c ~ /^([^ ]*\/)?opencode --standalone/ && (par[p] == 1 || cmd[par[p]] ~ /agent\.sh( |$)/)) print p, "agent"  # 1: its agent.sh was killed
        else if (c ~ /^([^ ]*\/)?llama-server / && index(c, "--alias qwen4-heretic")) print p, "model"
      }
    }'
}

# What performance mode may stop, apps and background LaunchAgents: reads labels on stdin, prints all but those matching the keep list
# (VPN, password managers, security/MDM, sync and backup, Apple's own), case-insensitive substrings.
agents_filter() {
  grep -v -i -E '^(sh\.brew|homebrew\.mxcl)\.' |  # brew services are handled (and Tor kept) by the services step
  grep -v -i -F \
    -e apple -e vpn -e 1password -e bitwarden -e dashlane -e lastpass -e keeper -e paloalto -e globalprotect -e cisco \
    -e anyconnect -e crowdstrike -e sentinel -e jamf -e intune -e kandji -e mosyle -e microsoft.autoupdate -e dropbox \
    -e google.drivefs -e onedrive -e backblaze -e icloud -e timemachine \
    -e backup -e sync -e defender -e wdav -e malwarebytes -e sophos -e eset -e littlesnitch -e lulu -e forti -e zscaler \
    -e netskope -e tailscale -e wireguard -e okta -e duo -e jumpcloud -e munki -e arq -e bombich -e enpass -e nordpass \
    -e keepass | grep .
}

# Reads `pmset -g custom` on stdin, prints "<AC> <battery>" lowpowermode values (0 when absent).
lpm_parse() {
  awk '/^Battery Power:/ { s = "b" } /^AC Power:/ { s = "a" } /^ *lowpowermode/ && s { v[s] = $2 }
       END { print v["a"] + 0, v["b"] + 0 }'
}
[ "${1:-}" = --lpm-parse ] && { lpm_parse; exit 0; }

# Turns Low Power Mode back on for the power sources that had it, or says how.
lpm_restore() {
  [ "${PERF_RESTORE_LPM_AC:-0}" = 1 ] && { sudo -p "Mac password, to turn Low Power Mode back on: " pmset -c lowpowermode 1 2>/dev/null || LPM_WARN=1; }
  [ "${PERF_RESTORE_LPM_BATT:-0}" = 1 ] && { sudo -p "Mac password, to turn Low Power Mode back on: " pmset -b lowpowermode 1 2>/dev/null || LPM_WARN=1; }
  [ -z "${LPM_WARN:-}" ] || echo "Turn Low Power Mode back on in System Settings." >&2
}
[ "${1:-}" = --lpm-restore ] && { lpm_restore; exit 0; }
pids() { ps -axo pid=,ppid=,command= | match_procs | awk -v k="$1" '$2 == k { print $1 }'; }
gone() { for _ in $(seq 1 "$2"); do [ -z "$(pids "$1")" ] && return 0; sleep 1; done; return 1; }
# 30 s: at its stop the server saves its chats to disk. Only the servers of now: another window may start a new one meanwhile.
stop_model() {
  local s p; p=$(pids model); [ -n "$p" ] || return 0
  for s in TERM KILL; do
    kill -$s $p 2>/dev/null
    for _ in $(seq 1 30); do pids model | grep -qxF "$p" || return 0; sleep 1; done
  done
  return 1
}
holder() { lsof -nP -iTCP:"$1" -sTCP:LISTEN 2>/dev/null | awk 'NR == 2 { print $1 " (pid " $2 ")" }'; }
healthy() { [ -n "$(pids model)" ] && curl -s -m2 http://127.0.0.1:8080/health | grep -q '"ok"'; } # ours only: another server on :8080 must not pass
loading() { [ -n "$(pids model)" ] || return 1; local c; c=$(curl -s -m2 -o /dev/null -w "%{http_code}" http://127.0.0.1:8080/health); [ $? = 7 ] || [ "$c" = 503 ]; }  # 7: its port is not open yet
say() { printf '\033[32m✓\033[0m %s\n' "$*"; }
warn() { printf 'start: %s\n' "$*" >&2; }
die() { printf '\033[31m✗\033[0m start: %s\n' "$*" >&2; exit 1; }

# Chats of Tor sessions must not stay on disk (scripts/serve.sh keeps them there). The note tells from when on.
TOR_NOTE="$HOME/Library/Caches/Lokal/tor-session"
sessions() { pids agent; pids tor-agent; }
# Its session is opening, open or closing, in another window than this one or the agent.sh that called this.
note_in_use() {
  local p; p=$(cat "$TOR_NOTE" 2>/dev/null)
  [ -n "$p" ] && [ "$p" != $$ ] && [ "$p" != "$PPID" ] && ps -o command= -p "$p" 2>/dev/null | grep -qE '^([^ ]*/)?bash .*scripts/(start|agent)\.sh'
}
# A note that is still there keeps its time: the chats of its session are not deleted yet.
write_note() {
  mkdir -p "${TOR_NOTE%/*}" && [ ! -L "$TOR_NOTE" ] && [ ! -d "$TOR_NOTE" ] && echo "$1" >"$TOR_NOTE.new" &&
    { [ ! -e "$TOR_NOTE" ] || touch -r "$TOR_NOTE" "$TOR_NOTE.new"; } && mv -f "$TOR_NOTE.new" "$TOR_NOTE"
}
note_tor_chats() {
  scripts/serve.sh --has-disk-cache || return 0
  [ "$(cat "$TOR_NOTE" 2>/dev/null)" = "$1" ] || write_note "$1" ||
    die "could not write $TOR_NOTE, and without it the chats of this Tor session could stay on disk. Is the disk full?"
}
end_tor_chats() {
  [ -e "$TOR_NOTE" ] || [ -L "$TOR_NOTE" ] || return 0
  ! note_in_use || return 0
  # With another session open its end does this. The number goes from the note first, or that one could take this session for one
  # that still cleans up; then the second look, as it may have ended before the number went.
  # shortcut: a project whose OpenCode is not up yet (1 to 2 s) is not seen, and loses its model; count its agent.sh too when that happens in practice.
  [ -z "$(sessions)" ] || { write_note ""; [ -z "$(sessions)" ] || return 0; }
  # In ( ): what bash cannot print in a window that was closed would end up in the next $(...), here among the model's process numbers.
  [ -z "$(pids model)" ] || (say "stopping the model, to delete its copies of the Tor chats")
  stop_model || { warn "the model did not stop, so its copies of the Tor chats are still on disk"; return 1; }
  scripts/serve.sh --forget-tor-chats
}
case "${1:-}" in
  --stop-model) stop_model; end_tor_chats; exit 0 ;;   # what a session that crashed had the server save by this stop
  --note-tor-chats) note_tor_chats "$2"; exit ;;
  --end-tor-chats) end_tor_chats; exit ;;
esac
free_gb() { vm_stat | awk '/page size of/ { ps = $8 } /^Pages (free|inactive|speculative):/ { n += $NF } END { printf "%.1f", n * ps / 1073741824 }'; }

# 1. Pick: names only, nothing inside a project is read.
PROJ=${1:-}
if [ -z "$PROJ" ]; then
  list=$(find projects -mindepth 1 -maxdepth 1 -type d ! -name '.*' 2>/dev/null | sed 's|^projects/||' | sort)
  count=$(printf '%s' "$list" | grep -c .)
  if [ "$count" = 0 ]; then
    echo "No projects yet."
    while :; do  # same rule as the dashboard (scripts/dash/state.py valid_project_name)
      read -r -p "New project name (blank to cancel): " name || name=""
      [ -n "$name" ] || { echo "No project created."; exit 0; }
      if ! printf '%s' "$name" | grep -Eq '^[a-z0-9]+(-[a-z0-9]+)*$' || [ "${#name}" -gt 40 ]; then
        echo "Use lower-case letters, digits and single hyphens (max 40), like client-site" >&2
      elif [ "$name" = kit ] || [ -e "projects/$name" ] || find projects -mindepth 1 -maxdepth 1 -iname "$name" 2>/dev/null | grep -q .; then
        echo "$name is already taken" >&2
      else
        break
      fi
    done
    mkdir -p projects  # a fresh install has none
    scripts/new-project.sh "projects/$name"; rc=$?  # exit 1 = brain exists, first commit blocked: carry on, like the dashboard
    [ "$rc" = 0 ] || { [ "$rc" = 1 ] && [ -d "projects/$name" ] && [ ! -L "projects/$name" ]; } || die "could not create projects/$name"
    PROJ="projects/$name"
  else
    printf '%s\n' "$list" | awk '{ print NR ") " $0 }'
    read -r -p "Open which? " n
    case "$n" in ''|*[!0-9]*) echo "pick a project number: $n" >&2; exit 2 ;; esac
    n=$((10#$n))  # "01" is 1
    { [ "$n" -ge 1 ] && [ "$n" -le "$count" ]; } || { echo "pick a project number from 1 to $count" >&2; exit 2; }
    PROJ="projects/$(printf '%s\n' "$list" | sed -n "${n}p")"
  fi
fi

# 2. Tor or open mode. Default Open (owner, 21/12/2026); y turns Tor on.
TOR=0
if [ -z "${START_TOR:-}" ]; then read -r -p "Tor mode? [y/N] " t; else t=$START_TOR; fi
case "$t" in [yY]*) TOR=1 ;; esac

# 3. Performance or normal mode. Performance: the GPU may use all but 6 GB of RAM (default is about 2/3), every other
# app except the terminal running this, Finder, and VPN, password and security apps is asked to quit (apps still ask to save) and other Homebrew
# services stop. A reboot undoes the GPU limit; the services stay registered, so they come back at next login.
PERF=0
if [ -z "${START_PERF:-}" ]; then read -r -p "Performance mode? (quits other apps, more GPU memory) [y/N] " p; else p=$START_PERF; fi
case "$p" in [yY]*) PERF=1 ;; kept) export AGENT_PERF=1 ;; esac  # kept: the launcher has set it up already in this run
if [ "$PERF" = 1 ]; then
  MEM_MB=$(( $(sysctl -n hw.memsize) / 1048576 ))
  GPU_MB=$(( MEM_MB - 6144 )); [ "$GPU_MB" -gt $(( MEM_MB * 2 / 3 )) ] || GPU_MB=0  # under 18 GB the default (0) is higher
  # __CFBundleIdentifier names the app hosting this shell (iTerm, Claude...): quitting it would kill the launcher.
  keep="-e com.apple.Terminal -e com.apple.finder -e ${__CFBundleIdentifier:-com.apple.Terminal}"
  APPS=$(osascript -e 'tell application "System Events" to get bundle identifier of every process whose background only is false' 2>/dev/null |
    tr ',' '\n' | sed 's/^ *//' | agents_filter | grep -v -x -F $keep | grep .)
  AGENTS=$(for f in "$HOME"/Library/LaunchAgents/*.plist; do [ -f "$f" ] && defaults read "$f" Label 2>/dev/null; done | agents_filter)
  read -r LPM_AC LPM_BATT <<<"$(pmset -g custom 2>/dev/null | lpm_parse)"
  LPM=0; [ "${LPM_AC:-0}" = 1 ] || [ "${LPM_BATT:-0}" = 1 ] && LPM=1
  SVCS=$(brew services list 2>/dev/null | awk 'NR > 1 && $2 == "started" && $1 != "tor" { print $1 }')
fi

if [ -n "${START_DRYRUN:-}" ]; then
  echo "would run: scripts/agent.sh$([ "$TOR" = 1 ] && echo ' --tor')${PROJ:+ $PROJ}"
  # The launcher shows these names before it goes on. An app that gives no name shows as its id.
  [ "$PERF" = 1 ] && NAMES=$(for a in $APPS; do osascript -e 'on run argv' -e 'name of application id (item 1 of argv)' -e 'end run' "$a" 2>/dev/null || echo "$a"; done | paste -sd, - | sed 's/,/, /g')
  [ "$PERF" = 1 ] && printf 'would set GPU limit: %s MB\nwould quit: %s\nwould stop services: %s\nwould stop agents: %s\n' "$GPU_MB" "$NAMES" "$(echo $SVCS)" "$(echo $AGENTS)"
  [ "$PERF" = 1 ] && [ "${LPM:-}" = 1 ] && echo "would turn off Low Power Mode"
  exit 0
fi

if [ "$PERF" = 1 ]; then
  RAM_BEFORE=$(free_gb)
  for a in $APPS; do
    say "quitting $a"
    osascript -e 'on run argv' -e 'ignoring application responses' -e 'tell application id (item 1 of argv) to quit' -e 'end ignoring' -e 'end run' "$a" >/dev/null 2>&1
  done
  for s in $SVCS; do say "stopping service $s"; brew services kill "$s" >/dev/null 2>&1; done
  while IFS= read -r l; do
    [ -n "$l" ] || continue
    say "stopping agent $l"; launchctl bootout "gui/$UID/$l" >/dev/null 2>&1
  done <<<"$AGENTS"
  if [ "${LPM:-}" = 1 ]; then
    say "turning off Low Power Mode (sudo asks for your Mac password)"
    # Restore only the sources that had it (-a 1 would turn "only on battery" into "always"), also if this script dies below.
    # The launcher (LOKAL_UI) comes back between projects and does it itself, once.
    if ! sudo pmset -a lowpowermode 0; then warn "Low Power Mode unchanged"
    elif [ -z "${LOKAL_UI:-}" ]; then
      export PERF_RESTORE_LPM_AC=$LPM_AC PERF_RESTORE_LPM_BATT=$LPM_BATT
      trap 'lpm_restore' EXIT; trap 'exit 130' INT TERM
    fi
  fi
  if [ "$(sysctl -n iogpu.wired_limit_mb)" != "$GPU_MB" ]; then
    say "raising the GPU memory limit to $GPU_MB MB (sudo asks for your Mac password)"
    # A model loaded under the old limit keeps it, so restart the model below.
    sudo sysctl iogpu.wired_limit_mb="$GPU_MB" >/dev/null && RESTART_MODEL=1 || warn "GPU limit unchanged; going on without it"
  fi
  sleep 2; say "free RAM: $RAM_BEFORE GB → $(free_gb) GB"
  export AGENT_PERF=1
fi

if [ "$TOR" = 1 ]; then
  # ego lite is not routed through Tor; agent.sh refuses while it runs.
  if [ -n "$(pids ego)" ]; then
    say "quitting ego lite (it is not routed through Tor)"
    osascript -e 'quit app "ego lite"' >/dev/null 2>&1
    gone ego 5 || { kill $(pids ego) 2>/dev/null; gone ego 5; } || die "ego lite would not quit"
  fi

  # One Tor session at a time (fixed browser port): close the earlier one, then the port must be free.
  old="$(pids tor-agent) $(pids tor-browser)"
  if [ -n "${old// /}" ]; then
    say "closing the earlier Tor session"
    # Its agent.sh stops leftovers, then this project's browser: wait for it too, or it stops the new session's browser.
    shells=$(for p in $(pids tor-agent); do ps -o ppid= -p "$p"; done)
    kill $old 2>/dev/null
    gone tor-agent 10 || kill -9 $(pids tor-agent) 2>/dev/null; gone tor-browser 10 || kill -9 $(pids tor-browser) 2>/dev/null
    for _ in $(seq 1 15); do kill -0 $shells 2>/dev/null || break; sleep 1; done
  fi
  for port in 9222 9224; do
    for _ in 1 2 3 4 5; do [ -z "$(holder $port)" ] && break; sleep 1; done
    h=$(holder $port); [ -z "$h" ] || die "port $port is held by $h, which this launcher does not manage; quit it, then retry"
  done

  # Tor: start the service if off; one restart if it does not connect in 30 s.
  tor_ready() { for _ in $(seq 1 30); do "$TOR_CHECK" status 2>/dev/null && return 0; sleep 1; done; return 1; }
  brew services list 2>/dev/null | awk '$1 == "tor" { print $2 }' | grep -qx started || { say "starting Tor"; brew services start tor >/dev/null; }
  if ! tor_ready; then
    say "Tor not connected after 30 s, restarting it"
    brew services restart tor >/dev/null
    tor_ready || { "$TOR_CHECK" status; die "Tor did not connect"; }
  fi
  say "Tor connected"
fi

# A Tor session that is closing in another window stops the model: wait for that, then end what an earlier one left.
if note_in_use && [ -z "$(sessions)" ]; then
  say "waiting for the Tor session that is opening or closing in another window"
  for _ in $(seq 1 60); do note_in_use && [ -z "$(sessions)" ] || break; sleep 1; done
fi
end_tor_chats
# Also for a Tor chat that goes on after Tor was turned off, as in agent.sh.
if { [ "$TOR" = 1 ] || { [ "${LOKAL_LIST:-}" = tor ] && [ "${LOKAL_SANDBOX:-}" != off ]; }; } && scripts/serve.sh --has-disk-cache; then
  # The stop saves the chats of before to disk, older than the note, so they stay. With a session open they may be deleted too.
  [ -n "$(sessions)" ] || [ -z "$(pids model)" ] || { say "restarting the model, to keep Tor chats apart from your others"; stop_model; }
  note_tor_chats $$   # agent.sh keeps this process number
fi

# 4. Model: reuse a healthy server; otherwise replace a stuck one and start it hidden, so there is no window to close by accident.
MODEL_LOG="$HOME/Library/Logs/Lokal/model.log"  # outside the kit, where the sandboxed agents can neither read nor write it
if [ -z "${RESTART_MODEL:-}" ] && loading; then   # another window, or this one before a Ctrl-C, has just started it
  say "the model is still loading"; for _ in $(seq 1 180); do loading || break; printf .; sleep 1; done; echo
fi
if [ -z "${RESTART_MODEL:-}" ] && healthy; then
  say "model already running"
else
  [ -z "$(pids model)" ] || { say "stopping the running model server"; stop_model; }
  h=$(holder 8080); [ -z "$h" ] || die "port 8080 is held by $h, which this launcher does not manage; quit it, then retry"
  # The model is not part of the kit: after an update or a download that broke off it may be missing. The installer resumes.
  if ! scripts/serve.sh --check; then
    read -r -p "Download it now? About 31 GB. If it stops, open Lokal again to go on. [Y/n] " a || a=n
    case "$a" in [nN]*) die "Lokal cannot start without the model" ;; esac
    INSTALL_DIR="$ROOT" bash install.sh || die "the download did not finish; open Lokal again to go on"
  fi
  say "starting the model (hidden)"
  mkdir -p "${MODEL_LOG%/*}"
  [ ! -s "$MODEL_LOG" ] || mv -f "$MODEL_LOG" "${MODEL_LOG%.log}.previous.log"  # says why the last one stopped
  # In its own session (macOS has no setsid command), so closing this window, Ctrl-C or quitting Terminal cannot stop it.
  perl -MPOSIX=setsid -e 'setsid; exec @ARGV' scripts/serve.sh </dev/null >"$MODEL_LOG" 2>&1 &
  for _ in $(seq 1 180); do healthy && break; kill -0 $! 2>/dev/null || break; printf .; sleep 1; done; echo  # fail fast if it died
  healthy || { tail -n 15 "$MODEL_LOG" >&2; die "model not ready (stopped, or not up in 180 s). The end of its log is above; all of it: $MODEL_LOG"; }
  say "model ready"
fi
if [ -e "$TOR_NOTE" ]; then echo "  It stops when you leave your last open project, and its copies of your Tor chats are deleted."
else echo "  It stays loaded when you close this window. To free its memory, open Lokal and press M."; fi

# 5. Open OpenCode in this window, Tor or open mode. agent.sh restores Low Power Mode from here on.
trap - EXIT INT TERM
if [ "$TOR" = 1 ]; then exec scripts/agent.sh --tor ${PROJ:+"$PROJ"}; else exec scripts/agent.sh ${PROJ:+"$PROJ"}; fi
