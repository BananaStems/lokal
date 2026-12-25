#!/usr/bin/env bash
# Serves Swift Qwen4 Heretic for OpenCode at http://127.0.0.1:8080/v1 (model id: qwen4-heretic, the name saved chats use).
#   scripts/serve.sh --check   only says whether the model is on this Mac (exit 1 if not)
#   scripts/serve.sh --has-disk-cache     whether this llama.cpp can keep chats on disk (exit 1 if not)
#   scripts/serve.sh --forget-tor-chats   deletes what was saved there since the Tor session in NOTE began (exit 1 if it could not)
# CTX, THINK (thinking budget) and MAXGEN (max tokens per reply) override defaults, e.g. CTX=196608 scripts/serve.sh.
# MTP (draft-mtp) measured on this M3 Pro: code 32.8 -> 48.7 tok/s, prose unchanged, prefill 421 -> 365 tok/s.
# Keep the default -ub: -ub 2048 with MTP crashed Metal; -ub 1024 and -ngl all gave no gain.
# --cache-ram (MiB) keeps the main conversation while OpenCode's title request uses the one slot: turn 2 took 33.6 s without, 2.9 s with.
# ngram-mod drafts from text already in the conversation: file rewrites 60 -> 155 tok/s. p-min 0.6 drops weak drafts: prose 31 -> 35 tok/s.
# --cors-origins: by default the server answers any website open in a browser here, and /props shows the model's path (your user name).
# reasoning_effort xhigh: what Swift was trained at. Against high (the template's default) here: 7 of 8 problems against 6 and 7, about 10% slower.
# A request that names its own effort wins; OpenCode asks for low when it names a chat.
# No --mlock: it would pin the 11.5 GB engram that is meant to stay on SSD.
ROOT=$(cd "$(dirname "$0")/.." && pwd)
LOCAL_ENV="${LOCAL_ENV:-$ROOT/local.env}"
if [ -f "$LOCAL_ENV" ]; then  # parsed, never sourced: numbers only; a variable set on the command line wins
  for k in CTX THINK MAXGEN; do
    pat='[0-9][0-9]*'; [ "$k" = CTX ] && pat='[1-9][0-9]*'
    v=$(sed -n "s/^$k=\($pat\)\$/\1/p" "$LOCAL_ENV" | tail -1)
    [ -n "${!k:-}" ] || [ -z "$v" ] || export "$k=$v"
  done
fi
# Run by hand on a fresh Mac, the shell has no Homebrew on its PATH.
LOKAL_BREW=${LOKAL_BREW:-/opt/homebrew/bin/brew}
command -v llama-server >/dev/null || { [ -x "$LOKAL_BREW" ] && eval "$("$LOKAL_BREW" shellenv)"; }
# Long chats on disk, so that they reopen without being read again. Outside the kit, like the saved starts below.
# NOTE: the process number of a Tor session that has the server save chats; its file time is the session's start (scripts/start.sh).
CACHES="$HOME/Library/Caches/Lokal"; CHATS="$CACHES/chats"; NOTE="$CACHES/tor-session"
serving() { ps -axwwo command= | awk -v d="--cache-disk $CHATS/" '/^([^ ]*\/)?llama-server / && index($0, d) { f = 1 } END { exit !f }'; }
ours() { local f; for f in "$@"; do [ ! -L "$f" ] && [ -O "$f" ] || { echo "$f is a link or belongs to somebody else, so Lokal leaves it alone." >&2; return 1; }; done; }
# A folder in which nothing could be deleted later (forget_tor_chats) gets no chats either.
has_disk_cache() {
  local f; for f in "$CACHES" "$CHATS"; do [ ! -e "$f" ] && [ ! -L "$f" ] || ours "$f" || return 1; done
  llama-server --help 2>&1 | grep -q -e '--cache-disk '
}
# Follows no links; compares to the nanosecond.
# shortcut: a clock set back during a Tor session can make its first files look older than the note; when that happens, note the names that were there before instead.
tor_files() { find "$CHATS" -mindepth 2 -maxdepth 2 -type f -newer "$NOTE" "$@"; }
forget_tor_chats() {
  [ -e "$NOTE" ] || [ -L "$NOTE" ] || return 0
  local was left; ours "$CACHES" "$NOTE" || return 1
  was=$(stat -f %i "$NOTE")
  ! serving || { echo "The Tor chats on disk stay until the model has stopped: it could still write more." >&2; return 1; }
  if [ -e "$CHATS" ] || [ -L "$CHATS" ]; then
    ours "$CHATS" || return 1
    tor_files -delete
    left=$(tor_files) && [ -z "$left" ] || { [ -e "$NOTE" ] || return 0; echo "Chats of a Tor session could not be deleted from $CHATS. Lokal tries again at the next start." >&2; return 1; }
  fi
  [ "$(stat -f %i "$NOTE" 2>/dev/null)" != "$was" ] || rm -f "$NOTE"   # another window may have finished this, and a new session begun
}
case "${1:-}" in
  --has-disk-cache) serving || has_disk_cache 2>/dev/null; exit ;;   # serving: one started before llama.cpp was replaced
  --forget-tor-chats) forget_tor_chats; exit ;;
esac
MODEL="$ROOT/models/qwen4-swift-heretic/Swift-Qwen4-35B-A3B-Uncensored-Heretic-UD-IQ4_XS-00001-of-00002.gguf"
for f in "$MODEL" "${MODEL/00001-of/00002-of}"; do
  [ -s "$f" ] || { echo "The AI model is not on this Mac yet (missing: ${f##*/})." >&2; exit 1; }
done
[ "${1:-}" = --check ] && exit 0
MMPROJ="${MODEL%/*}/mmproj-Qwen4-35B-A3B-BF16.gguf"  # reads images; the model works without it
[ ! -f "$MMPROJ" ] || set -- --mmproj "$MMPROJ" "$@"
# Saved session starts (scripts/session-start), outside the kit so that sandboxed agents can neither read nor change them.
# One folder per model file, because a start read by another model gives wrong answers; the other folders are deleted.
# shortcut: keyed on MODEL, so a run with another -m must pass its own --slot-save-path too.
STARTS="$CACHES/starts"; KEY=$(stat -f %z-%m "$MODEL"); mkdir -p "$STARTS/$KEY"
find "$STARTS" -mindepth 1 -maxdepth 1 ! -name "$KEY" -exec rm -rf {} +
# A Tor session that never closed (a power cut) left its note. While its launcher or any OpenCode runs, the end of the last session
# deletes its chats: an OpenCode that outlived its agent.sh could still add to them.
ps -o command= -p "$(cat "$NOTE" 2>/dev/null)" 2>/dev/null | grep -qE '^([^ ]*/)?bash .*scripts/(start|agent)\.sh' ||
  ps -axo command= | grep -qE '^([^ ]*/)?opencode --standalone' || forget_tor_chats
# One folder per model and llama.cpp version, as the file format may change; the other folders are deleted.
CHAT_KEY="$KEY-$(llama-server --version 2>&1 | shasum | cut -c1-12)"
if has_disk_cache && (umask 077; mkdir -p "$CHATS/$CHAT_KEY") && ours "$CACHES" "$CHATS" "$CHATS/$CHAT_KEY" && chmod 700 "$CHATS" "$CHATS/$CHAT_KEY"; then
  find "$CHATS" -mindepth 1 -maxdepth 1 ! -name "$CHAT_KEY" -exec rm -rf {} +
  # What the chats take already counts as free: they are part of the 20 GB.
  if [ $(($(df -k "$CHATS" | awk 'NR == 2 { print $4 }') + $(du -sk "$CHATS" | cut -f1))) -ge $((30 << 20)) ]; then
    set -- --cache-disk "$CHATS/$CHAT_KEY" --cache-disk-max-size 20480 "$@"
  else echo "Chats are not saved to disk: less than 30 GB is free, counting what the saved chats already take." >&2; fi
fi
exec llama-server --metrics -m "$MODEL" --slot-save-path "$STARTS/$KEY" \
  --alias qwen4-heretic --port 8080 --cors-origins localhost -np 1 -c "${CTX:-262144}" -fa on --jinja \
  -ctk q8_0 -ctv q8_0 --cache-ram 4096 \
  --load-mode mmap --lazy-mode on -ot per_layer_token_embd=CPU \
  --spec-type draft-mtp,ngram-mod --spec-draft-p-min 0.6 --prio 2 \
  --temp 1.0 --top-p 0.95 --top-k 20 --min-p 0.0 \
  --chat-template-kwargs '{"reasoning_effort":"xhigh"}' \
  --reasoning-budget "${THINK:-8192}" --reasoning-budget-message "Thinking budget reached. Act now." \
  -n "${MAXGEN:-24576}" "$@"  # extra flags pass through; loop backstops: ~4.5 min of thinking, ~13 min per reply at 30 tok/s
