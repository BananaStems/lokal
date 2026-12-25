#!/usr/bin/env bash
# Tor mode: can a program get an address fetched by a macOS process outside the sandbox (WebKit, background downloads)?
# Kept out of sandbox.test.sh, which the installer runs: this is slower and needs a network. Run: bash tests/webkit-leak.test.sh
ROOT=$(cd "$(dirname "$0")/.." && pwd -P)
IP=$(ipconfig getifaddr en0) || { echo "SKIP webkit_leak (no network address on en0)"; exit 0; }
command -v swiftc >/dev/null && xcode-select -p >/dev/null 2>&1 || { echo "SKIP webkit_leak (no swiftc)"; exit 0; }
T=$(mktemp -d) && [ -d "$T" ] && T=$(cd "$T" && pwd -P) || exit 1
NAME=lokal-leak-probe   # macOS names the folders it makes for the probe after it: one fixed name, so they cannot pile up
UT=$(getconf DARWIN_USER_TEMP_DIR) UC=$(getconf DARWIN_USER_CACHE_DIR)
# macOS may refuse to remove its com.apple.WebKit.*+$NAME folders; with the fixed name the next run reuses them.
cleanup() { rm -rf "$T" "$HOME/Library/"{WebKit,Caches,HTTPStorages,Caches/com.apple.nsurlsessiond/Downloads}"/$NAME" "$UT/$NAME" "$UC/$NAME" "$UT"/com.apple.WebKit.*+"$NAME" "$UC"/com.apple.WebKit.*+"$NAME" 2>/dev/null; }
fails=0 LSOCK=
unlisten() { [ -z "$LSOCK" ] || { kill "$LSOCK"; wait "$LSOCK"; } 2>/dev/null; LSOCK=; }
trap 'unlisten; cleanup' EXIT
swiftc "$ROOT/tests/webkit-leak.swift" -o "$T/$NAME" 2>"$T/swiftc.log" || { echo "FAIL webkit_leak_compile: $(head -3 "$T/swiftc.log")"; exit 1; }

# The Tor profile's "localhost" includes this Mac's own address, so here the sandboxed program gets no network at all:
# whatever still arrives at the listener was sent by a process outside the sandbox.
printf '(version 1)\n(import (param "TOR"))\n(deny network-outbound (remote ip "*:*"))\n' > "$T/no-net.sb"
sbt() { sandbox-exec -f "$T/no-net.sb" -D TOR="$ROOT/scripts/agent-tor.sb" -D BASE="$ROOT/scripts/agent.sb" -D ROOT="$ROOT" -D UP="$("$ROOT/scripts/up-regex" "$ROOT")" -D HOME="$HOME" -D PROJ=/nonexistent-project -D KITW="$ROOT" -D PTMP=/nonexistent-ptmp -D UTMP=/nonexistent-utmp -D OCHOME=/nonexistent-ochome -D OTHER=/nonexistent-other -D OTHER2=/nonexistent-other -D OTHER3=/nonexistent-other -D OTHER4=/nonexistent-other -D MARK="lokal.session.$(uuidgen)" "$@" </dev/null; }
# A new listener for every run, so a late retry from an earlier one is not counted.
listen() {
  unlisten
  : > "$T/port"; : > "$T/hits"
  python3 -I -c 'import socket,sys
s = socket.create_server((sys.argv[1], 0)); s.settimeout(60); print(s.getsockname()[1], flush=True)
while True:
    c = s.accept()[0]; print("hit", file=sys.stderr, flush=True); c.settimeout(2)
    try: c.recv(1000); c.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok")
    except OSError: pass
    c.close()' "$IP" > "$T/port" 2> "$T/hits" & LSOCK=$!
  for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$T/port" ] && break; sleep 0.3; done
  PORT=$(cat "$T/port")
}

listen; [ -n "$PORT" ] || { echo "SKIP webkit_leak (cannot listen on $IP)"; exit 0; }
sbt nc -z -w3 "$IP" "$PORT" >/dev/null 2>&1; sleep 0.5
if [ -s "$T/hits" ]; then echo "FAIL webkit_leak_check: the sandboxed program reached the listener itself, so this proves nothing"; exit 1; fi

# The nsurlsessiond rule alone also stops WebKit, so the first check cannot show that the WebKit rule is still there.
for kind in webkit background; do
  n=tor_webkit_no_leak; [ $kind = webkit ] || n=tor_background_download_no_leak
  listen; "$T/$NAME" $kind "http://$IP:$PORT/" >/dev/null 2>&1; sleep 0.5
  [ -s "$T/hits" ] || { echo "SKIP $n (the request does not arrive outside the sandbox either)"; continue; }
  listen; o=$(sbt "$T/$NAME" $kind "http://$IP:$PORT/" 2>/dev/null); sleep 2
  if [ -s "$T/hits" ]; then echo "FAIL $n: the request arrived"; fails=$((fails + 1))
  elif [ "$o" != ran ]; then echo "FAIL $n: the probe did not run to the end"; fails=$((fails + 1))
  else echo "PASS $n"; fi
done
[ "$fails" -eq 0 ]
