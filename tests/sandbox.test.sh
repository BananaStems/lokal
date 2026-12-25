#!/usr/bin/env bash
# Probes scripts/agent.sb with plain commands (no model needed). Run: bash tests/sandbox.test.sh
ROOT=$(cd "$(dirname "$0")/.." && pwd -P)
p=".sandbox-probe-$$"
fails=0
export GIT_CONFIG_GLOBAL=/dev/null   # the tests bring their own name; the user's git settings are not under test
unset LOKAL_SANDBOX   # one set in the user's own shell would change what agent.sh does below
PR="$ROOT/projects/zz-test-$$ Smith's"   # throwaway project; the name has a space and an apostrophe on purpose
OTHER="$ROOT/projects/zz-test-$$-other"
LOKAL_DATA="$HOME/Library/Application Support/Lokal"   # the launcher's own notes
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
kit_mode() { PROJ=/nonexistent-project; KITW=$ROOT; PTMP=/nonexistent-ptmp; PUTMP=/nonexistent-utmp; OCHOME=/nonexistent-ochome; O1=$ROOT/.sessions/tor; O2=/nonexistent-other; O3=/nonexistent-other; O4=/nonexistent-other; }
project_mode() { PROJ=$PR; KITW=/nonexistent-kit; PTMP=/private/tmp; PUTMP=$(dirname "$UTMP"); OCHOME=$HOME; O1=$PR/.sessions/tor; O2=/nonexistent-other; O3=/nonexistent-other; O4=/nonexistent-other; }
sb() { sandbox-exec -f "$ROOT/scripts/agent.sb" -D ROOT="$ROOT" -D UP="$("$ROOT/scripts/up-regex" "$ROOT")" -D HOME="$HOME" -D PROJ="$PROJ" -D KITW="$KITW" -D PTMP="$PTMP" -D UTMP="$PUTMP" -D OCHOME="$OCHOME" -D OTHER="$O1" -D OTHER2="$O2" -D OTHER3="$O3" -D OTHER4="$O4" -D MARK="$MARK" "$@" </dev/null; }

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
hidden read_saved_chats ls "$HOME/Library/Caches/Lokal"   # the chats of every project, and the saved starts
# OpenCode stats package.json in every folder above a plugin; a refusal stops the plugin. Its contents stay hidden.
if [ -e "$HOME/package.json" ]; then expect stat_package_json_above allowed stat "$HOME/package.json"; hidden read_package_json_above cat "$HOME/package.json"
else echo "SKIP package.json above the kit (none in the home folder)"; fi
hidden list_home ls "$HOME"
hidden list_documents ls "$HOME/Documents"
hidden read_volumes ls /Volumes
hidden read_homebrew_databases ls /opt/homebrew/var
expect read_kit allowed cat "$ROOT/AGENTS.md"
# A kit deeper than the home folder (here the throwaway project stands in for one): path lookups must still walk up to it.
sbdeep() { sandbox-exec -f "$ROOT/scripts/agent.sb" -D ROOT="$PR" -D UP="$("$ROOT/scripts/up-regex" "$PR")" -D HOME="$HOME" -D PROJ=/nonexistent-project -D KITW="$PR" -D PTMP=/nonexistent-ptmp -D UTMP=/nonexistent-utmp -D OCHOME=/nonexistent-ochome -D OTHER="$PR/.sessions/tor" -D OTHER2=/nonexistent-other -D OTHER3=/nonexistent-other -D OTHER4=/nonexistent-other -D MARK="$MARK" "$@" </dev/null; }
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
for prog in /usr/bin/osascript /usr/bin/open /bin/launchctl /usr/sbin/networksetup; do
  if sb "$prog" -h 2>&1 | grep -q 'execvp.*Operation not permitted'; then
    echo "PASS exec_blocked $prog"
  else
    echo "FAIL exec_blocked $prog: it ran"; fails=$((fails + 1))
  fi
done
# The service that saves network settings, reached without networksetup. bootstrap_look_up returns 0 when the lookup is allowed.
LOOK='import ctypes,sys; l=ctypes.CDLL(None); p=ctypes.c_uint(); sys.exit(l.bootstrap_look_up(ctypes.c_uint.in_dll(l,"bootstrap_port"), sys.argv[1].encode(), ctypes.byref(p)) != 0)'
hidden network_settings python3 -I -c "$LOOK" com.apple.SystemConfiguration.helper
expect network_state allowed python3 -I -c "$LOOK" com.apple.SystemConfiguration.configd
# These connect and disconnect a VPN, which changes the network of the whole Mac too.
VPN="com.apple.SystemConfiguration.PPPController com.apple.SystemConfiguration.PPPController-priv com.apple.nesessionmanager com.apple.nehelper"
for s in $VPN; do hidden "vpn_control $s" python3 -I -c "$LOOK" "$s"; done
WIFI="com.apple.airportd com.apple.wifi-xpc com.apple.private.corewifi-xpc com.apple.private.corewifi.unrestricted-xpc"
for s in $WIFI; do hidden "wifi_control $s" python3 -I -c "$LOOK" "$s"; done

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
# With an INDEX.md over its size the check moves lines into the notes, through a temporary folder in brain/.git.
expect commit_that_makes_room allowed env B="$PR/brain" H="$ROOT/scripts/hooks" TMPDIR="$PR/.sessions/tmp" bash -c 'cd "$B" && awk "{print} /^## Done/ {for (i = 1; i <= 200; i++) print \"- finished item number \" i \" with some words\"}" INDEX.md > i && mv i INDEX.md && git add INDEX.md && git -c user.email=t@t -c user.name=t -c core.hooksPath="$H" commit -qm c && git show HEAD:notes/done.md | grep -q "finished item number" && [ -z "$(ls -d .git/fit.* 2>/dev/null)" ]'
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
hidden read_saved_chats_project_mode ls "$HOME/Library/Caches/Lokal"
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
sbt() { sandbox-exec -f "$ROOT/scripts/agent-tor.sb" -D BASE="$ROOT/scripts/agent.sb" -D ROOT="$ROOT" -D UP="$("$ROOT/scripts/up-regex" "$ROOT")" -D HOME="$HOME" -D PROJ="$PROJ" -D KITW="$KITW" -D PTMP="$PTMP" -D UTMP="$PUTMP" -D OCHOME="$OCHOME" -D OTHER="$O1" -D OTHER2="$O2" -D OTHER3="$O3" -D OTHER4="$O4" -D MARK="$MARK" "$@" </dev/null; }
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
hidden_in sbt tor_network_settings python3 -I -c "$LOOK" com.apple.SystemConfiguration.helper
for s in $VPN; do hidden_in sbt "tor_vpn_control $s" python3 -I -c "$LOOK" "$s"; done
for s in $WIFI; do hidden_in sbt "tor_wifi_control $s" python3 -I -c "$LOOK" "$s"; done
expectt tor_network_state allowed python3 -I -c "$LOOK" com.apple.SystemConfiguration.configd
if sbt /usr/sbin/networksetup -h 2>&1 | grep -q 'execvp.*Operation not permitted'; then echo "PASS tor_networksetup"; else echo "FAIL tor_networksetup: it ran"; fails=$((fails + 1)); fi

# The two chat lists of a project: the AI of one neither reads nor changes the other, also when a switch has carried the chat into the other mode.
for l in "" /tor; do for f in data state cache tmp; do mkdir -p "$PR/.sessions$l/$f"; echo x > "$PR/.sessions$l/$f/db"; done; done; mkdir -p "$PR/.sessions/off"; echo x > "$PR/.sessions/off/db"
lists() { # name runner own other...: <own> is open, each <other> closed
  local who=$1 run=$2 f; expect_in "$run" "$who own" allowed tee -a "$PR/.sessions/$3/db"; shift 3
  for f; do hidden_in "$run" "$who read $f" cat "$PR/.sessions/$f/db"; expect_in "$run" "$who write $f" blocked tee -a "$PR/.sessions/$f/db"; done; }
lists open_list sb data tor/data tor/state tor/cache tor/tmp off; lists open_list_in_tor sbt tmp tor/data tor/state tor/cache tor/tmp off
expect lists_folder_stays blocked mv "$PR/.sessions" "$PR/output/s"   # moved, it would be out from under these rules
O1=$PR/.sessions/data O2=$PR/.sessions/state O3=$PR/.sessions/cache O4=$PR/.sessions/tmp
lists tor_list sbt tor/data data state cache tmp off; lists tor_list_in_open sb tor/tmp data state cache tmp off
rm -f "$PR/.sessions/"{,tor/}{data,state,cache,tmp}/db; project_mode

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
# The doors out that agent.sb closes: network settings, VPN, Wi-Fi and macOS's own downloads.
for s in com.apple.SystemConfiguration.helper com.apple.nsurlsessiond $VPN $WIFI; do hidden_in bsb "browser_service $s" python3 -I -c "$LOOK" "$s"; done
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

# opencode.jsonc summarises a chat at 200,000 tokens; with a smaller CTX agent.sh passes a buffer of 26,000 on, beside all else.
CE=$(tmpd) || exit 1
comp() { # CTX agent.sh-args...: what arrives of compaction and of the context size, without and with the file
  local v=$1; shift; rm -f "$CE/local.env"; [ -z "$v" ] || echo "CTX=$v" > "$CE/local.env"
  LOCAL_ENV=$CE/local.env AGENT_DRYRUN=1 "$ROOT/scripts/agent.sh" "$@" 2>/dev/null | sed -n 's/^OPENCODE_CONFIG_CONTENT=//p' | python3 -I -c 'import json,sys
c = json.load(sys.stdin); print(json.dumps(c.get("compaction"), separators=(",", ":")), c.get("providers", {}).get("llamacpp", {}).get("models", {}).get("qwen4-heretic", {}).get("limit", {}).get("context"), len(c.get("permissions", [])), len(c.get("instructions", [])))'
}
o=$(for v in 196608 131072 65536 262144 '' 06 x; do comp "$v" "$PR"; done; comp 65536; LOKAL_SANDBOX=off comp 65536 "$PR-pentest")
rm -rf "$CE"
if grep -q '"buffer": 62144, "keep": { "tokens": 20000 }' "$ROOT/opencode.jsonc" && [ "$o" = "$(printf '%s\n' '{"buffer":26000} 196608 0 0' '{"buffer":26000} 131072 0 0' '{"buffer":26000} 65536 0 0' 'null 262144 0 0' 'null None 0 0' 'null None 0 0' 'null None 0 0' '{"buffer":26000} 65536 0 1' '{"buffer":26000} 65536 2 1')" ]; then echo "PASS summary_point_per_context"
else echo "FAIL summary_point_per_context: $o"; fails=$((fails + 1)); fi

# An ngrok token set in the user's own shell is not for the agent. BASH_ENV: agent.sh says, as it ends, what it has left in its environment. Made-up home and dummy token.
FAKEH=$(tmpd) || exit 1; echo "trap 'echo LEFT=\${NGROK_AUTHTOKEN:-none}' EXIT" > "$FAKEH/bashenv"
o=$(HOME=$FAKEH BASH_ENV=$FAKEH/bashenv NGROK_AUTHTOKEN=dummy_token_from_the_shell AGENT_DRYRUN=1 "$ROOT/scripts/agent.sh" "$PR" 2>&1); rm -rf "$FAKEH"
if grep -qx LEFT=none <<<"$o" && ! grep -q dummy_token <<<"$o"; then echo "PASS shell_ngrok_token_not_passed_on"; else echo "FAIL shell_ngrok_token_not_passed_on"; fails=$((fails + 1)); fi

# --- agent.sh without the sandbox: only for LOKAL_SANDBOX=off, in a project, without Tor ---
# ag <args>: a real agent.sh run with no browser and a stand-in opencode that notes its start and runs $DO.
mkdir -p "$PR/output/bin"
printf '#!/bin/sh\necho "$1" >> "$LOG"\n[ "$1" = service ] && exit\neval "$DO"\n' > "$PR/output/bin/opencode"; chmod +x "$PR/output/bin/opencode"
ag_said() { PATH="$PR/output/bin:$PATH" TOR_BROWSER=/usr/bin/true TOR_CHECK=/usr/bin/true EGO_RUNNING=0 LOG="$PR/output/started" T="$OTHER/$p" "$ROOT/scripts/agent.sh" "$@" </dev/null 2>&1; }
ag() { ag_said "$@" >/dev/null; }
# A stand-in for the question whether another session's browser runs; what else it is asked, the real one answers.
printf '#!/bin/sh\ncase "$*" in *-iTCP:9223*) [ -n "$HELD" ] && echo "$HELD" ;; *) exec /usr/sbin/lsof "$@" ;; esac\n' > "$PR/output/bin/lsof"; chmod +x "$PR/output/bin/lsof"
verdict() { if [ "$1" = 0 ]; then echo "PASS $2"; else echo "FAIL $2"; fails=$((fails + 1)); fi; }   # verdict $? <name>

o=$(for v in unset '' on OFF; do (if [ "$v" != unset ]; then export LOKAL_SANDBOX="$v"; fi; AGENT_DRYRUN=1 "$ROOT/scripts/agent.sh" "$PR" 2>/dev/null | grep '^SANDBOX='); done | xargs)
[ "$o" = "SANDBOX=on SANDBOX=on SANDBOX=on SANDBOX=on" ]; verdict $? sandbox_on_by_default
rm -f "$OTHER/$p"; DO='echo x > "$T"' ag "$PR"; [ ! -e "$OTHER/$p" ]; closed=$?
LOKAL_SANDBOX=off DO='[ "$LOKAL_SANDBOX $LOKAL_START" = "off project-no-sandbox.bin" ] && echo x > "$T"' ag "$PR"
[ $? = 0 ] && [ "$closed" = 0 ] && [ -e "$OTHER/$p" ]; verdict $? sandbox_off_for_one
# The other chat list is closed in a real run too, in either mode and after a switch.
touch "$PR/.sessions/"{,tor/}{data,state,cache,tmp}/l
seen() { rm -f "$PR/output/list"; DO='cd "$P" && ls cache/l data/l state/l tmp/l tor/cache/l tor/data/l tor/state/l tor/tmp/l > ../output/list 2>/dev/null' P="$PR/.sessions" ag "$@"; xargs < "$PR/output/list"; }
ol="cache/l data/l state/l tmp/l" tl="tor/cache/l tor/data/l tor/state/l tor/tmp/l"
o=$(seen "$PR"; seen --tor "$PR"; LOKAL_LIST=tor seen "$PR"; LOKAL_LIST=open seen --tor "$PR")
[ "$o" = "$(printf '%s\n' "$ol" "$tl" "$tl" "$ol")" ]; verdict $? each_chat_list_closed_to_the_other
rm -f "$PR/.sessions/"{,tor/}{data,state,cache,tmp}/l
# refused <name> <agent.sh args>: ends with 1, OpenCode never starts and Low Power Mode is still restored (stand-in sudo).
printf '#!/bin/sh\necho "$*" >> "$LOG.sudo"\n' > "$PR/output/bin/sudo"; chmod +x "$PR/output/bin/sudo"
refused() { local n=$1; shift; rm -f "$PR/output/started" "$PR/output/started.sudo"; PERF_RESTORE_LPM_AC=1 LOKAL_SANDBOX=off DO=: ag "$@"
  [ $? = 1 ] && [ ! -e "$PR/output/started" ] && grep -q 'pmset -c lowpowermode 1' "$PR/output/started.sudo" 2>/dev/null; verdict $? "$n"; }
refused sandbox_off_not_with_tor --tor "$PR"
refused sandbox_off_projects_only
# A list named by a switch could be a Tor chat: without the sandbox only the project's ordinary list is used.
rm -f "$PR/output/list"; LOKAL_SANDBOX=off LOKAL_LIST=tor DO='(cd "$XDG_DATA_HOME/opencode" && pwd -P; readlink opencode.db blobs) > output/list' ag "$PR"
[ "$(cat "$PR/output/list" 2>/dev/null)" = "$(printf "$PR/.sessions/%s\n" off/data/opencode data/opencode/opencode.db data/opencode/blobs)" ]; verdict $? sandbox_off_ordinary_list
# Of what a sandboxed session left, only the chats come along: no undo store, cache, sign-in or outside setting. The rest stays where it is, for the sandbox.
D="$PR/.sessions/data/opencode"; mkdir -p "$D/snapshot/a/b" "$PR/.sessions/cache/opencode" "$PR/.sessions/off/cache"
printf '[core]\n\tfsmonitor = /usr/bin/true\n' > "$D/snapshot/a/b/config"; for f in "$D/auth.json" "$PR/.sessions/data/brain-search.db" "$PR/.sessions/cache/opencode/x" "$PR/.sessions/tmp/x" "$PR/.sessions/off/cache/x"; do echo x > "$f"; done
GOAL=plugin:006f00700065006e0063006f00640065002e0067006f0061006c:session:ses_mine
store() { rm -f "$D"/opencode.db*; mkdir -p "$PR/.sessions/off"; touch "$PR/.sessions/off/mark"; { for t in credential account account_state control_account env_secret workspace automation schedule permission; do echo "CREATE TABLE $t (id); INSERT INTO $t VALUES ('$t');"; done
  echo "CREATE TABLE kv (key); INSERT INTO kv VALUES ('wellknown:sources'), ('machines:x'), ('$GOAL'), ('migration.v1-v2'); CREATE TABLE session_v2 (id); INSERT INTO session_v2 VALUES ('ses_mine'); $1"; } | sqlite3 "$D/opencode.db" >/dev/null; }
store; LOKAL_SANDBOX=off DO='{ find -L "$XDG_DATA_HOME" "$XDG_CACHE_HOME" "$TMPDIR" "$PIP_CACHE_DIR" "$npm_config_cache" -type f; for t in credential account account_state control_account env_secret workspace automation schedule permission kv session_v2; do sqlite3 "$XDG_DATA_HOME/opencode/opencode.db" "SELECT * FROM $t ORDER BY 1"; done; echo "$OPENCODE_CONFIG_CONTENT" | grep -o "\"automations\":false"; } > output/list 2>/dev/null' ag "$PR"
[ "$(cat "$PR/output/list")" = "$(printf '%s\n' "$PR/.sessions/off/data/opencode/opencode.db" automation schedule permission migration.v1-v2 "$GOAL" ses_mine '"automations":false')" ] && [ -e "$D/snapshot/a/b/config" ] && [ -e "$D/auth.json" ]; verdict $? sandbox_off_only_the_chats
# untouched <name> <agent.sh args>: refused, and nothing was deleted before it.
untouched() { refused "$@"; [ "$(sqlite3 "$D/opencode.db" 'SELECT count(*) FROM session_v2, kv' 2>/dev/null)" = 4 ] && [ -e "$PR/.sessions/off/mark" ]; verdict $? "$1 deletes nothing"; }
store "CREATE TRIGGER t AFTER INSERT ON session_v2 BEGIN INSERT INTO credential VALUES (2); END;"; untouched sandbox_off_store_with_trigger "$PR"
for t in credential kv; do store "ALTER TABLE $t RENAME TO was; CREATE VIRTUAL TABLE $t USING fts5(key); INSERT INTO $t SELECT * FROM was;"; refused "sandbox_off_store_virtual $t" "$PR"; done
store; HELD=1 untouched sandbox_off_browser_of_another_session "$PR"
tail -f "$D/opencode.db" > /dev/null & pid=$!; sleep 0.3; untouched sandbox_off_store_in_use "$PR"
LOKAL_SANDBOX=off ag_said "$PR" | grep -q 'this project is open in another window. Close it first'; verdict $? sandbox_off_store_in_use_says_so; kill $pid; wait $pid 2>/dev/null
# Planned tasks are paused, and a task's waiting message is no longer known as one: OpenCode answers that by itself at its start. A chat's own permissions would come after the refusals.
tasks() { echo "DROP TABLE automation; DROP TABLE schedule; DROP TABLE session_v2; CREATE TABLE session_v2 (id, permission); INSERT INTO session_v2 VALUES ('ses_mine', '[]');
  CREATE TABLE automation (id, status, last_message_id $1); CREATE TABLE schedule (id, Status, last_message_id); INSERT INTO automation (id, status) VALUES (1, 'active'), (2, 'done'); INSERT INTO schedule VALUES (3, 'active', 'm');"; }
store "$(tasks) UPDATE automation SET last_message_id = 'm';"; LOKAL_SANDBOX=off DO=: ag "$PR"
[ "$(for t in automation schedule session_v2; do sqlite3 "$D/opencode.db" "SELECT * FROM $t"; done | xargs)" = "1|paused| 2|done| 3|paused| ses_mine|" ]; verdict $? sandbox_off_tasks_paused
for c in "AS ('m')" "NOT NULL ON CONFLICT IGNORE DEFAULT 'm'"; do store "$(tasks "$c")"; untouched "sandbox_off_store_keeps_the_link $c" "$PR"; done
# A rule of the store that starts a program (edit() of the sqlite3 tool) when its rows change. The sqlite3 of newer macOS versions allows none by itself.
E=$(tmpd) || exit 1; printf '#!/bin/bash\ntouch "%s/ran"\n' "$E" > "$E/edit"; chmod +x "$E/edit"
store "$(tasks)
.dbconfig defensive off
PRAGMA writable_schema = 1; UPDATE sqlite_master SET sql = replace(sql, 'last_message_id )', 'last_message_id, CHECK(edit(status, ''$E/edit'') IS NOT ''zz''))') WHERE name = 'automation';"
grep -q 'CHECK(edit' "$D/opencode.db"; verdict $? sandbox_off_store_rule_is_planted
refused sandbox_off_store_with_a_rule "$PR"; [ ! -e "$E/ran" ]; verdict $? sandbox_off_store_rule_not_run; rm -rf "$E"
# An index that names another column than it was made of: a goal would still be found as an outside setting.
store "DROP TABLE kv; CREATE TABLE kv (key, was); INSERT INTO kv VALUES ('$GOAL', 'wellknown:sources'); CREATE INDEX i ON kv (was);
.dbconfig defensive off
PRAGMA writable_schema = 1; UPDATE sqlite_master SET sql = 'CREATE INDEX i ON kv (key)' WHERE name = 'i';"
found() { sqlite3 "$D/opencode.db" "SELECT count(*) FROM kv WHERE key = 'wellknown:sources'"; }
was=$(found); LOKAL_SANDBOX=off DO=: ag "$PR"; [ "$was $(found)" = "1 0" ]; verdict $? sandbox_off_store_index_made_again
# Two windows at the same moment: the other one holds the store when lsof has looked already. And a check that cannot run is no "nobody has it open".
says() { local rule=$1; shift; LOKAL_SANDBOX=off PATH="$PR/output/bin:$PATH" TOR_BROWSER=/usr/bin/true EGO_RUNNING=0 LOG="$PR/output/started" sandbox-exec -p "(version 1)(allow default)(deny $rule)" "$ROOT/scripts/agent.sh" "$PR" </dev/null 2>&1 | grep -q "$1"; }
store; python3 -I -c 'import sqlite3, sys, time; d = sqlite3.connect(sys.argv[1], isolation_level=None); d.execute("BEGIN IMMEDIATE"); print(flush=True); time.sleep(60)' "$D/opencode.db" > "$PR/output/held" & pid=$!
until [ -s "$PR/output/held" ]; do sleep 0.1; done
says process-info-pidfdinfo 'this project is open in another window. Close it first'; verdict $? sandbox_off_store_locked_says_so; kill $pid; wait $pid 2>/dev/null
for r in 'process-exec (literal "/usr/sbin/lsof")' process-info-listpids; do says "$r" 'cannot check whether'; verdict $? "sandbox_off_no_lsof $r"; done
echo x > "$D/opencode.db-journal"; refused sandbox_off_store_with_journal "$PR"; [ "$(cat "$D/opencode.db-journal" 2>/dev/null)" = x ]; verdict $? sandbox_off_journal_not_used; rm -f "$D/opencode.db-journal"
echo x > "$D/opencode.db"; refused sandbox_off_store_unreadable "$PR"; rm -f "$D/opencode.db"
for l in data/opencode/opencode.db data/opencode/log state/opencode/prompt-history.jsonl; do
  mkdir -p "$PR/.sessions/state/opencode"; ln -s "$OTHER/planted" "$PR/.sessions/$l"; refused "sandbox_off_link $l" "$PR"; rm -f "$PR/.sessions/$l"
done
for l in data state; do mv "$PR/.sessions/$l" "$PR/.sessions/$l.was"; ln -s "$OTHER" "$PR/.sessions/$l"; refused "sandbox_off_link $l" "$PR"; rm -f "$PR/.sessions/$l"; mv "$PR/.sessions/$l.was" "$PR/.sessions/$l"; done
echo keep > "$OTHER/keep"; rm -rf "$PR/.sessions/off"; ln -s "$OTHER" "$PR/.sessions/off"; LOKAL_SANDBOX=off DO=: ag "$PR"; [ "$(cat "$OTHER/keep")" = keep ] && [ ! -L "$PR/.sessions/off" ] && [ ! -e "$OTHER/data" ]; verdict $? sandbox_off_folder_not_through_a_link
rm -f "$OTHER/$p" "$PR/output/left"
LOKAL_SANDBOX=off DO='echo x > "$T"; nohup /bin/sleep 60 >/dev/null 2>&1 & echo $! > output/left' ag "$PR"
left=$(cat "$PR/output/left" 2>/dev/null)
[ -e "$OTHER/$p" ] && [ -n "$left" ] && ! kill -0 "$left" 2>/dev/null; verdict $? sandbox_off_leftovers
# JSON keeps only the last of two equal keys, so the pentest rule and this one must share one list.
perms() { AGENT_DRYRUN=1 "$ROOT/scripts/agent.sh" "$PR-pentest" 2>/dev/null | sed -n 's/^OPENCODE_CONFIG_CONTENT=//p' | python3 -I -c 'import json,sys
def once(pairs):
    assert len(pairs) == len(dict(pairs)), "a key twice"
    return dict(pairs)
c = json.load(sys.stdin, object_pairs_hook=once)
print(*sorted(r["resource"] + "=" + r["effect"] for r in c["permissions"]), *c.get("instructions", []))'; }
[ "$(LOKAL_SANDBOX=off perms)" = "*=allow offensive-*=allow $ROOT/scripts/no-sandbox.md" ] && [ -s "$ROOT/scripts/no-sandbox.md" ] && [ "$(perms)" = "offensive-*=allow" ] &&
  LOKAL_SANDBOX=off AGENT_DRYRUN=1 "$ROOT/scripts/agent.sh" "$PR" 2>/dev/null | grep -q '"action":"external_directory"'; verdict $? sandbox_off_permissions
# OpenCode would load the user's Claude skills, so their two folders stay closed. Made-up home.
FAKEH=$(tmpd) || exit 1; mkdir -p "$FAKEH/.claude/skills" "$FAKEH/.agents/skills"
echo s > "$FAKEH/.claude/skills/s"; echo s > "$FAKEH/.agents/skills/s"; echo s > "$FAKEH/.claude/other"
own() { HOME=$FAKEH LOKAL_SANDBOX=off DO='cat "$HOME/.claude/other" && ! cat "$HOME/.claude/skills/s" && ! cat "$HOME/.agents/skills/s"' ag "$PR"; }
own; plain=$?
for d in claude agents; do mv "$FAKEH/.$d" "$FAKEH/real-$d" && ln -s "real-$d" "$FAKEH/.$d"; done   # as a dotfiles folder does it
own && [ "$plain" = 0 ]; verdict $? sandbox_off_own_skills
rm -rf "$FAKEH"

[ "$fails" -eq 0 ]
