#!/usr/bin/env bash
# Serves Qwen4 Heretic v3 for OpenCode at http://127.0.0.1:8080/v1 (model id: qwen4-heretic).
# CTX, THINK (thinking budget) and MAXGEN (max tokens per reply) override defaults, e.g. CTX=196608 scripts/serve.sh.
# MTP (draft-mtp) measured on this M3 Pro: code 32.8 -> 48.7 tok/s, prose unchanged, prefill 421 -> 365 tok/s.
# Keep the default -ub: -ub 2048 with MTP crashed Metal; -ub 1024 and -ngl all gave no gain.
# No --mlock: it would pin the 11.5 GB engram that is meant to stay on SSD.
ROOT=$(cd "$(dirname "$0")/.." && pwd)
git -C "$ROOT" config core.hooksPath scripts/hooks  # re-arm the brain commit guard in any fresh copy
LOCAL_ENV="${LOCAL_ENV:-$ROOT/local.env}"
if [ -f "$LOCAL_ENV" ]; then  # parsed, never sourced: numbers only; a variable set on the command line wins
  for k in CTX THINK MAXGEN; do
    pat='[0-9][0-9]*'; [ "$k" = CTX ] && pat='[1-9][0-9]*'
    v=$(sed -n "s/^$k=\($pat\)\$/\1/p" "$LOCAL_ENV" | tail -1)
    [ -n "${!k:-}" ] || [ -z "$v" ] || export "$k=$v"
  done
fi
# This runs in a new Terminal window, which on a fresh Mac has no Homebrew on its PATH.
LOKAL_BREW=${LOKAL_BREW:-/opt/homebrew/bin/brew}
command -v llama-server >/dev/null || { [ -x "$LOKAL_BREW" ] && eval "$("$LOKAL_BREW" shellenv)"; }
exec llama-server --metrics \
  -m "$ROOT/models/qwen4-heretic-v3/Qwen4-35B-A3B-Uncensored-Heretic-v3-UD-IQ4_XS-00001-of-00002.gguf" \
  --alias qwen4-heretic --port 8080 -np 1 -c "${CTX:-262144}" -fa on --jinja \
  -ctk q8_0 -ctv q8_0 --cache-ram 0 \
  --load-mode mmap --lazy-mode on -ot per_layer_token_embd=CPU \
  --spec-type draft-mtp --prio 2 \
  --temp 1.0 --top-p 0.95 --top-k 20 --min-p 0.0 --presence-penalty 0.5 \
  --reasoning-budget "${THINK:-8192}" --reasoning-budget-message "Thinking budget reached. Act now." \
  -n "${MAXGEN:-24576}" "$@"  # extra flags pass through; loop backstops: ~4.5 min of thinking, ~13 min per reply at 30 tok/s
