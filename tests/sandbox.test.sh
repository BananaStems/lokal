#!/usr/bin/env bash
# Probes scripts/agent.sb with plain commands (no model needed). Run: bash tests/sandbox.test.sh
ROOT=$(cd "$(dirname "$0")/.." && pwd -P)
p=".sandbox-probe-$$"
fails=0
export GIT_CONFIG_GLOBAL=/dev/null   # the tests bring their own name; the user's git settings are not under test
PR="$ROOT/projects/zz-test-$$ Smith's"   # throwaway project; the name has a space and an apostrophe on purpose
OTHER="$ROOT/projects/zz-test-$$-other"
LOKAL_DATA="$HOME/Library/Application Support/Lokal"   # holds the ngrok token
UTMP=$(cd "$(getconf DARWIN_USER_TEMP_DIR)" && pwd -P)   # the per-user temp folder, shared by every process
UCACHE=$(cd "$(getconf DARWIN_USER_CACHE_DIR)" && pwd -P)   # the per-user cache folder beside it
trap 'rm -rf "$PR-pentest"; rm -f "$UCACHE/$p" "$UTMP/$p.s" "$ROOT/work/$p" "$ROOT/brain/notes/$p" "$ROOT/models/$p" "$HOME/Desktop/$p" "$ROOT/.git/$p" "/private/tmp/$p" "$UTMP/$p" "$HOME/.local/share/opencode/$p"; [ -s "$ROOT/.git/commondir" ] || rm -f "$ROOT/.git/commondir"; [ -s "$ROOT/CLAUDE.md" ] || rm -f "$ROOT/CLAUDE.md"; rm -f "$ROOT/.sessions/$p"; rmdir "$ROOT/.claude-$p" "$ROOT/node_modules" 2>/dev/null; rm -rf "$PR" "$OTHER"; [ -z "$MADE_SJK" ] || rm -f "$ROOT/scripts/kit/service.json"; [ -z "$MADE_SJP" ] || rm -f "$ROOT/scripts/project/service.json"; for l in $LSOCK $LEFTP; do kill "$l" 2>/dev/null; done; rm -f "$HOME/.config/opencode/$p" "$HOME/.opencode/$p" "$LOKAL_DATA/$p" "$HOME/.config/git/$p"; [ -n "$MADE_DATA" ] && rmdir "$LOKAL_DATA" 2>/dev/null; [ -n "$MADE_DOTOC" ] && rmdir "$HOME/.opencode" 2>/dev/null; [ -n "$MADE_CFG" ] && rmdir "$HOME/.config/opencode" 2>/dev/null; [ -n "$MADE_GIT" ] && rmdir "$HOME/.config/git" 2>/dev/null' EXIT
# A failed mktemp must stop the test: `cd ""` stays in the kit, and the folder is deleted later.
tmpd() { local d; d=$(mktemp -d) && [ -d "$d" ] && (cd "$d" && pwd -P); }
mkdir -p "$PR/brain" "$PR/output" "$PR/.sessions" "$OTHER" "$ROOT/.sessions" "$ROOT/work"
echo spec > "$PR/spec.txt"; echo other > "$OTHER/other.txt"
git -C "$PR/brain" init -q && cp "$ROOT/scripts/project/INDEX.template.md" "$PR/brain/INDEX.md" && mkdir -p "$PR/.sessions/tmp" && git -C "$PR/brain" add INDEX.md && git -C "$PR/brain" -c user.email=t@t -c user.name=t -c core.hooksPath=/dev/null commit -qm t

# Same params as scripts/agent.sh passes in each mode.
MARK=lokal.session.$(uuidgen)
kit_mode() { PROJ=/nonexistent-project; KITW=$ROOT; PTMP=/nonexistent-ptmp; PUTMP=/nonexistent-utmp; OCHOME=/nonexistent-ochome; }
project_mode() { PROJ=$PR; KITW=/nonexistent-kit; PTMP=/private/tmp; PUTMP=$(dirname "$UTMP"); OCHOME=$HOME; }
sb() { sandbox-exec -f "$ROOT/scripts/agent.sb" -D ROOT="$ROOT" -D UP="$("$ROOT/scripts/up-regex" "$ROOT")" -D HOME="$HOME" -D PROJ="$PROJ" -D KITW="$KITW" -D PTMP="$PTMP" -D UTMP="$PUTMP" -D OCHOME="$OCHOME" -D MARK="$MARK" "$@" </dev/null; }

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
[ -d "$LOKAL_DATA" ] || MADE_DATA=1; mkdir -p "$LOKAL_DATA"; echo probe > "$LOKAL_DATA/$p"
[ -d "$HOME/.config/git" ] || MADE_GIT=1; mkdir -p "$HOME/.config/git"; echo probe > "$HOME/.config/git/$p"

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
hidden read_homebrew_databases ls /opt/homebrew/var
expect read_kit allowed cat "$ROOT/AGENTS.md"
# A kit deeper than the home folder (here the throwaway project stands in for one): path lookups must still walk up to it.
sbdeep() { sandbox-exec -f "$ROOT/scripts/agent.sb" -D ROOT="$PR" -D UP="$("$ROOT/scripts/up-regex" "$PR")" -D HOME="$HOME" -D PROJ=/nonexistent-project -D KITW="$PR" -D PTMP=/nonexistent-ptmp -D UTMP=/nonexistent-utmp -D OCHOME=/nonexistent-ochome -D MARK="$MARK" "$@" </dev/null; }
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
expect write_node_modules blocked mkdir "$ROOT/node_modules"
expect write_package_json blocked tee -a "$ROOT/package.json"
expect write_kit_sessions allowed tee -a "$ROOT/.sessions/$p"
hidden read_tor_cookie_dir ls "$HOME/.tor"
hidden read_claude_skills ls "$HOME/.claude/skills"   # OpenCode would load your Claude skills
hidden read_agents_skills ls "$HOME/.agents/skills"
hidden read_global_opencode_config cat "$HOME/.config/opencode/$p"   # skills/ there would load into every session
hidden read_global_dot_opencode cat "$HOME/.opencode/$p"
hidden read_git_passwords cat "$HOME/.config/git/$p"   # stands in for the file "credentials", where git can save them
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
for op in lsopen hid-control device-camera device-microphone job-creation mach-priv-task-port; do
  hidden "blocked_$op" python3 -I -c 'import ctypes,os,sys; sys.exit(1 if ctypes.CDLL(None).sandbox_check(os.getpid(), sys.argv[1].encode(), 0) else 0)' "$op"
done
# It may stop its own programs and nobody else's. This one stands in for any other program of the user.
/bin/sleep 30 & LSOCK=$!
hidden signal_others /bin/kill -0 "$LSOCK"
kill "$LSOCK"; wait "$LSOCK" 2>/dev/null; LSOCK=
expect signal_own allowed bash -c '/bin/sleep 30 & kill $! && ! wait $!'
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
expect bash_here_document allowed env P="$PR" /bin/bash -c $'cd "$P" && cat <<E\nx\nE'   # macOS's bash ignores TMPDIR for it and uses the current folder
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
# Notes can be committed whatever the user's own git settings say: signing with a key the sandbox hides, no name, an included file it hides.
FAKEH=$(tmpd) || exit 1
printf '[include]\n\tpath = work.inc\n' > "$FAKEH/.gitconfig"; touch "$FAKEH/work.inc"
got=$(HOME=$FAKEH AGENT_DRYRUN=1 "$ROOT/scripts/agent.sh" "$PR" 2>/dev/null | sed -n 's/^GIT_CONFIG_GLOBAL=//p')
if [ "$got" = /dev/null ] && ! (unset GIT_CONFIG_GLOBAL; AGENT_DRYRUN=1 HOME=/nonexistent "$ROOT/scripts/agent.sh" "$PR") 2>/dev/null | grep -q '^GIT_CONFIG_GLOBAL=.'; then echo "PASS git_settings_with_include"; else echo "FAIL git_settings_with_include: $got"; fails=$((fails + 1)); fi
printf '[commit]\n\tgpgsign = true\n[gpg]\n\tprogram = /usr/bin/false\n[user]\n\tuseConfigOnly = true\n' > "$FAKEH/.gitconfig"
B2="$PR/output/brain2"; mkdir -p "$B2"; : > "$B2/INDEX.md"   # empty, as a full disk leaves it
if HOME=$FAKEH GIT_CONFIG_GLOBAL="$FAKEH/.gitconfig" "$ROOT/scripts/init-brain.sh" "$B2" >/dev/null 2>&1 && echo "- x" >> "$B2/INDEX.md" && GIT_CONFIG_GLOBAL="$FAKEH/.gitconfig" git -C "$B2" commit -qam x; then echo "PASS notes_commit_with_any_git_settings"
else echo "FAIL notes_commit_with_any_git_settings"; fails=$((fails + 1)); fi
rm -rf "$FAKEH" "$B2"
# The check before each commit of the notes: repeats are found, and two items in another script are no repeat.
notes_check() { { cat "$ROOT/scripts/project/INDEX.template.md"; printf -- '- %s\n' "$@"; } > "$PR/i.md"; LC_ALL=en_US.UTF-8 "$ROOT/scripts/brain-check.sh" "$PR/i.md"; }
expect_in notes_check notes_repeat blocked "Größe ändern: Küche" "größe ändern, küche!"
expect_in notes_check notes_two_items_other_script allowed "図面を確認" "見積を送付"
# Shared temp and OpenCode's global folders would carry files between projects.
expect write_shared_tmp blocked tee -a "/private/tmp/$p"
expect write_user_tmp blocked tee -a "$UTMP/$p"
expect write_global_opencode blocked tee -a "$HOME/.local/share/opencode/$p"
expect hard_link_original blocked ln "$PR/spec.txt" "$PR/output/hl"
hidden read_ssh_project_mode ls "$HOME/.ssh"
hidden read_token_folder cat "$LOKAL_DATA/$p"
expect write_token_folder blocked tee -a "$LOKAL_DATA/$p"
hidden list_documents_project_mode ls "$HOME/Documents"
hidden list_desktop_project_mode ls "$HOME/Desktop"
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
sbt() { sandbox-exec -f "$ROOT/scripts/agent-tor.sb" -D BASE="$ROOT/scripts/agent.sb" -D ROOT="$ROOT" -D UP="$("$ROOT/scripts/up-regex" "$ROOT")" -D HOME="$HOME" -D PROJ="$PROJ" -D KITW="$KITW" -D PTMP="$PTMP" -D UTMP="$PUTMP" -D OCHOME="$OCHOME" -D MARK="$MARK" "$@" </dev/null; }
expectt() { expect_in sbt "$@"; }

kit_mode
if nc -z -w5 1.1.1.1 443 2>/dev/null; then expect net_open_external allowed nc -z -w5 1.1.1.1 443; else echo "SKIP net_open_external (1.1.1.1:443 unreachable outside the sandbox)"; fi   # normal mode keeps open networking
hidden_in sbt net_tor_blocks_external nc -z -w5 1.1.1.1 443   # Tor mode: no direct external
hidden_in sbt net_tor_blocks_dns nc -z -w5 1.1.1.1 53         # external TCP incl. :53 blocked (not the OS resolver — see agent-tor.sb)
if nc -z -w2 127.0.0.1 8080 2>/dev/null; then expectt net_tor_allows_localhost allowed nc -z -w3 127.0.0.1 8080; else echo "SKIP net_tor_allows_localhost (model down)"; fi
# listening <port>: something listens there, a stand-in if the port is free. unlisten: ends the stand-in.
listening() {
  LSOCK=; nc -z -w1 127.0.0.1 "$1" 2>/dev/null && return
  python3 -I -c 'import socket,sys,time; s=socket.create_server(("127.0.0.1",int(sys.argv[1]))); time.sleep(60)' "$1" & LSOCK=$!
  for _ in 1 2 3 4 5 6 7 8 9 10; do nc -z -w1 127.0.0.1 "$1" 2>/dev/null && break; sleep 0.3; done
}
unlisten() { [ -z "$LSOCK" ] || { kill "$LSOCK"; wait "$LSOCK"; } 2>/dev/null; LSOCK=; }
# The Tor browser (9222) and its filter (9224): an open-mode agent must not use another session's.
listening 9222; hidden net_open_blocks_tor_browser nc -z -w3 127.0.0.1 9222; unlisten
listening 9224; hidden net_open_blocks_tor_filter nc -z -w3 127.0.0.1 9224; unlisten
# The open browser (9223) and its filter (9225) go out with the real IP address, and ngrok's page (4040) can open tunnels: all three lead out of Tor.
listening 9223; hidden_in sbt net_tor_blocks_open_browser nc -z -w3 127.0.0.1 9223; unlisten
listening 9225; hidden_in sbt net_tor_blocks_open_filter nc -z -w3 127.0.0.1 9225; unlisten
listening 4040; hidden_in sbt net_tor_blocks_ngrok_page nc -z -w3 127.0.0.1 4040; unlisten
# ego is not routed through Tor; the agent must not be able to launch it in Tor mode even if the user opens it.
if [ -e "$HOME/.local/bin/ego-browser" ]; then expectt tor_blocks_ego_exec blocked "$HOME/.local/bin/ego-browser" --version; else echo "SKIP tor_blocks_ego_exec (ego not installed)"; fi

project_mode
expectt tor_read_own_file allowed cat "$PR/spec.txt"            # project wall + Tor network hold together
hidden_in sbt tor_read_other_project cat "$OTHER/other.txt"
hidden_in sbt tor_blocks_external nc -z -w5 1.1.1.1 443

# --- scripts/stop-leftovers: all that one session left running is stopped, and nothing else ---
# leftovers <runner>: starts a plain program, one with no environment, one that ignores a polite stop and a detached one; prints their pids.
leftovers() {
  "$1" bash -c '/bin/sleep 60 & echo $!; env -i /bin/sleep 60 & echo $!; (trap "" TERM; exec /bin/sleep 60) & echo $!
    python3 -I -c "import os; os.fork() and os._exit(0); os.setsid(); os.fork() and os._exit(0); print(os.getpid(), flush=True); os.execv(\"/bin/sleep\", [\"sleep\", \"60\"])"; sleep 0.5'
}
alive() { local n=0 q; for q in "$@"; do kill -0 "$q" 2>/dev/null && n=$((n + 1)); done; echo "$n"; }
for r in sb sbt; do
  leftovers "$r" > "$PR/output/mine"; mine=$(cat "$PR/output/mine")
  MARK=lokal.session.$(uuidgen) leftovers "$r" > "$PR/output/theirs"; theirs=$(cat "$PR/output/theirs")   # another session's
  /bin/sleep 60 & out=$!; LEFTP="$LEFTP $mine $theirs $out"
  got="$(alive $mine) $(alive $theirs $out)"
  "$ROOT/scripts/stop-leftovers" "$MARK"; got="$got, exit $?, $(alive $mine) $(alive $theirs $out)"
  if [ "$got" = "4 5, exit 0, 0 5" ]; then echo "PASS leftovers_stopped_$r"; else echo "FAIL leftovers_stopped_$r: $got, wanted 4 5, exit 0, 0 5"; fails=$((fails + 1)); fi
  kill -9 $theirs "$out"; wait "$out" 2>/dev/null
done
t=$SECONDS; "$ROOT/scripts/stop-leftovers" "$MARK"; got="exit $?"; t=$((SECONDS - t))
if [ "$got" = "exit 0" ] && [ "$t" -le 1 ]; then echo "PASS leftovers_none_is_quick"; else echo "FAIL leftovers_none_is_quick: $got after $t s"; fails=$((fails + 1)); fi
# A program that keeps forking and ending can be too fast to stop; then the answer must be 1. It ends by itself after 10 s.
hop=lokal.session.$(uuidgen)
MARK=$hop sb python3 -I -c 'import os,sys,time
end = time.time() + 10
while time.time() < end:
    if os.fork(): os._exit(0)
    os.setsid(); open(sys.argv[1], "a").write("x"); time.sleep(0.001)' "$PR/output/hop"
sleep 0.3; [ -s "$PR/output/hop" ]; ran=$?; "$ROOT/scripts/stop-leftovers" "$hop" 2>/dev/null; got=$?; : > "$PR/output/hop"; sleep 0.3
if [ "$ran" = 0 ] && { [ "$got" = 1 ] || { [ "$got" = 0 ] && [ ! -s "$PR/output/hop" ]; }; }; then echo "PASS leftovers_fast_forker_not_missed"
else echo "FAIL leftovers_fast_forker_not_missed: exit $got while it runs (started: $ran)"; fails=$((fails + 1)); fi
# Inside a sandbox it cannot look: that must never pass for "nothing left".
o=$(sb "$ROOT/scripts/stop-leftovers" "$MARK.other" 2>&1); got=$?   # its own mark would make it stop itself
if [ "$got" = 1 ] && [ "$(wc -l <<<"$o")" -eq 1 ] && grep -q "could not check" <<<"$o"; then echo "PASS leftovers_unchecked_is_a_failure"
else echo "FAIL leftovers_unchecked_is_a_failure: exit $got, $o"; fails=$((fails + 1)); fi

# --- Browser profile (scripts/browser.sb): no project read, scratch write only, egress to one local port only ---
bsb() { sandbox-exec -f "$ROOT/scripts/browser.sb" -D OUT=9050 -D BIN="$PR/program" -D SCRATCH="$PR/.sessions/tmp" -D HOME="$HOME" "$@" </dev/null; }
expectb() { expect_in bsb "$@"; }
mkdir -p "$PR/.sessions/tmp"
expectb browser_write_scratch allowed tee -a "$PR/.sessions/tmp/b"
echo sc > "$PR/.sessions/tmp/r"; expectb browser_read_scratch allowed cat "$PR/.sessions/tmp/r"   # the browser's own folder
echo x > "$PR/program"; expectb browser_read_own_program allowed cat "$PR/program"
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
mkdir -p "$PR/.sessions/tmp/browser-open"; echo h > "$PR/.sessions/tmp/browser-open/History"
"$ROOT/scripts/tor-browser" stop "$PR/.sessions/tmp" --open; ln -s "$OTHER" "$PR/.sessions/link"; mkdir -p "$OTHER/browser-open"
"$ROOT/scripts/tor-browser" stop "$PR/.sessions/link" --open 2>/dev/null
if [ ! -e "$PR/.sessions/tmp/browser-open" ] && [ -d "$OTHER/browser-open" ]; then echo "PASS browser_stop_deletes_history"
else echo "FAIL browser_stop_deletes_history"; fails=$((fails + 1)); fi

# The real browser: it answers, stopping another session leaves it running, and without its filter nothing opens.
TB="$ROOT/scripts/tor-browser"; BR="$LOKAL_DATA/browser/$(sed -n 's/^VERSION=/obscura-/p' "$TB")"
expect browser_program_unchangeable blocked tee -a "$BR"
plain() { "$@"; }
nav() { python3 -I - "$1" <<'PY'
import json, sys, urllib.request as u
b = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "browser_navigate", "arguments": {"url": sys.argv[1]}}}
h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
r = u.urlopen(u.Request("http://127.0.0.1:9223/mcp", json.dumps(b).encode(), h), timeout=20).read().decode()
sys.exit("Navigated to" not in r or '"isError":true' in r.replace(" ", ""))
PY
}
if [ ! -x "$BR" ]; then echo "SKIP browser_real (not installed)"
elif nc -z -w1 127.0.0.1 9223 2>/dev/null || nc -z -w1 127.0.0.1 9225 2>/dev/null; then echo "SKIP browser_real (a session is open)"
else
  python3 -I -c 'import http.server; s=http.server.HTTPServer(("127.0.0.1",0),http.server.SimpleHTTPRequestHandler); print(s.server_port,flush=True); s.serve_forever()' > "$PR/.sessions/tmp/port2" 2>/dev/null & LSOCK=$!
  for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$PR/.sessions/tmp/port2" ] && break; sleep 0.3; done
  page="http://127.0.0.1:$(cat "$PR/.sessions/tmp/port2")/"
  "$TB" start "$PR/.sessions/tmp" --open >/dev/null
  "$TB" stop "$OTHER" --open
  expect_in plain browser_opens_page allowed nav "$page"
  pkill -f "$ROOT/scripts/browser-filter.py 9225 open $PR/.sessions/tmp/"; sleep 0.5
  expect_in plain browser_needs_its_filter blocked nav "$page"
  "$TB" stop "$PR/.sessions/tmp" --open
  expect_in plain browser_stops blocked nc -z -w1 127.0.0.1 9223
  kill "$LSOCK" 2>/dev/null; wait "$LSOCK" 2>/dev/null; LSOCK=
fi

# A hostile page must not read the user's own browser profile or other credential stores.
# Probe with a planted fake HOME so the test is meaningful even when a given dir is absent for the real user.
FAKEH=$(tmpd) || exit 1; mkdir -p "$FAKEH/Library/Application Support/Google/Chrome/Default" "$FAKEH/.docker" "$FAKEH/.config/gcloud"
echo SECRET-COOKIE > "$FAKEH/Library/Application Support/Google/Chrome/Default/Cookies"
echo SECRET-DOCKER > "$FAKEH/.docker/config.json"; echo SECRET-GCLOUD > "$FAKEH/.config/gcloud/creds.db"; echo ok > "$FAKEH/public.txt"
bsbh() { sandbox-exec -f "$ROOT/scripts/browser.sb" -D OUT=9050 -D BIN=/nonexistent -D SCRATCH="$PR/.sessions/tmp" -D HOME="$FAKEH" "$@" </dev/null; }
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
# After a switch the launcher names the list the chat began in; anything else means the mode's own.
l=$(LOKAL_LIST=tor dh "$PR"; LOKAL_LIST=open dh --tor "$PR"; LOKAL_LIST=../x dh "$PR"; LOKAL_LIST=../x dh --tor "$PR"; LOKAL_LIST='' dh --tor)
if [ "$l" = "$(printf '%s/data\n' "$PR/.sessions/tor" "$PR/.sessions" "$PR/.sessions" "$PR/.sessions/tor" "$ROOT/.sessions/tor")" ]; then echo "PASS list_kept_after_switch"
else echo "FAIL list_kept_after_switch: $l"; fails=$((fails + 1)); fi
# Each mode gets its own browser: the open one from a Tor session would leave Tor.
br() { TOR_CHECK=/usr/bin/true EGO_RUNNING=0 AGENT_DRYRUN=1 "$ROOT/scripts/agent.sh" "$@" 2>/dev/null | sed -n 's/^OPENCODE_CONFIG_CONTENT=//p' | python3 -c 'import json,sys; print(json.load(sys.stdin)["mcp"]["servers"]["obscura"]["url"])'; }
if [ "$(br) $(br "$PR") $(br --tor) $(br --tor "$PR")" = "http://127.0.0.1:9223/mcp http://127.0.0.1:9223/mcp http://127.0.0.1:9222/mcp http://127.0.0.1:9222/mcp" ]; then echo "PASS browser_per_mode"
else echo "FAIL browser_per_mode"; fails=$((fails + 1)); fi
# The security skills load in security projects only: hidden in opencode.jsonc, allowed again by agent.sh.
mkdir -p "$PR-pentest"
shows() { AGENT_DRYRUN=1 "$ROOT/scripts/agent.sh" "$@" 2>/dev/null | grep -q 'CONTENT=.*"offensive-\*","effect":"allow"'; }
if grep -q '"offensive-\*", "effect": "deny"' "$ROOT/opencode.jsonc" && shows "$PR-pentest" && ! shows "$PR" && ! shows; then echo "PASS security_skills_in_pentest_projects_only"
else echo "FAIL security_skills_in_pentest_projects_only"; fails=$((fails + 1)); fi

# The ngrok token goes to projects only, in Tor mode with settings that send ngrok through Tor, and is never printed. A dummy, in a made-up home folder.
FAKEH=$(tmpd) || exit 1; mkdir -p "$FAKEH/Library/Application Support/Lokal"; TOKEN=dummy_token_for_the_sandbox_test
echo "$TOKEN" > "$FAKEH/Library/Application Support/Lokal/ngrok-token"
ng() { HOME=$FAKEH NGROK_AUTHTOKEN=$TOKEN-shell TOR_CHECK=/usr/bin/true EGO_RUNNING=0 AGENT_DRYRUN=1 "$ROOT/scripts/agent.sh" "$@" 2>&1; }
o=$(ng "$PR"); t=$(ng --tor "$PR"); k=$(ng); off=$(LOKAL_NGROK=off ng "$PR"; LOKAL_NGROK=off ng --tor "$PR"); odd=$(LOKAL_NGROK=maybe ng "$PR"); rm "$FAKEH/Library/Application Support/Lokal/ngrok-token"; n=$(ng "$PR"); rm -rf "$FAKEH"
if grep -qx NGROK=on <<<"$o" && grep -qx NGROK=tor <<<"$t" && grep -qx NGROK=off <<<"$k" && grep -qx NGROK=off <<<"$n"; then echo "PASS ngrok_token_projects_only"
else echo "FAIL ngrok_token_projects_only"; fails=$((fails + 1)); fi
if [ "$(grep -cx NGROK=off <<<"$off")" = 2 ] && grep -qx NGROK=on <<<"$odd"; then echo "PASS ngrok_switched_off"; else echo "FAIL ngrok_switched_off"; fails=$((fails + 1)); fi
expectt tor_ngrok_settings allowed grep -qx '  proxy_url: socks5://127.0.0.1:9050' "$ROOT/scripts/project-tor/ngrok.yml"
if grep -qF "$TOKEN" <<<"$o$t$k$n$off$odd"; then echo "FAIL ngrok_token_not_printed"; fails=$((fails + 1)); else echo "PASS ngrok_token_not_printed"; fi

[ "$fails" -eq 0 ]
