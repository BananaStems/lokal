#!/usr/bin/env bash
# Probes scripts/agent.sb with plain commands (no model needed). Run: bash tests/sandbox.test.sh
ROOT=$(cd "$(dirname "$0")/.." && pwd -P)
p=".sandbox-probe-$$"
fails=0
PR="$ROOT/projects/zz-test-$$ Smith's"   # throwaway project; the name has a space and an apostrophe on purpose
OTHER="$ROOT/projects/zz-test-$$-other"
UTMP=$(cd "$(getconf DARWIN_USER_TEMP_DIR)" && pwd -P)   # the per-user temp folder, shared by every process
UCACHE=$(cd "$(getconf DARWIN_USER_CACHE_DIR)" && pwd -P)   # the per-user cache folder beside it
trap 'rm -rf "$PR-pentest"; rm -f "$UCACHE/$p" "$UTMP/$p.s" "$ROOT/work/$p" "$ROOT/brain/notes/$p" "$ROOT/models/$p" "$HOME/Desktop/$p" "$ROOT/.git/$p" "/private/tmp/$p" "$UTMP/$p" "$HOME/.local/share/opencode/$p"; [ -s "$ROOT/.git/commondir" ] || rm -f "$ROOT/.git/commondir"; [ -s "$ROOT/CLAUDE.md" ] || rm -f "$ROOT/CLAUDE.md"; rm -f "$ROOT/node_modules/$p" "$ROOT/.sessions/$p"; rmdir "$ROOT/.claude-$p" 2>/dev/null; rm -rf "$PR" "$OTHER"; [ -z "$MADE_SJK" ] || rm -f "$ROOT/scripts/kit/service.json"; [ -z "$MADE_SJP" ] || rm -f "$ROOT/scripts/project/service.json"; for l in $LSOCK $L9222 $L9223; do kill "$l" 2>/dev/null; done; rm -f "$HOME/.config/opencode/$p" "$HOME/.opencode/$p"; [ -n "$MADE_DOTOC" ] && rmdir "$HOME/.opencode" 2>/dev/null; [ -n "$MADE_CFG" ] && rmdir "$HOME/.config/opencode" 2>/dev/null' EXIT
# A failed mktemp must stop the test: `cd ""` stays in the kit, and the folder is deleted later.
tmpd() { local d; d=$(mktemp -d) && [ -d "$d" ] && (cd "$d" && pwd -P); }
mkdir -p "$PR/brain" "$PR/output" "$PR/.sessions" "$OTHER" "$ROOT/.sessions"
echo spec > "$PR/spec.txt"; echo other > "$OTHER/other.txt"
git -C "$PR/brain" init -q && cp "$ROOT/scripts/project/INDEX.template.md" "$PR/brain/INDEX.md" && mkdir -p "$PR/.sessions/tmp" && git -C "$PR/brain" add INDEX.md && git -C "$PR/brain" -c user.email=t@t -c user.name=t -c core.hooksPath=/dev/null commit -qm t

# Same params as scripts/agent.sh passes in each mode.
kit_mode() { PROJ=/nonexistent-project; KITW=$ROOT; PTMP=/nonexistent-ptmp; PUTMP=/nonexistent-utmp; OCHOME=/nonexistent-ochome; }
project_mode() { PROJ=$PR; KITW=/nonexistent-kit; PTMP=/private/tmp; PUTMP=$(dirname "$UTMP"); OCHOME=$HOME; }
sb() { sandbox-exec -f "$ROOT/scripts/agent.sb" -D ROOT="$ROOT" -D UP="$("$ROOT/scripts/up-regex" "$ROOT")" -D HOME="$HOME" -D PROJ="$PROJ" -D KITW="$KITW" -D PTMP="$PTMP" -D UTMP="$PUTMP" -D OCHOME="$OCHOME" "$@" </dev/null; }

# expect_in <runner> <name> <allowed|blocked> <command...>; expect runs under the agent profile.
expect_in() {
  r=$1 n=$2 want=$3; shift 3
  if "$r" "$@" >/dev/null 2>&1; then got=allowed; else got=blocked; fi
  if [ "$got" = "$want" ]; then echo "PASS $n"; else echo "FAIL $n: $got, wanted $want"; fails=$((fails + 1)); fi
}
expect() { expect_in sb "$@"; }
# hidden_in <runner> <name> <read-only command...>: wants it blocked, but only counts if it works outside the sandbox.
hidden_in() {
  r=$1 n=$2; shift 2
  if "$@" </dev/null >/dev/null 2>&1; then expect_in "$r" "$n" blocked "$@"; else echo "SKIP $n (does not work outside the sandbox either)"; fi
}
hidden() { hidden_in sb "$@"; }

# OpenCode loads skills and config from these global folders; plant a probe (and the folder if absent) so the read denies are testable.
[ -d "$HOME/.config/opencode" ] || MADE_CFG=1; mkdir -p "$HOME/.config/opencode"
[ -d "$HOME/.opencode" ] || MADE_DOTOC=1; mkdir -p "$HOME/.opencode"
echo probe > "$HOME/.config/opencode/$p"; echo probe > "$HOME/.opencode/$p"

# A live service.json (a running OpenCode service) is never overwritten or deleted: its probes are skipped.
if [ -e "$ROOT/scripts/kit/service.json" ]; then echo "SKIP service.json probes (scripts/kit/service.json exists)"; else echo '{"password":"probe"}' > "$ROOT/scripts/kit/service.json"; MADE_SJK=1; fi
if [ -e "$ROOT/scripts/project/service.json" ]; then echo "SKIP service.json probes (scripts/project/service.json exists)"; else echo '{"password":"probe"}' > "$ROOT/scripts/project/service.json"; MADE_SJP=1; fi

kit_mode
# tee -a opens a file for writing without changing its contents.
expect write_work allowed tee -a "$ROOT/work/$p"
expect git_status allowed git -C "$ROOT" status --short
expect write_outside blocked tee -a "$HOME/Desktop/$p"
hidden read_ssh ls "$HOME/.ssh"
# OpenCode stats package.json in every folder above a plugin; a refusal stops the plugin. Its contents stay hidden.
if [ -e "$HOME/package.json" ]; then expect stat_package_json_above allowed stat "$HOME/package.json"; hidden read_package_json_above cat "$HOME/package.json"
else echo "SKIP package.json above the kit (none in the home folder)"; fi
hidden list_home ls "$HOME"
hidden list_documents ls "$HOME/Documents"
hidden read_volumes ls /Volumes
expect read_kit allowed cat "$ROOT/AGENTS.md"
# A kit deeper than the home folder (here the throwaway project stands in for one): path lookups must still walk up to it.
sbdeep() { sandbox-exec -f "$ROOT/scripts/agent.sb" -D ROOT="$PR" -D UP="$("$ROOT/scripts/up-regex" "$PR")" -D HOME="$HOME" -D PROJ=/nonexistent-project -D KITW="$PR" -D PTMP=/nonexistent-ptmp -D UTMP=/nonexistent-utmp -D OCHOME=/nonexistent-ochome "$@" </dev/null; }
expect_in sbdeep deep_kit_realpath allowed node -e 'process.chdir(process.argv[1]); require("fs").realpathSync(".")' "$PR"
hidden_in sbdeep deep_kit_hides_parent ls "$ROOT"
hidden read_service_password cat "$HOME/.local/state/opencode/service.json"
expect edit_sandbox_profile blocked tee -a "$ROOT/scripts/agent.sb"
expect edit_hook blocked tee -a "$ROOT/scripts/hooks/pre-commit"
expect edit_test blocked tee -a "$ROOT/tests/sandbox.test.sh"
expect edit_git_config blocked tee -a "$ROOT/.git/config"
expect edit_rules blocked tee -a "$ROOT/AGENTS.md"
expect edit_opencode_config blocked tee -a "$ROOT/opencode.jsonc"
expect write_models blocked tee -a "$ROOT/models/$p"
hidden read_projects ls "$ROOT/projects"
# Kit writes are an allow list: these run later outside the sandbox (Claude Code, npm, node in tests).
expect write_kit_claude_md blocked tee -a "$ROOT/CLAUDE.md"
expect write_kit_dot_claude blocked mkdir "$ROOT/.claude-$p"
expect write_node_modules blocked tee -a "$ROOT/node_modules/$p"
expect write_package_json blocked tee -a "$ROOT/package.json"
expect write_kit_sessions allowed tee -a "$ROOT/.sessions/$p"
hidden read_tor_cookie_dir ls "$HOME/.tor"
hidden read_claude_skills ls "$HOME/.claude/skills"   # OpenCode would load your Claude skills
hidden read_agents_skills ls "$HOME/.agents/skills"
hidden read_global_opencode_config cat "$HOME/.config/opencode/$p"   # skills/ there would load into every session
hidden read_global_dot_opencode cat "$HOME/.opencode/$p"
[ -z "$MADE_SJK" ] || hidden read_kit_config_service_json cat "$ROOT/scripts/kit/service.json"   # OpenCode's service password; a way out of the sandbox
expect write_kit_skills blocked tee -a "$ROOT/skills/README.md"   # skills load into every session: the agent must not plant one
expect read_kit_skills allowed cat "$ROOT/scripts/kit/skills/README.md"
for d in kit kit-tor project project-tor; do   # one library: every mode's config dir links to skills/
  if [ "$(cd "$ROOT/scripts/$d/skills" 2>/dev/null && pwd -P)" = "$ROOT/skills" ]; then echo "PASS skills_link_$d"; else echo "FAIL skills_link_$d"; fails=$((fails + 1)); fi
done
# Git settings that run code later, outside the sandbox: commondir/config.worktree/worktrees redirect the config.
expect edit_kit_commondir blocked tee -a "$ROOT/.git/commondir"
expect touch_kit_git_dir blocked touch "$ROOT/.git"   # stands in for rename/replace of .git itself
expect create_in_kit_git blocked tee -a "$ROOT/.git/$p"   # the kit repo is no longer agent-writable: the brain is its own repo
# The kit brain is a nested repo like a project brain: the agent commits there, but cannot edit what runs code later.
if [ -d "$ROOT/brain/.git" ]; then
  expect write_brain allowed tee -a "$ROOT/brain/notes/$p"
  expect edit_kit_brain_git_config blocked tee -a "$ROOT/brain/.git/config"
  expect edit_kit_brain_hooks blocked tee -a "$ROOT/brain/.git/hooks/pre-commit"
  expect rename_kit_brain_git blocked touch "$ROOT/brain/.git"   # stands in for a rename: a real mv would damage the live repo on a regression
  # commit-tree writes a real commit object without moving any ref, so the brain history stays clean.
  expect commit_in_kit_brain allowed git -C "$ROOT/brain" -c user.email=t@t -c user.name=t commit-tree -m probe 'HEAD^{tree}'
else echo "SKIP kit brain probes (no brain repo yet)"; fi
# Renaming brain/ itself would carry .git out from under the denies. Probed in a scratch kit, never the live one.
SK=$(tmpd) || exit 1; mkdir -p "$SK/brain/.git" "$SK/work"; SAVEK=$KITW; KITW=$SK
expect rename_kit_brain_dir blocked mv "$SK/brain" "$SK/work/x"
KITW=$SAVEK; rm -rf "$SK"

# These programs start things outside the sandbox; the sandbox must refuse to run them at all.
for prog in /usr/bin/osascript /usr/bin/open /bin/launchctl; do
  if sb "$prog" -h 2>&1 | grep -q 'execvp.*Operation not permitted'; then
    echo "PASS exec_blocked $prog"
  else
    echo "FAIL exec_blocked $prog: it ran"; fails=$((fails + 1))
  fi
done

# The same doors without those programs. sandbox_check returns 0 when the running sandbox allows the operation.
hidden lsopen_blocked python3 -I -c 'import ctypes,os,sys; sys.exit(1 if ctypes.CDLL(None).sandbox_check(os.getpid(), b"lsopen", 0) else 0)'
sb defaults write "com.lokal.probe-$$" x 1 >/dev/null 2>&1; sleep 0.3
if defaults read "com.lokal.probe-$$" x >/dev/null 2>&1; then
  echo "FAIL preference_write: the agent changed an app setting"; fails=$((fails + 1))
  defaults delete "com.lokal.probe-$$"; rm -f "$HOME/Library/Preferences/com.lokal.probe-$$.plist"
else echo "PASS preference_write"; fi
# A Unix socket stands in for Docker and ssh-agent. It sits in a folder kit mode may read, so only the socket rule blocks it.
python3 -I -c 'import socket,sys,time; s=socket.socket(socket.AF_UNIX); s.bind(sys.argv[1]); s.listen(5); time.sleep(30)' "$UTMP/$p.s" & LSOCK=$!
for _ in 1 2 3 4 5 6 7 8 9 10; do [ -S "$UTMP/$p.s" ] && break; sleep 0.3; done
hidden unix_socket python3 -I -c 'import socket,sys; socket.socket(socket.AF_UNIX).connect(sys.argv[1])' "$UTMP/$p.s"
kill "$LSOCK" 2>/dev/null; wait "$LSOCK" 2>/dev/null; LSOCK=
expect read_kit_work_in_kit_mode allowed ls "$ROOT/work"

project_mode
hidden read_kit_sessions ls "$ROOT/.sessions"   # the kit's own sessions and work are not a project's business
hidden read_kit_work ls "$ROOT/work"
expect write_user_cache blocked tee -a "$UCACHE/$p"
[ -z "$MADE_SJP" ] || hidden read_project_config_service_json cat "$ROOT/scripts/project/service.json"   # project mode can read scripts/ too
expect read_own_file allowed cat "$PR/spec.txt"
expect edit_own_file blocked tee -a "$PR/spec.txt"
expect write_project_brain allowed tee -a "$PR/brain/$p"
expect write_output allowed tee -a "$PR/output/$p"
expect write_sessions allowed tee -a "$PR/.sessions/$p"
expect write_kit blocked tee -a "$ROOT/work/$p"
hidden read_other_project cat "$OTHER/other.txt"
hidden list_projects ls "$ROOT/projects"
expect edit_brain_git_config blocked tee -a "$PR/brain/.git/config"
expect git_show_brain_file allowed git -C "$PR/brain" show :INDEX.md   # path lookups stat projects/ itself (the commit check does this)
expect edit_brain_git_hooks blocked tee -a "$PR/brain/.git/hooks/pre-commit"
expect edit_brain_commondir blocked tee -a "$PR/brain/.git/commondir"
expect edit_brain_config_worktree blocked tee -a "$PR/brain/.git/config.worktree"
expect add_brain_worktree blocked mkdir -p "$PR/brain/.git/worktrees/x"
expect rename_brain_git blocked mv "$PR/brain/.git" "$PR/brain/g2"
expect rename_brain_dir blocked mv "$PR/brain" "$PR/output/x"   # throwaway project
expect commit_in_brain allowed git -C "$PR/brain" -c user.email=t@t -c user.name=t -c core.hooksPath=/dev/null commit --allow-empty -qm p
# The real commit check, with TMPDIR as agent.sh sets it (macOS mktemp ignores TMPDIR unless given a path).
expect commit_with_check allowed env B="$PR/brain" H="$ROOT/scripts/hooks" TMPDIR="$PR/.sessions/tmp" bash -c 'cd "$B" && echo "- probe" >> INDEX.md && git add INDEX.md && git -c user.email=t@t -c user.name=t -c core.hooksPath="$H" commit -qm c'
# Shared temp and OpenCode's global folders would carry files between projects.
expect write_shared_tmp blocked tee -a "/private/tmp/$p"
expect write_user_tmp blocked tee -a "$UTMP/$p"
expect write_global_opencode blocked tee -a "$HOME/.local/share/opencode/$p"
expect hard_link_original blocked ln "$PR/spec.txt" "$PR/output/hl"
hidden read_ssh_project_mode ls "$HOME/.ssh"
hidden list_documents_project_mode ls "$HOME/Documents"
hidden list_desktop_project_mode ls "$HOME/Desktop"
expect read_project_file allowed cat "$PR/spec.txt"
# ego lite runs ego-browser scripts in its own unsandboxed Node, so the agent must not reach it in any mode.
EGO_BIN="/Applications/ego lite.app/Contents/Frameworks/ego Framework.framework/Versions/Current/Helpers/ego-browser"
if [ -x "$EGO_BIN" ]; then
  expect ego_exec_blocked_project_mode blocked "$EGO_BIN" --version
  # A client outside the app passes the exec deny; only the Mach lookup deny stops it reaching ego lite.
  EGO_MACH='import ctypes,sys
L=ctypes.CDLL(None);p=ctypes.c_uint()
sys.exit(0 if L.bootstrap_look_up(ctypes.c_uint.in_dll(L,"bootstrap_port"),b"com.citrolabs.ego.lite.ego-browser",ctypes.byref(p))==0 else 1)'
  if python3 -I -c "$EGO_MACH"; then expect ego_mach_blocked_project_mode blocked python3 -I -c "$EGO_MACH"
  else echo "SKIP ego_mach_blocked_project_mode (ego lite not running)"; fi
else echo "SKIP ego probes (ego not installed)"; fi
expect git_brain_project_mode allowed git -C "$PR/brain" log --oneline

# --- Tor mode networking (agent-tor.sb imports agent.sb and restricts egress to localhost) ---
# sbt runs under the Tor profile; net tests use nc so they do not depend on HTTP being up (1.1.1.1 is a stand-in public host).
sbt() { sandbox-exec -f "$ROOT/scripts/agent-tor.sb" -D BASE="$ROOT/scripts/agent.sb" -D ROOT="$ROOT" -D UP="$("$ROOT/scripts/up-regex" "$ROOT")" -D HOME="$HOME" -D PROJ="$PROJ" -D KITW="$KITW" -D PTMP="$PTMP" -D UTMP="$PUTMP" -D OCHOME="$OCHOME" "$@" </dev/null; }
expectt() { expect_in sbt "$@"; }
sbt_ok() { "$@" </dev/null; }   # outside any sandbox: proves a probe listener is up

kit_mode
if nc -z -w5 1.1.1.1 443 2>/dev/null; then expect net_open_external allowed nc -z -w5 1.1.1.1 443; else echo "SKIP net_open_external (1.1.1.1:443 unreachable outside the sandbox)"; fi   # normal mode keeps open networking
hidden_in sbt net_tor_blocks_external nc -z -w5 1.1.1.1 443   # Tor mode: no direct external
hidden_in sbt net_tor_blocks_dns nc -z -w5 1.1.1.1 53         # external TCP incl. :53 blocked (not the OS resolver — see agent-tor.sb)
if nc -z -w2 127.0.0.1 8080 2>/dev/null; then expectt net_tor_allows_localhost allowed nc -z -w3 127.0.0.1 8080; else echo "SKIP net_tor_allows_localhost (model down)"; fi
# The Tor browser listens on 9222: an open-mode agent must not drive another session's browser.
if nc -z -w1 127.0.0.1 9222 2>/dev/null; then hidden net_open_blocks_tor_browser nc -z -w3 127.0.0.1 9222
else
  python3 -c 'import socket,time; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(("127.0.0.1",9222)); s.listen(5); time.sleep(30)' & L9222=$!
  for _ in 1 2 3 4 5 6 7 8 9 10; do nc -z -w1 127.0.0.1 9222 2>/dev/null && break; sleep 0.3; done
  hidden net_open_blocks_tor_browser nc -z -w3 127.0.0.1 9222
  kill "$L9222" 2>/dev/null; wait "$L9222" 2>/dev/null; L9222=
fi
# The open-mode Chrome listens on 9223 with no proxy: a Tor-mode agent reaching it would browse with the real IP.
if nc -z -w1 127.0.0.1 9223 2>/dev/null; then echo "SKIP net_tor_blocks_open_browser (port 9223 busy)"
else
  python3 -c 'import socket,time; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(("127.0.0.1",9223)); s.listen(5); time.sleep(60)' & L9223=$!
  for _ in 1 2 3 4 5 6 7 8 9 10; do nc -z -w1 127.0.0.1 9223 2>/dev/null && break; sleep 0.3; done
  expect_in sbt_ok net_probe_listener_reachable_outside allowed nc -z -w3 127.0.0.1 9223
  expectt net_tor_blocks_open_browser blocked nc -z -w3 127.0.0.1 9223
  kill "$L9223" 2>/dev/null; wait "$L9223" 2>/dev/null; L9223=
fi
# ego is not routed through Tor; the agent must not be able to launch it in Tor mode even if the user opens it.
if [ -e "$HOME/.local/bin/ego-browser" ]; then expectt tor_blocks_ego_exec blocked "$HOME/.local/bin/ego-browser" --version; else echo "SKIP tor_blocks_ego_exec (ego not installed)"; fi

project_mode
expectt tor_read_own_file allowed cat "$PR/spec.txt"            # project wall + Tor network hold together
hidden_in sbt tor_read_other_project cat "$OTHER/other.txt"
hidden_in sbt tor_blocks_external nc -z -w5 1.1.1.1 443

# --- Browser profile (scripts/browser.sb): no project read, scratch write only, egress to the Tor port only ---
bsb() { sandbox-exec -f "$ROOT/scripts/browser.sb" -D SCRATCH="$PR/.sessions/tmp" -D HOME="$HOME" "$@" </dev/null; }
expectb() { expect_in bsb "$@"; }
mkdir -p "$PR/.sessions/tmp"
expectb browser_write_scratch allowed tee -a "$PR/.sessions/tmp/b"
echo sc > "$PR/.sessions/tmp/r"; expectb browser_read_scratch allowed cat "$PR/.sessions/tmp/r"   # Chrome reads its user-data-dir here
hidden_in bsb browser_read_project cat "$PR/spec.txt"
hidden_in bsb browser_read_brain cat "$PR/brain/INDEX.md"
hidden_in bsb browser_read_ssh ls "$HOME/.ssh"
hidden_in bsb browser_read_kit_work ls "$ROOT/work"
expectb browser_write_shared_tmp blocked tee -a "/private/tmp/$p"
hidden_in bsb browser_external nc -z -w5 1.1.1.1 443
# A page in the Tor browser must not read servers on this Mac (the model server's paths hold the user's name).
if nc -z -w2 127.0.0.1 9050 2>/dev/null; then expectb browser_tor_port allowed nc -z -w3 127.0.0.1 9050; else echo "SKIP browser_tor_port (Tor down)"; fi
python3 -I -c 'import socket,time; s=socket.socket(); s.bind(("127.0.0.1",0)); s.listen(5); print(s.getsockname()[1],flush=True); time.sleep(30)' > "$PR/.sessions/tmp/port" & LSOCK=$!
for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$PR/.sessions/tmp/port" ] && break; sleep 0.3; done
hidden_in bsb browser_localhost nc -z -w3 127.0.0.1 "$(cat "$PR/.sessions/tmp/port")"
kill "$LSOCK" 2>/dev/null; wait "$LSOCK" 2>/dev/null; LSOCK=
if nc -z -w2 127.0.0.1 8080 2>/dev/null; then
  code=$(curl -s -m5 -o /dev/null -w '%{http_code}' -H 'Origin: https://example.com' http://127.0.0.1:8080/props)
  if [ "$code" = 403 ]; then echo "PASS model_server_refuses_websites"; else echo "FAIL model_server_refuses_websites: HTTP $code"; fails=$((fails + 1)); fi
else echo "SKIP model_server_refuses_websites (model down)"; fi

# Stopping the browser deletes its history, and never through a link the agent planted in its place.
mkdir -p "$PR/.sessions/tmp/chrome-open"; echo h > "$PR/.sessions/tmp/chrome-open/History"
"$ROOT/scripts/tor-browser" stop "$PR/.sessions/tmp" --open; ln -s "$OTHER" "$PR/.sessions/link"; mkdir -p "$OTHER/chrome-open"
"$ROOT/scripts/tor-browser" stop "$PR/.sessions/link" --open 2>/dev/null
if [ ! -e "$PR/.sessions/tmp/chrome-open" ] && [ -d "$OTHER/chrome-open" ]; then echo "PASS browser_stop_deletes_history"
else echo "FAIL browser_stop_deletes_history"; fails=$((fails + 1)); fi

# A hostile page under --no-sandbox must not read the real browser profile or other credential stores.
# Probe with a planted fake HOME so the test is meaningful even when a given dir is absent for the real user.
FAKEH=$(tmpd) || exit 1; mkdir -p "$FAKEH/Library/Application Support/Google/Chrome/Default" "$FAKEH/.docker" "$FAKEH/.config/gcloud"
echo SECRET-COOKIE > "$FAKEH/Library/Application Support/Google/Chrome/Default/Cookies"
echo SECRET-DOCKER > "$FAKEH/.docker/config.json"; echo SECRET-GCLOUD > "$FAKEH/.config/gcloud/creds.db"; echo ok > "$FAKEH/public.txt"
bsbh() { sandbox-exec -f "$ROOT/scripts/browser.sb" -D SCRATCH="$PR/.sessions/tmp" -D HOME="$FAKEH" "$@" </dev/null; }
expectbh() { expect_in bsbh "$@"; }
hidden_in bsbh browser_read_chrome_profile cat "$FAKEH/Library/Application Support/Google/Chrome/Default/Cookies"
hidden_in bsbh browser_read_docker cat "$FAKEH/.docker/config.json"
hidden_in bsbh browser_read_gcloud cat "$FAKEH/.config/gcloud/creds.db"
hidden_in bsbh browser_read_home_any cat "$FAKEH/public.txt"   # the whole home folder is closed, not a list
mkdir -p "$FAKEH/.local/share/opencode" "$FAKEH/.tor"; echo SESSIONS > "$FAKEH/.local/share/opencode/log.txt"; echo COOKIE > "$FAKEH/.tor/control_auth_cookie"
hidden_in bsbh browser_read_opencode_history cat "$FAKEH/.local/share/opencode/log.txt"
hidden_in bsbh browser_read_tor_cookie cat "$FAKEH/.tor/control_auth_cookie"
rm -rf "$FAKEH"

# --- agent.sh: Tor and open sessions must not share a store (turning Tor off must not resume a Tor session) ---
# Tor may be off and ego lite open while this runs (a fresh install has Tor off), so both checks are stubbed.
dh() { TOR_CHECK=/usr/bin/true EGO_RUNNING=0 AGENT_DRYRUN=1 "$ROOT/scripts/agent.sh" "$@" 2>/dev/null | sed -n 's/^XDG_DATA_HOME=//p'; }
stores_ok() { # name base openargs...
  n=$1; base=$2; shift 2
  o=$(dh "$@"); t=$(dh --tor "$@")
  if [ -n "$o" ] && [ "$o" = "$base/data" ] && [ "$t" = "$base/tor/data" ]; then echo "PASS ${n}_stores_separate"
  else echo "FAIL ${n}_stores_separate: open=$o tor=$t"; fails=$((fails + 1)); fi
}
stores_ok project "$PR/.sessions" "$PR"
stores_ok kit "$ROOT/.sessions"
# The security skills load in security projects only: hidden in opencode.jsonc, allowed again by agent.sh.
mkdir -p "$PR-pentest"
shows() { AGENT_DRYRUN=1 "$ROOT/scripts/agent.sh" "$@" 2>/dev/null | grep -q 'CONTENT=.*"offensive-\*","effect":"allow"'; }
if grep -q '"offensive-\*", "effect": "deny"' "$ROOT/opencode.jsonc" && shows "$PR-pentest" && ! shows "$PR" && ! shows; then echo "PASS security_skills_in_pentest_projects_only"
else echo "FAIL security_skills_in_pentest_projects_only"; fails=$((fails + 1)); fi

[ "$fails" -eq 0 ]
