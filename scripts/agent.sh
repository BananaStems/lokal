#!/usr/bin/env bash
# Runs OpenCode in a macOS sandbox (scripts/agent.sb). Plain `opencode` is unsandboxed: always start with this.
#   scripts/agent.sh [opencode args]                  kit mode: works on this folder
#   scripts/agent.sh projects/<name> [opencode args]  project mode: that project only, with its own brain and sessions
#   scripts/agent.sh --tor [projects/<name>] [args]   Tor mode: all egress via Tor, web via the Tor browser, ego off
#   scripts/agent.sh --tor-fresh                       request a new Tor exit (new circuit), then exit
# E.g. scripts/agent.sh --tor projects/client-site run --auto "task"
ROOT=$(cd "$(dirname "$0")/.." && pwd -P)
cd "$ROOT" || exit 1
TOR_CHECK="${TOR_CHECK:-$ROOT/scripts/tor-check}"
TOR_BROWSER="${TOR_BROWSER:-$ROOT/scripts/tor-browser}"

# Strip --tor / --tor-fresh from anywhere in the args; the rest are opencode's.
TOR=0; FRESH=0; ARGS=()
for a in "$@"; do
  case "$a" in
    --tor) TOR=1 ;;
    --tor-fresh) FRESH=1 ;;
    *) ARGS+=("$a") ;;
  esac
done
set -- "${ARGS[@]}"

if [ "$FRESH" = 1 ]; then exec "$TOR_CHECK" newnym; fi

# One EXIT trap from here on, so every early exit below still restores Low Power Mode; each browser started later adds its stop.
STOP_TOR=0; STOP_OPEN=0; TITLE_PID=""; MARK=""; LEFT=0
on_exit() {
  [ -z "$TITLE_PID" ] || { kill "$TITLE_PID"; wait "$TITLE_PID"; } 2>/dev/null
  # Test servers, tunnels and the like: left running, they would go on in the old mode after a switch.
  # shortcut: a session ended by kill -9 skips this; when that happens in practice, save the mark in a file and stop it at the next start.
  # Its own streams: Python does not start on those of a window that was closed. The trap: neither that nor Ctrl-C ends it half way.
  local said; [ -z "$MARK" ] || said=$(trap '' HUP INT; exec "$ROOT/scripts/stop-leftovers" "$MARK" </dev/null 2>&1) || { LEFT=1; echo "$said" >&2; }
  [ "$STOP_TOR" = 1 ] && "$TOR_BROWSER" stop "$SCRATCH" >/dev/null 2>&1
  [ "$STOP_OPEN" = 1 ] && "$TOR_BROWSER" stop "$SCRATCH" --open >/dev/null 2>&1
  "$ROOT/scripts/start.sh" --lpm-restore   # last: this may wait for a password, and the browsers must be gone by then
  [ "$LEFT" = 0 ] || exit 1   # the launcher shows the reason and does not switch
  return 0
}
trap on_exit EXIT

# An ego browser service runs outside this sandbox, so it is not routed through Tor; refuse Tor mode while one is up.
ego_running() {
  if [ -n "${EGO_RUNNING:-}" ]; then [ "$EGO_RUNNING" = 1 ]; return; fi
  pgrep -f '^/Applications/ego lite.app/Contents/MacOS/ego lite' >/dev/null 2>&1  # program path only, as start.sh matches
}

# local.env CTX (the model's context size) goes into OPENCODE_CONFIG_CONTENT as a providers override; digits only.
LOCAL_ENV="${LOCAL_ENV:-$ROOT/local.env}"; SEC=""
# The browser's tools, on this mode's port (scripts/tor-browser).
PORT=9223; [ "$TOR" = 1 ] && PORT=9222
PROV="\"mcp\":{\"servers\":{\"obscura\":{\"type\":\"remote\",\"url\":\"http://127.0.0.1:$PORT/mcp\"}}}"
if [ -f "$LOCAL_ENV" ]; then
  CTX=$(grep -E '^CTX=' "$LOCAL_ENV" | tail -1); CTX=${CTX#CTX=}  # parsed, never sourced
  case "$CTX" in
    "") ;;
    0*|*[!0-9]*) echo "ignoring CTX in $LOCAL_ENV: it must be a number without leading zeros" >&2 ;;
    *) PROV="$PROV,\"providers\":{\"llamacpp\":{\"models\":{\"qwen4-heretic\":{\"limit\":{\"context\":$CTX}}}}}" ;;
  esac
fi

unset NGROK_AUTHTOKEN   # one set in the user's own shell is not for the agent
SEG=""; [ "$TOR" = 1 ] && SEG=/tor   # Tor sessions live under .sessions/tor so turning Tor off never resumes one (and vice versa)
case "${LOKAL_LIST:-}" in open) SEG="" ;; tor) SEG=/tor ;; esac   # after a switch the chat goes on in the list it began in
if [[ "${1:-}" == projects/* || ( -d "${1:-}" && "$(cd "$1" && pwd -P)/" == "$ROOT/projects/"?* ) ]]; then
  "$ROOT/scripts/new-project.sh" "$1" || exit $?
  PROJ=$(cd "$1" && pwd -P); shift
  cd "$PROJ" || exit 1
  # Kit config and project rules; the project's own AGENTS.md/CLAUDE.md and ~/.claude/CLAUDE.md stay out; sessions stay in the project.
  export OPENCODE_CONFIG="$ROOT/opencode.jsonc" OPENCODE_DISABLE_PROJECT_CONFIG=1 \
    XDG_DATA_HOME="$PROJ/.sessions$SEG/data" XDG_STATE_HOME="$PROJ/.sessions$SEG/state" \
    XDG_CACHE_HOME="$PROJ/.sessions$SEG/cache" TMPDIR="$PROJ/.sessions$SEG/tmp" TMPPREFIX="$PROJ/.sessions$SEG/tmp/zsh"  # zsh here-documents ignore TMPDIR
  mkdir -p "$TMPDIR"
  # opencode.jsonc hides the security skills; this later rule shows them, in security projects only.
  case "${PROJ##*/}" in *pentest*)
    SEC=-pentest; PROV="$PROV,\"permissions\":[{\"action\":\"skill\",\"resource\":\"offensive-*\",\"effect\":\"allow\"}]" ;;
  esac
  export OPENCODE_CONFIG_CONTENT="{$PROV}"
  # Saved with K in the launcher; LOKAL_NGROK=off (ngrok turned off in the chat) keeps it from the session. Never print it.
  NGROK_FILE="$HOME/Library/Application Support/Lokal/ngrok-token"
  if [ "${LOKAL_NGROK:-}" != off ] && [ -s "$NGROK_FILE" ]; then NGROK_AUTHTOKEN=$(cat "$NGROK_FILE") && export NGROK_AUTHTOKEN; fi
  [ "$TOR" = 0 ] || export LOKAL_NGROK_CONFIG="$ROOT/scripts/project-tor/ngrok.yml"   # sends ngrok through Tor
  CFGDIR="$ROOT/scripts/project"; CFGDIR_TOR="$ROOT/scripts/project-tor"; SCRATCH="$PROJ/.sessions$SEG/tmp"
  KITW=/nonexistent-kit PTMP=/private/tmp UTMP=$(cd "$(getconf DARWIN_USER_TEMP_DIR)/.." && pwd -P) OCHOME=$HOME
else
  CFGDIR="$ROOT/scripts/kit"; CFGDIR_TOR="$ROOT/scripts/kit-tor"; SCRATCH="$ROOT/.sessions$SEG/tmp"
  # Kit config by variable; folder discovery is off, so no .opencode/.agents/.claude folder above the kit is read.
  # With discovery off, OpenCode no longer walks up to the root AGENTS.md, so name it. One JSON object: later keys go in here.
  case "$ROOT" in *[\"\\]*) echo "refusing to start: the kit path contains a quote or backslash: $ROOT" >&2; exit 1 ;; esac
  CONTENT="{\"instructions\":[\"$ROOT/AGENTS.md\"],$PROV}"
  export OPENCODE_CONFIG="$ROOT/opencode.jsonc" OPENCODE_DISABLE_PROJECT_CONFIG=1 OPENCODE_CONFIG_CONTENT="$CONTENT" \
    XDG_DATA_HOME="$ROOT/.sessions$SEG/data" XDG_STATE_HOME="$ROOT/.sessions$SEG/state" XDG_CACHE_HOME="$ROOT/.sessions$SEG/cache"
  PROJ=/nonexistent-project KITW=$ROOT PTMP=/nonexistent-ptmp UTMP=/nonexistent-utmp OCHOME=/nonexistent-ochome
fi

PROFILE="$ROOT/scripts/agent.sb"; PROFILE_ARGS=()
export OPENCODE_DISABLE_MODELS_FETCH=1   # else every start contacts OpenCode's maker for a model list the kit never uses
export OPENCODE_DISABLE_AUTOUPDATE=1   # Homebrew updates it, through the installer; the sandbox would refuse anyway
export OPENCODE_CLI_CONFIG_CONTENT='{"plugins":["-opencode.sidebar.context","-opencode.sidebar.mcp","-opencode.sidebar.footer"]}'   # Lokal's sidebar shows the first two itself, and no project path
export PIP_CACHE_DIR="${SCRATCH%/tmp}/cache/pip" npm_config_cache="${SCRATCH%/tmp}/cache/npm"   # their own places in the home folder are closed
# git stops at every call when its settings include a file that the sandbox hides, so then it goes without them.
if grep -qsi '^[[:space:]]*\[include' "$HOME/.gitconfig" "$HOME/.config/git/config"; then export GIT_CONFIG_GLOBAL=/dev/null; fi
if [ "$TOR" = 1 ]; then
  NET=tor
  "$TOR_CHECK" status || exit 1                      # refuse if Tor is not bootstrapped (message from tor-check)
  if ego_running; then echo "refusing Tor mode: ego lite is running and is not routed through Tor. Quit ego lite, then retry." >&2; exit 1; fi
  export HTTPS_PROXY="socks5h://127.0.0.1:9050" HTTP_PROXY="socks5h://127.0.0.1:9050" ALL_PROXY="socks5h://127.0.0.1:9050" \
    NO_PROXY="127.0.0.1,localhost"
  export OPENCODE_CONFIG_DIR="$CFGDIR_TOR"
  PROFILE="$ROOT/scripts/agent-tor.sb"; PROFILE_ARGS=(-D BASE="$ROOT/scripts/agent.sb")
else
  NET=open
  # Open mode browses with its own confined browser; agent.sb walls ego lite off (it runs scripts unsandboxed).
  export OPENCODE_CONFIG_DIR="$CFGDIR"               # its AGENTS.md stops the ~/.claude/CLAUDE.md fallback
fi

if [ -n "${AGENT_DRYRUN:-}" ]; then
  echo "NET=$NET"
  if [ "$TOR" = 1 ]; then echo BROWSER=tor; else echo BROWSER=open; fi
  echo "OPENCODE_CONFIG_DIR=$OPENCODE_CONFIG_DIR"
  echo "XDG_DATA_HOME=${XDG_DATA_HOME:-}"
  if [ -z "${NGROK_AUTHTOKEN:-}" ]; then echo NGROK=off; elif [ "$TOR" = 1 ]; then echo NGROK=tor; else echo NGROK=on; fi
  echo "PIP_CACHE_DIR=$PIP_CACHE_DIR"; echo "npm_config_cache=$npm_config_cache"; echo "GIT_CONFIG_GLOBAL=${GIT_CONFIG_GLOBAL:-}"
  echo "would run: env -u XDG_STATE_HOME -u XDG_DATA_HOME -u XDG_CACHE_HOME opencode service stop"
  echo "OPENCODE_DISABLE_PROJECT_CONFIG=${OPENCODE_DISABLE_PROJECT_CONFIG:-}"; echo "OPENCODE_CONFIG_CONTENT=${OPENCODE_CONFIG_CONTENT:-}"
  [ "$TOR" = 1 ] && { echo "ALL_PROXY=$ALL_PROXY"; echo "NO_PROXY=$NO_PROXY"; }
  exit 0
fi

# The agent cannot create brain/ itself: the sandbox protects the folder.
if [ "$KITW" = "$ROOT" ]; then "$ROOT/scripts/init-brain.sh" "$ROOT/brain" || exit $?; fi

# Its tools run unsandboxed; nothing in here should be able to reach it. Without the project's XDG_* it finds the real
# service, and never reads a service.json the agent could have written.
env -u XDG_STATE_HOME -u XDG_DATA_HOME -u XDG_CACHE_HOME opencode service stop >/dev/null 2>&1

if [ "$TOR" = 1 ]; then
  mkdir -p "$SCRATCH"
  "$TOR_BROWSER" start "$SCRATCH" >/dev/null || exit 1
  STOP_TOR=1   # only after a successful start: a failed one may mean another session holds the port
  LABEL=kit; [ "$PROJ" = /nonexistent-project ] || LABEL=$(basename "$PROJ")
  # shortcut: the title is set every 30 s; if OpenCode overwrites it in between, use its status slot instead.
  [ -w /dev/tty ] && { while :; do kill -0 $$ 2>/dev/null || break; printf '\033]0;%s\007' "$("$ROOT/scripts/tor-title" "$LABEL")" >/dev/tty 2>/dev/null; sleep 30; done & TITLE_PID=$!; }
else
  mkdir -p "$SCRATCH"
  if "$TOR_BROWSER" start "$SCRATCH" --open >/dev/null; then STOP_OPEN=1
  elif h=$(lsof -nP -t -iTCP:9223 -iTCP:9225 -sTCP:LISTEN 2>/dev/null | xargs) && [ -n "$h" ]; then
    # The agent could drive that browser and read the other session's pages, so do not start beside it.
    echo "refusing to start: another session's browser is running (pid $h). Close that session, or run: kill $h" >&2; exit 1
  else echo "Browser not started; this session has no web browser." >&2; fi
fi
export LOKAL_START="$(basename "$OPENCODE_CONFIG_DIR")$SEC.bin"   # the saved start of this mode: scripts/session-start
[ "${AGENT_PERF:-}" = 1 ] && { caffeinate -i -w $$ >/dev/null 2>&1 & }
MARK=lokal.session.$(uuidgen)
sandbox-exec -f "$PROFILE" "${PROFILE_ARGS[@]}" -D ROOT="$ROOT" -D UP="$("$ROOT/scripts/up-regex" "$ROOT")" -D HOME="$HOME" -D PROJ="$PROJ" -D KITW="$KITW" \
  -D PTMP="$PTMP" -D UTMP="$UTMP" -D OCHOME="$OCHOME" -D MARK="$MARK" opencode --standalone "$@"
