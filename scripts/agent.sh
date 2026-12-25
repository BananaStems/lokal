#!/usr/bin/env bash
# Runs OpenCode in a macOS sandbox (scripts/agent.sb). Plain `opencode` is unsandboxed: always start with this.
#   scripts/agent.sh [opencode args]                  kit mode: works on this folder
#   scripts/agent.sh projects/<name> [opencode args]  project mode: that project only, with its own brain and sessions
#   scripts/agent.sh --tor [projects/<name>] [args]   Tor mode: all egress via Tor, web via the Tor browser, ego off
#   scripts/agent.sh --tor-fresh                       request a new Tor exit (new circuit), then exit
# LOKAL_SANDBOX=off (set by the launcher) opens a project without the sandbox; never with --tor.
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
  # Not ended half way either (the trap). It needs the model stopped, which can take 30 s.
  [ -n "${AGENT_DRYRUN:-}" ] || [ ! -e "$HOME/Library/Caches/Lokal/tor-session" ] || (trap '' HUP INT TERM; exec "$ROOT/scripts/start.sh" --end-tor-chats </dev/null) || LEFT=1
  "$ROOT/scripts/start.sh" --lpm-restore   # last: this may wait for a password, and the browsers must be gone by then
  [ "$LEFT" = 0 ] || exit 1   # the launcher shows the reason and does not switch
  return 0
}
trap on_exit EXIT

PROJECT=0; [[ "${1:-}" == projects/* || ( -d "${1:-}" && "$(cd "$1" && pwd -P)/" == "$ROOT/projects/"?* ) ]] && PROJECT=1
# Only this exact value turns the sandbox off: any other leaves it on.
OFF=0; [ "${LOKAL_SANDBOX:-}" != off ] || OFF=1
if [ "$OFF" = 1 ]; then
  [ "$TOR" = 0 ] || { echo "refusing: Tor mode needs the sandbox. Turn Tor off first." >&2; exit 1; }
  [ "$PROJECT" = 1 ] || { echo "refusing: only a project can be opened without the sandbox." >&2; exit 1; }
fi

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
    *) PROV="$PROV,\"providers\":{\"llamacpp\":{\"models\":{\"qwen4-heretic\":{\"limit\":{\"context\":$CTX}}}}}"
       # A smaller context has almost no room beside opencode.jsonc's buffer of 62,144. The sidebar has the same rule (lokal-status/tui.tsx).
       [ "$CTX" -ge 262144 ] || PROV="$PROV,\"compaction\":{\"buffer\":26000}" ;;
  esac
fi

unset NGROK_AUTHTOKEN   # one set in the user's own shell is not for the agent
unset LOKAL_ROUTE       # only a Tor session has a route
SEG=""; [ "$TOR" = 1 ] && SEG=/tor   # Tor sessions live under .sessions/tor so turning Tor off never resumes one (and vice versa)
case "${LOKAL_LIST:-}" in open) SEG="" ;; tor) SEG=/tor ;; esac   # after a switch the chat goes on in the list it began in
[ "$OFF" = 0 ] || SEG=""   # never without the sandbox: a Tor chat would be carried on with no protection
# The kit's path goes into JSON as it is.
quotable() { case "$ROOT" in *[\"\\]*) echo "refusing to start: the kit path contains a quote or backslash: $ROOT" >&2; exit 1 ;; esac; }
if [ "$PROJECT" = 1 ]; then
  "$ROOT/scripts/new-project.sh" "$1" || exit $?
  PROJ=$(cd "$1" && pwd -P); shift
  cd "$PROJ" || exit 1
  # Kit config and project rules; the project's own AGENTS.md/CLAUDE.md and ~/.claude/CLAUDE.md stay out; sessions stay in the project.
  export OPENCODE_CONFIG="$ROOT/opencode.jsonc" OPENCODE_DISABLE_PROJECT_CONFIG=1 \
    XDG_DATA_HOME="$PROJ/.sessions$SEG/data" XDG_STATE_HOME="$PROJ/.sessions$SEG/state" \
    XDG_CACHE_HOME="$PROJ/.sessions$SEG/cache" TMPDIR="$PROJ/.sessions$SEG/tmp" TMPPREFIX="$PROJ/.sessions$SEG/tmp/zsh"  # zsh here-documents ignore TMPDIR
  mkdir -p "$TMPDIR"
  # opencode.jsonc hides the security skills; this later rule shows them, in security projects only.
  PERMS=""   # one list: JSON keeps only the last of two equal keys
  case "${PROJ##*/}" in *pentest*)
    SEC=-pentest; PERMS='{"action":"skill","resource":"offensive-*","effect":"allow"}' ;;
  esac
  if [ "$OFF" = 1 ]; then
    quotable
    # Else OpenCode's file tools refuse what the shell can do.
    PERMS="$PERMS${PERMS:+,}"'{"action":"external_directory","resource":"*","effect":"allow"}'
    PROV="$PROV,\"instructions\":[\"$ROOT/scripts/no-sandbox.md\"]"
    SEC="$SEC-no-sandbox"   # the changed rules never get into the shared saved start
    PROV="$PROV,\"automations\":false"   # a planned one in the chat store would run its command by itself
    NEW="$PROJ/.sessions/off"; export XDG_DATA_HOME="$NEW/data" XDG_CACHE_HOME="$NEW/cache" TMPDIR="$NEW/tmp" TMPPREFIX="$NEW/tmp/zsh"   # made below
  fi
  [ -z "$PERMS" ] || PROV="$PROV,\"permissions\":[$PERMS]"
  export OPENCODE_CONFIG_CONTENT="{$PROV}"
  CFGDIR="$ROOT/scripts/project"; CFGDIR_TOR="$ROOT/scripts/project-tor"; SCRATCH="$TMPDIR"
  KITW=/nonexistent-kit PTMP=/private/tmp UTMP=$(cd "$(getconf DARWIN_USER_TEMP_DIR)/.." && pwd -P) OCHOME=$HOME
else
  CFGDIR="$ROOT/scripts/kit"; CFGDIR_TOR="$ROOT/scripts/kit-tor"; SCRATCH="$ROOT/.sessions$SEG/tmp"
  # Kit config by variable; folder discovery is off, so no .opencode/.agents/.claude folder above the kit is read.
  # With discovery off, OpenCode no longer walks up to the root AGENTS.md, so name it. One JSON object: later keys go in here.
  quotable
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
  # Tor gives each SOCKS user name a route of its own, apart from earlier sessions and from other programs that use Tor.
  export LOKAL_ROUTE="lokal-$(uuidgen | tr A-F a-f)"
  # Tools go to the session's filter, which signs in: a name in the address reaches websites (Python after a redirect) and git's password helper.
  PROXY="socks5h://127.0.0.1:9224"
  # curl, npm and others take these from the user's shell over the ones below.
  for v in $(compgen -e | grep -iE '^(npm_config_(proxy|https_proxy|noproxy)|(http|https|ftp|all|no)_proxy)$'); do unset "$v"; done
  export HTTPS_PROXY="$PROXY" HTTP_PROXY="$PROXY" ALL_PROXY="$PROXY" NO_PROXY="127.0.0.1,localhost"
  export OPENCODE_CONFIG_DIR="$CFGDIR_TOR"
  PROFILE="$ROOT/scripts/agent-tor.sb"; PROFILE_ARGS=(-D BASE="$ROOT/scripts/agent.sb")
else
  NET=open
  # Open mode browses with its own confined browser; agent.sb walls ego lite off (it runs scripts unsandboxed).
  export OPENCODE_CONFIG_DIR="$CFGDIR"               # its AGENTS.md stops the ~/.claude/CLAUDE.md fallback
fi

if [ -n "${AGENT_DRYRUN:-}" ]; then
  echo "NET=$NET"
  if [ "$OFF" = 1 ]; then echo SANDBOX=off; else echo SANDBOX=on; fi
  if [ "$TOR" = 1 ]; then echo BROWSER=tor; else echo BROWSER=open; fi
  echo "OPENCODE_CONFIG_DIR=$OPENCODE_CONFIG_DIR"
  echo "XDG_DATA_HOME=${XDG_DATA_HOME:-}"
  echo "PIP_CACHE_DIR=$PIP_CACHE_DIR"; echo "npm_config_cache=$npm_config_cache"; echo "GIT_CONFIG_GLOBAL=${GIT_CONFIG_GLOBAL:-}"
  echo "would run: env -u XDG_STATE_HOME -u XDG_DATA_HOME -u XDG_CACHE_HOME opencode service stop"
  echo "OPENCODE_DISABLE_PROJECT_CONFIG=${OPENCODE_DISABLE_PROJECT_CONFIG:-}"; echo "OPENCODE_CONFIG_CONTENT=${OPENCODE_CONFIG_CONTENT:-}"
  [ "$TOR" = 1 ] && { echo "ALL_PROXY=$ALL_PROXY"; echo "NO_PROXY=$NO_PROXY"; }
  exit 0
fi

# The agent could drive that browser and read the other session's pages, so do not start beside it.
no_other_browser() {
  local h; h=$(lsof -nP -t -iTCP:9223 -iTCP:9225 -sTCP:LISTEN 2>/dev/null | xargs); [ -n "$h" ] || return 0
  echo "refusing to start: another session's browser is running (pid $h). Close that session, or run: kill $h" >&2; exit 1
}

# A sandboxed session may have left something that would run here with the user's rights (git settings in the undo store, a sign-in
# that brings its own programs). So OpenCode gets new, empty folders, and of the project's old ones only the chats and their pictures.
if [ "$OFF" = 1 ]; then
  no() { echo "refusing to start without the sandbox: $1. Open the project with the sandbox, or make a new project." >&2; exit 1; }
  for d in "$PROJ/.sessions/data" "$PROJ/.sessions/state"; do   # OpenCode would write through a link; find also reports a folder it cannot look into
    { [ ! -e "$d" ] && [ ! -L "$d" ]; } || [ -z "$(find "$d" -type l 2>&1)" ] || no "there is a link or a closed folder in $d"
  done
  no_other_browser
  OLD="$PROJ/.sessions/data/opencode"
  # OpenCode keeps no such file; sqlite would act on it, and it can name another file to delete.
  [ ! -e "$OLD/opencode.db-journal" ] || no "the chat store was changed"
  if [ -e "$OLD/opencode.db" ]; then
    in_use() { echo "refusing to start: this project is open in another window. Close it first." >&2; exit 1; }
    # Another window could put back what is taken out below. lsof ends with 1 both for "nobody" and for an error, which it then prints.
    case "$(/usr/sbin/lsof -wt -- "$OLD/opencode.db" 2>&1; echo "=$?")" in =1) ;; *=0) in_use ;; *) no "lsof cannot check whether the project is open in another window" ;; esac
    # -bail ends at the first line with an error, so each statement has a line of its own; what a transaction did until then is undone.
    sql() { OUT=$(printf '%s\n' "PRAGMA trusted_schema = OFF;" "$@" | /usr/bin/sqlite3 -batch -bail -init /dev/null "$OLD/opencode.db" 2>&1) && return; case "$OUT" in *"database is locked"*) in_use ;; esac; return 1; }
    # trusted_schema: the sqlite3 of older macOS versions would run a program that a rule of the store names (CHECK with edit()).
    # rootpage 0: a virtual table, which can hide its rows from the clean-up.
    sql "SELECT count(*) FROM sqlite_master WHERE type NOT IN ('table', 'index') OR (type = 'table' AND rootpage = 0);" && [ "$OUT" = 0 ] || no "the chat store cannot be read or was changed"
    # Out goes only what brings in settings or programs from outside. Of kv stay the goals of the chats (the plugin opencode.goal) and the notes of
    # finished migrations: without those OpenCode imports old chats again, over the newer ones.
    # Planned tasks stay, paused and without the link to their last message: at its start OpenCode answers one that waits, "automations" off or not. /automation resumes them.
    # A chat's own permissions come after our refusals and would lift them. OpenCode writes them only for the helpers of a running script, and drops them itself when it imports old chats.
    # xinfo also lists generated columns, OR ABORT overrules a table that ignores what it refuses, REINDEX an index that was tampered with.
    # shortcut: the tables of OpenCode 2.5.1 and 2.6.7; look again when scripts/tested-versions changes
    sql "SELECT 'DELETE FROM ' || name || CASE lower(name) WHEN 'kv' THEN ' WHERE key NOT LIKE ''migration.%''
      AND key NOT LIKE ''plugin:006f00700065006e0063006f00640065002e0067006f0061006c:session:%''' ELSE '' END || ';' FROM sqlite_master
      WHERE type = 'table' AND lower(name) IN ('account', 'account_state', 'control_account', 'credential', 'env_secret', 'kv', 'workspace')
      UNION ALL SELECT 'UPDATE OR ABORT ' || m.name || ' SET ' || c.name || CASE lower(c.name) WHEN 'status' THEN ' = ''paused'' WHERE status = ''active'';' ELSE ' = NULL;' END
      FROM sqlite_master m, pragma_table_xinfo(m.name) c WHERE m.type = 'table' AND (lower(m.name), lower(c.name)) IN (VALUES ('automation', 'status'), ('automation', 'last_message_id'),
      ('schedule', 'status'), ('schedule', 'last_message_id'), ('session', 'permission'), ('session_v2', 'permission'));" && sql "BEGIN IMMEDIATE;" "REINDEX;" "$OUT" "COMMIT;" || no "the chat store cannot be cleaned"
  fi
  rm -rf "$PROJ/.sessions/off" && mkdir "$NEW" && mkdir -p "$NEW/data/opencode" "$NEW/cache" "$NEW/tmp" "$OLD/blobs" &&
    ln -s "$OLD/opencode.db" "$OLD/blobs" "$NEW/data/opencode/" || no "$NEW cannot be made"
fi

# The agent cannot create brain/ itself: the sandbox protects the folder.
if [ "$KITW" = "$ROOT" ]; then "$ROOT/scripts/init-brain.sh" "$ROOT/brain" || exit $?; fi

# Its tools run unsandboxed; nothing in here should be able to reach it. Without the project's XDG_* it finds the real
# service, and never reads a service.json the agent could have written.
env -u XDG_STATE_HOME -u XDG_DATA_HOME -u XDG_CACHE_HOME opencode service stop >/dev/null 2>&1

# start.sh has done this already. Here for a session opened by hand, and in case another window has taken the note away since.
if [ "$TOR" = 1 ] || [ -n "$SEG" ]; then "$ROOT/scripts/start.sh" --note-tor-chats $$ || exit 1; fi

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
  else no_other_browser; echo "Browser not started; this session has no web browser." >&2; fi
fi
export LOKAL_START="$(basename "$OPENCODE_CONFIG_DIR")$SEC.bin"   # the saved start of this mode: scripts/session-start
[ "${AGENT_PERF:-}" = 1 ] && { caffeinate -i -w $$ >/dev/null 2>&1 & }
MARK=lokal.session.$(uuidgen)
if [ "$OFF" = 1 ]; then
  # Restricts nothing real: the mark lets stop-leftovers find the session, and the skill folders stay closed because OpenCode would load them.
  # The sandbox checks resolved paths: with ~/.claude or ~/.agents a symlink, the rules on HOME miss the folder.
  sandbox-exec -D MARK="$MARK" -D HOME="$HOME" -D C="$(cd "$HOME/.claude/skills" 2>/dev/null && pwd -P || echo /nonexistent)" \
    -D A="$(cd "$HOME/.agents/skills" 2>/dev/null && pwd -P || echo /nonexistent)" -p '(version 1)(allow default)
    (deny mach-lookup (global-name (param "MARK")))
    (deny file-read* (subpath (string-append (param "HOME") "/.claude/skills")) (subpath (string-append (param "HOME") "/.agents/skills")) (subpath (param "C")) (subpath (param "A")))' \
    opencode --standalone "$@"
  exit
fi
LISTS="$PROJ/.sessions"; [ "$PROJECT" = 1 ] || LISTS="$ROOT/.sessions"   # agent.sb closes the list that this session does not use
if [ -n "$SEG" ]; then OTHER="$LISTS/data" OTHER2="$LISTS/state" OTHER3="$LISTS/cache" OTHER4="$LISTS/tmp"
else OTHER="$LISTS/tor" OTHER2=/nonexistent-other OTHER3=/nonexistent-other OTHER4=/nonexistent-other; fi
sandbox-exec -f "$PROFILE" "${PROFILE_ARGS[@]}" -D ROOT="$ROOT" -D UP="$("$ROOT/scripts/up-regex" "$ROOT")" -D HOME="$HOME" -D PROJ="$PROJ" -D KITW="$KITW" \
  -D PTMP="$PTMP" -D UTMP="$UTMP" -D OCHOME="$OCHOME" -D OTHER="$OTHER" -D OTHER2="$OTHER2" -D OTHER3="$OTHER3" -D OTHER4="$OTHER4" -D MARK="$MARK" opencode --standalone "$@"
