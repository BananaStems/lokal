"""The launcher comes back when a project is left, and performance mode is set up once. Usage: python3 tests/one-app.test.py [test names]
Works on a copy of the scripts with stand-ins for the session, the model, sudo and pmset: it stops no real process and changes no setting."""
import fcntl, json, os, plistlib, pty, re, select, shutil, signal, struct, subprocess, sys, tempfile, termios, threading, time

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
T = os.path.realpath(tempfile.mkdtemp(prefix="lokal-oneapp-"))
results, lock = [], threading.Lock()


def check(ok, what):
    with lock:
        results.append(bool(ok)); print(("ok   " if ok else "FAIL ") + what, flush=True)


def script(path, text):
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, 0o755)


class Lokal:
    """The launcher in its own copy of the kit and its own pseudo-terminal."""
    def __init__(self, name, lpm=(0, 0), before=None):
        self.d = d = f"{T}/{name}"; self.kit = kit = d + "/my kit"; self.out, self.code, self.all = b"", None, b""
        os.makedirs(d + "/bin"); os.makedirs(d + "/home")
        for p in ("alpha", "beta"): os.makedirs(f"{kit}/projects/{p}")
        shutil.copytree(ROOT + "/scripts", kit + "/scripts", symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
        src = open(kit + "/scripts/start.sh").read()
        for line, new in (("pids() {", f"pids() {{ [ \"$1\" != tor-agent ] || ! p=$(cat '{d}/old-tor' 2>/dev/null) || ! kill -0 \"$p\" 2>/dev/null || echo \"$p\"; }}"), ("holder() {", "holder() { :; }"), ("healthy() {", f"healthy() {{ [ ! -e '{d}/loading' ]; }}")):
            src, n = re.subn(r"^" + re.escape(line) + r".*$", lambda m: new, src, flags=re.M)
            assert n == 1, "start.sh changed: this test must not see real processes"
        script(kit + "/scripts/start.sh", src)
        script(kit + "/scripts/serve.sh", "#!/bin/bash\ncase \"$1\" in --check) exit ;; --has-disk-cache) exit 1 ;; esac\nsleep 8\n")
        script(kit + "/scripts/tor-check", f"#!/bin/bash\n[ ! -e '{d}/tor-down' ] || exit 1\n[ \"$1\" = exit ] && echo 1.2.3.4\nexit 0\n")
        s = open(kit + "/scripts/dash/status.py").read(); assert s.count('EGO_APP = "/Applications/ego lite.app"') == 1
        open(kit + "/scripts/dash/status.py", "w").write(s.replace('EGO_APP = "/Applications/ego lite.app"', 'EGO_APP = "/Applications"'))  # there on every Mac
        s = open(kit + "/scripts/dash/status.py").read(); real = 'PROXY_SETTINGS = "/Library/Preferences/SystemConfiguration/preferences.plist"'; assert s.count(real) == 1
        open(kit + "/scripts/dash/status.py", "w").write(s.replace(real, f'PROXY_SETTINGS = "{d}/proxy.plist"'))  # never this Mac's own
        s = open(kit + "/scripts/dash/status.py").read(); assert s.count("T_FETCH = 0.9,") == 1
        open(kit + "/scripts/dash/status.py", "w").write(s.replace("T_FETCH = 0.9,", "T_FETCH = 9,"))  # with all these launchers at once Tor's answer can take over 0.9 s, and then counts as off for 30 s
        script(d + "/bin/networksetup", f"""#!{sys.executable}
import os, plistlib, sys
open('{d}/proxy-set', 'a').write(' '.join(sys.argv[1:]) + '\\n')
if os.path.exists('{d}/no-admin'): sys.exit(14)
p = plistlib.load(open('{d}/proxy.plist', 'rb'))
for s in p['NetworkServices'].values(): s['Proxies'].update({{k: 0 for k in s['Proxies'] if k.endswith('Enable')}})
plistlib.dump(p, open('{d}/proxy.plist', 'wb'))
""")
        script(d + "/bin/pgrep", f"#!/bin/bash\n[ -e '{d}/ego' ]\n")  # ego lite runs when a test says so
            # The session: notes how it was opened, then ends as told.
        script(kit + "/scripts/agent.sh", f"""#!/bin/bash
echo "$* perf=$AGENT_PERF ui=$LOKAL_UI restore=$PERF_RESTORE_LPM_AC $PERF_RESTORE_LPM_BATT" >> '{d}/sessions'
echo "chat=$LOKAL_CHAT list=$LOKAL_LIST switch=$LOKAL_SWITCH" >> '{d}/opened'
echo "$LOKAL_SANDBOX" >> '{d}/sandbox'
echo SESSION-OPEN; read -r how
case "$how" in kill) printf '\\033[?1003h'; stty -echo raw; kill -9 $$ ;; fail) echo WHY-IT-FAILED; exit 3 ;; esac
""")
        self.lpm = d + "/lpm"; open(self.lpm, "w").write("%d %d" % lpm)
        script(d + "/bin/pmset", f"""#!/bin/bash
read -r ac batt < '{self.lpm}'
case "$1" in -g) printf 'Battery Power:\\n lowpowermode %s\\nAC Power:\\n lowpowermode %s\\n' $batt $ac ;;
-a) echo "$3 $3" > '{self.lpm}' ;; -c) echo "$3 $batt" > '{self.lpm}' ;; -b) echo "$ac $3" > '{self.lpm}' ;; esac
""")
        script(d + "/bin/sudo", f"#!/bin/bash\n[ \"$1\" = -p ] && shift 2\necho \"$*\" >> '{d}/sudo'\nexec \"$@\"\n")
        script(d + "/bin/osascript", f"#!/bin/bash\ncase \"$*\" in *'bundle identifier'*) echo com.example.app ;; *'name of application id'*) echo Example App ;; *) echo \"$*\" >> '{d}/quit' ;; esac\n")
        script(d + "/bin/brew", "#!/bin/bash\necho 'Name Status'; echo 'tor started'\n")
        script(d + "/bin/sysctl", "#!/bin/bash\ncase \"$2\" in hw.memsize) echo 38654705664 ;; *) echo 30720 ;; esac\n")
        script(d + "/bin/launchctl", "#!/bin/bash\n")
        script(d + "/bin/open", f"#!/bin/bash\necho \"$*\" >> '{d}/finder'\n")
        self.env = {**os.environ, "HOME": d + "/home", "PATH": f"{d}/bin:{os.environ['PATH']}", "TERM": "xterm-256color", "LOKAL_BREW": "/nonexistent"}
        for k in ("AGENT_PERF", "LOKAL_UI", "PERF_RESTORE_LPM_AC", "PERF_RESTORE_LPM_BATT"): self.env.pop(k, None)
        script(d + "/bin/curl", f"#!/bin/bash\necho \"$*\" >> '{d}/asked'\n[ -f '{d}/public' ] || exit 22\ncat '{d}/public'\n")
        if before: before(self)
        self.start()

    def start(self, *argv):
        d, kit = self.d, self.kit; self.out, self.code = b"", None
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            signal.signal(signal.SIGINT, signal.SIG_DFL)  # ignored when this test runs in the background
            time.sleep(.2); argv = argv or (sys.executable, kit + "/scripts/dash/ui.py", kit); os.execve(argv[0], argv, self.env)
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))

    def until(self, want, secs=8):
        """True once `want` arrives in what is printed after the last hit. want=None: once Lokal has ended."""
        end = time.time() + secs
        while time.time() < end:
            if want is not None and (i := self.out.find(want.encode())) >= 0:
                self.out = self.out[i + len(want):]
                return True
            if self.code is None and select.select([self.fd], [], [], .05)[0]:
                try: data = os.read(self.fd, 65536)
                except OSError: data = b""
                if data: self.out += data; self.all += data
                else: self.code = os.waitstatus_to_exitcode(os.waitpid(self.pid, 0)[1])
            if self.code is not None: return want is None
        return False

    def screen(self):
        """What the window shows now: curses sends only what changed, so its output is played onto 24 lines."""
        cells, y, x, last = [[" "] * 80 for _ in range(24)], 0, 0, " "
        for m in re.finditer(r"\x1b\][^\x07]*\x07|\x1b\[([?<>=]?)([0-9;]*)[ $]*([@-~])|\x1b[()].|\x1b.|([\r\n\b])|([^\x1b\x00-\x1f])", self.all.decode("utf-8", "replace")):
            mark, args, end, move, ch = m.groups()
            n = 0 if mark or not args else int(args.split(";")[0] or 0)
            if ch or end == "b":
                for c in ch or last * n:
                    if y < 24 and x < 80: cells[y][x], last = c, c
                    x += 1
            elif move: y, x = (y + 1, x) if move == "\n" else (y, 0 if move == "\r" else x - 1)
            elif end == "H": y, x = (int(a or 1) - 1 for a in (args + ";").split(";")[:2])
            elif end == "d": y = (n or 1) - 1
            elif end == "G": x = (n or 1) - 1
            elif end and end in "ABCD": y, x = y + {"A": -1, "B": 1}.get(end, 0) * (n or 1), x + {"C": 1, "D": -1}.get(end, 0) * (n or 1)
            elif end == "X": cells[y][x:x + (n or 1)] = " " * len(cells[y][x:x + (n or 1)])
            elif end == "K": cells[y][x:] = " " * len(cells[y][x:])
            elif end == "J":
                if n == 2: cells = [[" "] * 80 for _ in range(24)]
                else: cells[y][x:] = " " * len(cells[y][x:]); cells[y + 1:] = [[" "] * 80 for _ in cells[y + 1:]]
        return "\n".join("".join(r).rstrip() for r in cells)

    def shows(self, *want, secs=8):
        """True once all of `want` is on the screen. What until() would find is then behind it."""
        end = time.time() + secs
        while not all(t in self.screen() for t in want):
            if time.time() > end or self.code is not None: return False
            self.until("\0", .1)
        self.out = b""
        return True

    def size(self, rows):
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, 80, 0, 0)); self.until("\0", .5)

    def home(self, secs=8): return self.until("COMMANDS", secs) and self.until("STATUS", 3) and not self.until("\0", .3)
    def type(self, keys): os.write(self.fd, keys.encode())
    def open(self, keys="\n"): self.type(keys); return self.until("SESSION-OPEN")
    def leave(self, how=""): self.type(how + "\n")
    def wish(self, text):
        """Write the sidebar's request file."""
        f = self.read("opened")[-1].split(" switch=")[1]; os.makedirs(os.path.dirname(f), exist_ok=True); open(f, "w").write(text)
    def ask(self, text): self.wish(text); self.leave()
    def opened(self, tor, want):
        """A session opens now, in this mode and with these LOKAL_ values."""
        return self.until("SESSION-OPEN") and self.read("sessions")[-1].startswith("--tor ") == tor and self.read("opened")[-1].startswith(want + " ")
    def read(self, f): return open(f"{self.d}/{f}").read().splitlines() if os.path.exists(f"{self.d}/{f}") else []


def switching():
    w = Lokal("switching"); w.home()
    check(w.open() and w.read("sessions")[-1].startswith("projects/alpha "), "Enter opens the first project")
    check("ui=1" in w.read("sessions")[-1], "it asks for the last chat")
    w.leave(); check(w.home() and b"\x1b[?1h" in w.out, "leaving a project brings the launcher back, arrow keys included")
    w.open("\x1bOB\n"); check(w.read("sessions")[-1].startswith("projects/beta "), "another project opens")
    w.leave(); w.home(); w.open(); check(w.read("sessions")[-1].startswith("projects/beta "), "the project just left is still selected")
    w.leave("fail"); check(w.until("WHY-IT-FAILED") and w.until("Press Enter") and not w.until("COMMANDS", 1), "a failure stays on screen")
    w.type("\n"); check(w.home(), "until Enter")
    w.open(); w.leave("kill"); check(w.until("\x1b[?1003l") and w.until("Press Enter"), "after a killed session the mouse reports stop")
    w.type("\n"); check(w.home() and w.open(), "and the launcher works on"); w.leave(); w.home()
    w.type("q"); check(w.until(None) and w.code == 0, "Q quits")


def widening():
    w = Lokal("widening"); w.home(); w.type("\n")
    check(w.until("\x1b[8;40;140t"), "a small window is asked to grow")
    w.until("SESSION-OPEN"); w.leave(); w.home(); w.type("\n"); w.until("SESSION-OPEN", 5)
    w.leave(); check(w.home() and w.all.count(b"\x1b[8;40;140t") == 1, "but only once"); w.type("q"); w.until(None)


def loading():
    w = Lokal("loading"); w.home(); open(w.d + "/loading", "w").close(); w.type("\n")
    w.until("starting the model"); time.sleep(.5); w.type("\x03")
    check(w.home(), "Ctrl-C while the model loads goes back to the launcher"); w.type("q"); w.until(None)


def tor():
    w = Lokal("tor"); w.home(); w.type("t"); time.sleep(.3); w.type("\n")
    check(w.until("Go back"), "Tor is explained first"); check(w.open() and w.read("sessions")[-1].startswith("--tor "), "then the session opens through Tor")
    w.leave(); check(w.shows("Each session gets its own address.", "STATUS") and b"1.2.3.4" not in w.all, "with Tor on the launcher names no address: the next session's is not known yet")
    check(w.open() and w.read("sessions")[-1].startswith("--tor "), "the switch stays on, and it is explained once"); w.leave(); w.home(); w.type("q"); w.until(None)


def performance():
    w = Lokal("performance", lpm=(0, 1)); w.home(); w.type("p"); time.sleep(.3); w.type("\n")
    check(w.until("quits these apps") and w.until("Example App") and w.until("Go back") and not w.read("quit"), "performance mode first names the apps it quits"); w.type("q")
    check(w.home() and not w.read("quit") and not w.read("sudo") and not w.read("sessions"), "Q there changes nothing"); w.type("\n"); w.until("Go back")
    check(w.open() and "perf=1 ui=1 restore= " in w.read("sessions")[-1] + " " and open(w.lpm).read().split() == ["0", "0"], "performance mode turns Low Power Mode off")
    w.ask("tor off ses_p1"); check(w.opened(False, "chat=ses_p1 list=") and "perf=1" in w.read("sessions")[-1] and len(w.read("quit")) == 1 and len(w.read("sudo")) == 1 and open(w.lpm).read().split() == ["0", "0"], "nor does a switch in a chat set it up again")
    w.leave(); w.home(); w.open()
    check("perf=1" in w.read("sessions")[-1] and len(w.read("quit")) == 1 and len(w.read("sudo")) == 1, "a switch neither quits apps nor asks for the password again")
    w.leave(); w.home(); w.type("p"); time.sleep(.3); w.open()
    check("perf= " in w.read("sessions")[-1] and open(w.lpm).read().split() == ["0", "1"], "turning it off puts Low Power Mode back, on battery only")
    w.leave(); w.home(); w.type("p"); time.sleep(.3); w.type("\n"); w.until("Go back"); w.open(); w.leave(); w.home(); n = len(w.read("sudo")); w.type("q")
    check(w.until(None) and w.code == 0 and open(w.lpm).read().split() == ["0", "1"] and len(w.read("sudo")) == n + 1, "so does quitting")


def closed_window():
    """The window is closed in performance mode: the next start puts Low Power Mode back."""
    w = Lokal("closed", lpm=(0, 1)); w.home(); w.type("p"); time.sleep(.3); w.type("\n"); w.until("Go back"); w.open(); first = w.pid, w.fd
    lpm = lambda: open(w.lpm).read().split()
    w.start(); w.home(); w.type("q"); w.until(None); check(lpm() == ["0", "0"], "a second window leaves the performance mode of the first alone")
    os.kill(first[0], 9); os.waitpid(first[0], 0); os.close(first[1]); w.start(); w.home(); w.type("q")
    check(w.until(None) and lpm() == ["0", "1"], "after a closed window the next start puts Low Power Mode back"); n = len(w.read("sudo"))
    w.start(); w.home(); w.type("q"); check(w.until(None) and len(w.read("sudo")) == n, "and asks for the password only once")


def making():
    """A new project, on a Mac whose shell names a language macOS lacks, in a window that is made tiny."""
    w = Lokal("making", before=lambda w: w.env.update(LC_ALL="en_US.utf8")); check(w.home(), "a language setting that macOS lacks does not stop Lokal")
    w.type("n"); w.until("New project name"); w.until("Cancel"); new = w.kit + "/projects/gamma"; os.makedirs(new); open(new + "/plan.txt", "w").write("the newer plan")
    size = lambda rows: (fcntl.ioctl(w.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, 80, 0, 0)), time.sleep(.5), w.until("\0", .2))
    size(5); size(24); check(w.code is None, "nor does a window made tiny while it asks")
    w.type("gamma\n"); check(w.until("already") and open(new + "/plan.txt").read() == "the newer plan", "a project made in the meantime is not overwritten"); w.type("\x1b"); w.home(); w.type("q"); w.until(None)


def other_model():
    sys.path.insert(0, ROOT + "/scripts"); from dash import status
    status.fetch = lambda url: '{"status":"ok"}'; status._out = lambda *a: (1, ""); check(status.model()["state"] == "off", "another program on the model's port is not taken for the model")
    status.fetch = lambda url: None; status._out = lambda *a: (0, "1"); check(status.model()["state"] == "loading", "the AI model that hangs can still be stopped")


def folders():
    w = Lokal("folders"); w.home(); out = w.kit + "/projects/alpha/output"; os.symlink("/System/Applications/Chess.app", out)
    w.type("o"); any(w.read("finder") or time.sleep(.1) for _ in range(50)); check(w.read("finder") == ["-R " + out], "O shows the output folder and never opens what is there")
    brain = w.kit + "/projects/alpha/brain"; os.makedirs(brain); os.unlink(out); os.makedirs(out); os.makedirs(w.kit + "/projects/alpha/.sessions")
    git = lambda d, *a: subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t", *a], capture_output=True, text=True).stdout
    def write(f, text): open(w.kit + "/projects/alpha/" + f, "w").write(text)
    write("brain/INDEX.md", "one"); git(brain, "init", "-q"); git(brain, "add", "-A"); git(brain, "commit", "-qm", "one")
    write("output/report.txt", "report"); write(".sessions/chat", "x"); os.symlink("/etc/hosts", out + "/link"); os.makedirs(w.d + "/my disk")
    to = w.d + "/my disk/Lokal backup/projects/alpha/"
    def back_up(typed): w.type("b"); w.until("Back up projects and brains to"); w.until("Cancel"); w.type(typed + "\n")
    back_up(w.kit); check(not w.until("Backed up to", 1) and not os.path.exists(w.kit + "/Lokal backup"), "a backup into Lokal itself is refused"); w.type("\x1b"); w.home()
    back_up(w.d.replace(" ", "\\ ") + "/my\\ disk"); check(w.until("Backed up to") and w.until("same disk"), "B copies to the folder, and says when it is the same disk"); w.type("\n"); w.home()
    check(open(to + "output/report.txt").read() == "report" and sorted(os.listdir(to)) == ["brain", "output"] and os.listdir(to + "output") == ["report.txt"], "output and brain are there, chats and links are not")
    write("brain/INDEX.md", "two"); git(brain, "commit", "-qam", "two"); git(brain, "pack-refs", "--all"); os.unlink(out + "/report.txt")
    back_up(""); check(w.until("Backed up to"), "the next time Enter is enough"); w.type("\n"); w.home()
    check(git(to + "brain", "log", "--format=%s").split() == ["two", "one"] and git(to + "brain", "status", "--short") == "", "the brain's history is up to date")
    check(os.path.exists(to + "output/report.txt"), "a file deleted here stays in the backup"); shutil.rmtree(w.d + "/my disk")
    back_up(""); check(not w.until("Backed up to", 1) and not os.path.exists(w.d + "/my disk"), "with the drive gone nothing is written"); w.type("\x1b"); w.home(); w.type("q"); w.until(None)


def updating():
    """A made-up public repo with two newer versions, its installer a stand-in that can be told to fail."""
    who = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    def git(d, *a): return subprocess.run(["git", "-C", d, *a], env={**os.environ, **who}, capture_output=True, text=True, check=True).stdout.strip()
    def installer(name): return f"#!/bin/bash\n[ \"${{INSTALL_ANSWERS+set}}\" = set ] && echo \"{name} $INSTALL_DIR\" >> \"$HOME/installed\"\n[ ! -e \"$HOME/slow\" ] || {{ echo HALF-WAY; sleep 20; }}\n[ ! -e \"$HOME/fail\" ]\n"
    old = "# History\n\n## 1.9 - 01/02/2026\n- Ancient note\n"
    new = "# History\n\n## 1.11 - 03/02/2026\n- Zebra note\n\n## 1.10 - 02/02/2026\n- Quokka note\n\n" + old.split("\n\n", 1)[1]
    def repo(w):
        k, pub = w.kit, w.d + "/pub"
        open(k + "/CHANGELOG.md", "w").write(old); script(k + "/install.sh", installer("old")); open(k + "/.gitignore", "w").write("projects/\n__pycache__/\n")
        git(k, "init", "-q", "-b", "stable"); git(k, "add", "-A"); git(k, "commit", "-qm", "1.9")
        git(w.d, "clone", "-q", k, pub); git(k, "remote", "add", "origin", pub); git(k, "fetch", "-q"); git(k, "branch", "-q", "-u", "origin/stable")
        open(pub + "/CHANGELOG.md", "w").write(new); script(pub + "/install.sh", installer("new")); git(pub, "commit", "-qam", "1.11")
    w = Lokal("updating", before=repo); was = git(w.kit, "rev-parse", "HEAD"); now = git(w.d + "/pub", "rev-parse", "HEAD")
    def at(): return git(w.kit, "rev-parse", "HEAD") if not git(w.kit, "status", "--short", "-uno") else "changed files"
    mark = w.kit + "/.git/lokal-update"
    def again(): w.start(); return w.until("Later")
    w.home(); time.sleep(2); check(len(w.read("asked")) == 1 and not w.until("Later", 1), "with GitHub out of reach nothing is said")
    w.type("u"); time.sleep(.5); w.type("v"); check(w.until("Ancient note"), "V shows the version history, and U does nothing yet"); w.type("\n"); w.home(); w.type("q"); w.until(None)

    open(w.d + "/public", "w").write(new); w.start()
    check(w.until("1.11 is ready") and w.until("Zebra note") and w.until("Quokka note") and w.until("Later") and b"Ancient" not in w.out, "a newer version is offered with the notes of every version in between")
    w.type("\n"); time.sleep(.5); check(not w.read("sessions") and at() == was, "Enter there starts nothing"); w.type("\x1b")
    check(w.until("Update to 1.11"), "Esc is later, with a reminder on the main screen"); check(w.open(), "and projects open as before"); w.leave(); w.home()

    w.type("q"); w.until(None); os.makedirs(os.path.dirname(note(w)), exist_ok=True)
    open(note(w), "w").write(json.dumps({"kit": w.kit, "pid": 0, "files": {"x": "1"}, "tracked": []})); w.all = b""; w.start(); w.shows(CHANGED); w.type("x")
    check(w.shows("Update waits") and not w.until("Later", 2), "while changed files wait for an answer, no update is offered")
    w.type("u"); check(w.shows(CHANGED), "U shows them"); w.type("x"); check(w.shows("The update waits") and at() == was, "and does not update"); w.type("\n"); w.home()
    w.type("u"); w.shows(CHANGED); w.type("y"); check(w.shows("1.11 is ready"), "once they are answered the update is offered"); w.type("\x1b"); w.home()

    open(w.d + "/home/fail", "w").close(); w.type("u"); w.until("Later"); w.type("u")
    check(w.until("still on version 1.9") and w.until(None) and w.code != 0 and at() == was and w.read("home/installed") == ["new " + w.kit], "an installer that fails leaves the old version")
    os.rename(w.d + "/home/fail", w.d + "/home/slow"); os.unlink(w.d + "/home/installed"); again(); w.type("u"); half = w.until("HALF-WAY") and at() == now
    for _ in range(4):
        if w.code is None: w.type("\x03"); w.until("\0", .02)  # keep reading: Ctrl-C drops what was printed and not read yet
    check(half and w.until("still on version 1.9") and w.until(None) and at() == was and not os.path.exists(mark), "so does Ctrl-C half way, pressed more than once")
    again(); w.type("u"); half = w.until("HALF-WAY") and at() == now; pid = int(open(mark).read().split()[1])
    r = subprocess.run([w.kit + "/scripts/launch"], env=w.env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    check(half and r.returncode != 0 and "another window" in r.stdout and at() == now, "a second window waits for the update")
    os.kill(pid, 9); w.until(None); half = at() == now; w.start(w.kit + "/scripts/launch")
    check(half and w.until("1.11 is ready") and w.until("Later") and at() == was and not os.path.exists(mark), "after a crash the next launch goes back, and offers it again"); w.type("\x1b"); w.home(); w.type("q"); w.until(None); os.rename(w.d + "/home/slow", w.d + "/home/fail")
    open(w.kit + "/install.sh", "a").write("# mine\n"); again(); w.type("u")
    check(w.until("still on version 1.9") and w.until(None) and git(w.kit, "rev-parse", "HEAD") == was and len(w.read("home/installed")) == 2 and "# mine" in open(w.kit + "/install.sh").read(), "a file changed by hand stops the update and is kept")
    git(w.kit, "checkout", "-q", "install.sh"); os.unlink(w.d + "/home/fail"); again(); w.type("u")
    check(w.until("Press Enter") and at() == now and len(w.read("home/installed")) == 3 and sorted(f for f in os.listdir(w.kit + "/.git") if "lokal" in f) == [], "the update runs the new installer, with no questions")
    w.type("\n"); check(w.home() and not w.until("Later", 2), "then Lokal opens again and offers nothing"); w.type("q"); check(w.until(None) and w.code == 0, "and quits")


def old_token():
    """The token file an older Lokal left. A dummy, in a made-up home folder."""
    token = "dummy_token_" + "A1b2" * 5
    def left(w):
        os.makedirs(w.d + "/home/Library/Application Support/Lokal")
        for end in ("", ".new"): open(w.d + "/home/Library/Application Support/Lokal/ngrok-token" + end, "w").write(token + "\n")  # .new: left by a crash
    w = Lokal("old-token", before=lambda w: w.env.update(START_TOR="n", START_PERF="n")); w.home(); w.type("q"); w.until(None)
    def gone(): return os.listdir(w.d + "/home/Library/Application Support/Lokal") == [] and b"A1b2" not in w.all
    left(w); w.start(w.kit + "/scripts/launch", "projects/alpha"); w.until("SESSION-OPEN"); w.leave(); w.until(None)
    check(gone(), "a token file from an older Lokal goes when a project is opened by name too")
    os.rmdir(w.d + "/home/Library/Application Support/Lokal"); left(w); w.all = b""; w.start(w.kit + "/scripts/launch"); w.home()
    check(gone(), "and once the launcher has opened, and nothing of it is printed")
    check(w.open("k\n") and b"ngrok" not in w.all, "K does nothing, and the launcher shows no ngrok"); w.leave(); w.home(); w.type("q"); w.until(None)


def tor_list():
    """S always opens the ordinary list: a chat from there stays in it, whatever list was open before."""
    w = Lokal("tor-list"); w.home(); w.type("t"); time.sleep(.3); w.type("\n"); w.until("Go back"); w.type("\n"); w.opened(True, "chat= list=")
    w.ask("tor off ses_t1"); w.until("Keep Tor on"); w.type("y"); w.opened(False, "chat=ses_t1 list=tor"); w.leave(); w.home()
    unsandboxed(w); w.ask("tor on ses_o1")
    check(w.opened(True, "chat=ses_o1 list=open"), "after S a Tor switch opens the chat from the ordinary list")
    w.leave(); w.home(); w.type("q"); w.until(None)


def tor_switch():
    """Tor on and off from the sidebar of an open chat."""
    w = Lokal("tor-switch"); w.home(); w.open()
    check(w.read("opened") == [f"chat= list= switch={w.kit}/projects/alpha/.sessions/switch"], "a project opens on its last chat, with the place for the sidebar's request")
    w.ask("tor on ses_Ab1"); check(w.until("Go back"), "the first Tor switch shows the Tor page"); w.type("q"); check(w.opened(False, "chat=ses_Ab1 list="), "going back opens the chat again without Tor")
    w.ask("tor on ses_Ab1"); w.until("Go back"); w.type("\n"); check(w.opened(True, "chat=ses_Ab1 list=open"), "Tor on opens the same chat through Tor, from the list it began in")
    w.leave(); w.home(); w.type("\n"); check(w.opened(True, "chat= list=open"), "leaving keeps Tor on and that list")
    w.wish("tor off ses_Ab1"); w.type("\nyyy"); check(w.until("Keep Tor on"), "Tor off asks first"); w.type("\n"); check(not w.until("SESSION-OPEN", 1), "neither a key from before the question nor Enter answers it")
    w.type("\x1b"); check(w.opened(True, "chat=ses_Ab1 list=open"), "Esc opens the chat again, still through Tor")
    w.ask("tor off new"); w.until("Keep Tor on"); w.type("y"); check(w.opened(False, "chat=new list=open"), "Y turns Tor off, and the start screen comes back as the start screen")
    open(w.d + "/ego", "w").close(); w.ask("tor on ses_Ab1"); check(w.until("closes ego lite") and w.until("Keep Tor off"), "with ego lite open, Tor on says that it closes"); w.type("\x1b")
    check(w.opened(False, "chat=ses_Ab1 list=open"), "Esc keeps Tor off"); w.ask("tor on ses_Ab1"); w.until("Keep Tor off"); w.type("\n"); check(w.opened(True, "chat=ses_Ab1 list=open"), "Enter goes on")
    w.leave(); w.home(); w.type("t"); time.sleep(.3); w.type("t"); time.sleep(.3); w.type("\n"); check(w.opened(True, "chat= list="), "T goes back to the list of the mode chosen"); w.leave(); w.home(); w.type("q"); w.until(None)


def tor_down():
    """The real start.sh, with a Tor that never connects and a sleep that does not wait."""
    w = Lokal("tor-down", before=lambda w: script(w.d + "/bin/sleep", "#!/bin/bash\n")); w.home(); w.open(); open(w.d + "/tor-down", "w").close()
    w.ask("tor on ses_a1"); w.until("Go back"); w.type("\n"); check(w.until("Tor did not connect", 20) and w.until("Press Enter"), "when Tor does not connect the reason stays on screen"); w.type("\n")
    check(w.home() and len(w.read("sessions")) == 1, "then the launcher comes back, and the chat did not open without Tor")
    os.unlink(w.d + "/tor-down"); w.type("\n"); check(w.opened(True, "chat= list=open"), "Tor is still on there")
    w.wish("tor off ses_a1"); w.leave("fail"); w.until("Press Enter"); w.type("\n"); check(w.home() and len(w.read("sessions")) == 2, "a session that fails switches nothing"); w.type("q"); w.until(None)


def old_tor():
    """An earlier Tor session: its agent.sh still tidies up, and stops this project's browser, when its OpenCode has gone."""
    w = Lokal("old-tor"); w.home(); w.type("t"); time.sleep(.3); w.type("\n"); w.until("Go back")
    old = subprocess.Popen(["/bin/bash", "-c", f"trap \"/bin/sleep 2; touch '{w.d}/tidied'\" EXIT; /bin/sleep 60 & echo $! > '{w.d}/old-tor'; wait"])
    threading.Thread(target=old.wait).start()  # as its Terminal window would: a dead program that nobody waits for still counts as running
    while not os.path.exists(w.d + "/old-tor"): time.sleep(.1)
    check(w.open() and os.path.exists(w.d + "/tidied"), "a new Tor session waits until the earlier one has tidied up")
    w.leave(); w.home(); w.type("q"); w.until(None)


def requests():
    """The AI can write the request file too."""
    sys.path.insert(0, ROOT + "/scripts"); from dash import state
    kit = T + "/requests-kit"; folder = kit + "/projects/a/.sessions"; f = folder + "/switch"; os.makedirs(folder)
    def take(data): open(f, "wb").write(data); return state.take_request(kit, "a")
    check([take(b"tor on new"), take(b"tor off ses_" + b"aZ09" * 20)] == [(True, "new"), (False, "ses_" + "aZ09" * 20)] and not os.path.exists(f), "the two forms of a request are read once")
    bad = (b"", b"tor on", b"tor on ses_", b"tor on new\n", b" tor on new", b"tor  on new", b"TOR on new", b"tor on new ses_a", b"wifi on new", b"sandbox off new", b"sandbox off ses_a1", b"ngrok on new", b"ngrok off ses_a1", b"tor on ../a", b"tor on ses_a-b", b"tor on ses_\xc3\xa9", b"\xff", b"tor on ses_" + b"a" * 81, b"tor on new" + b" " * 9999)
    check([b for b in bad if take(b) or os.path.exists(f)] == [], "anything else is dropped")
    open(kit + "/real", "w").write("tor on new"); os.symlink(kit + "/real", f); check(state.take_request(kit, "a") is None and not os.path.lexists(f) and os.path.exists(kit + "/real"), "so is a link, and what it points to stays")
    os.rename(folder, kit + "/elsewhere"); os.symlink(kit + "/elsewhere", folder); check(take(b"tor on new") is None and os.path.exists(kit + "/elsewhere/switch"), "a linked folder is not looked into"); os.unlink(folder); os.rename(kit + "/elsewhere", folder)
    os.chmod(folder, 0o555); got = state.take_request(kit, "a"); os.chmod(folder, 0o755); check(got is None and os.path.exists(f), "one that cannot be deleted does not count")
    def left(w): os.makedirs(w.kit + "/projects/alpha/.sessions"); open(w.kit + "/projects/alpha/.sessions/switch", "w").write("tor off ses_old")
    w = Lokal("requests", before=left); w.home(); w.open(); f = w.kit + "/projects/alpha/.sessions/switch"; gone = not os.path.exists(f); w.leave()
    check(gone and w.home() and len(w.read("sessions")) == 1, "one left from before is dropped when a project opens")
    w.open(); w.ask("tor off ses_a1\n"); check(w.home() and len(w.read("sessions")) == 2, "a malformed one leaves the project as usual")
    w.open(); os.mkfifo(f); w.leave(); check(w.home() and len(w.read("sessions")) == 3 and not os.path.lexists(f), "a named pipe does not hold Lokal up"); w.type("q"); w.until(None)


def changelog():
    sys.path.insert(0, ROOT + "/scripts"); from dash import state
    text = open(ROOT + "/CHANGELOG.md", encoding="utf-8").read(); found = state.versions(text)
    check(found and text.isascii() and all(notes and re.fullmatch(r"[\d.]+ - \d\d/\d\d/\d{4}", title) for _, title, notes in found), "every version in CHANGELOG.md has a number, a date and notes")
    lines = open(ROOT + "/scripts/dash/tor_explainer.txt", encoding="utf-8").read().splitlines()
    check(len(lines) == 15 and max(map(len, lines)) <= 78 and lines[0] == "Tor mode" and lines[5] == "Limits", "the Tor page fits on one screen")
    check([v[0] for v in found] == sorted({v[0] for v in found}, reverse=True), "newest first, no number twice")


def by_hand():
    """start.sh without the launcher: agent.sh is told to put Low Power Mode back."""
    w = Lokal("by-hand", lpm=(0, 1)); w.home(); w.type("q"); w.until(None)
    subprocess.run([w.kit + "/scripts/start.sh", "projects/alpha"], env={**w.env, "START_TOR": "n", "START_PERF": "y"}, input=b"\n", capture_output=True)
    check(w.read("sessions")[-1:] == ["projects/alpha perf=1 ui= restore=0 1"], "started by hand, the session puts Low Power Mode back itself")


def plist(path, services, other={}):
    """The network settings as macOS writes them: the services of the location in use, and of one that is not."""
    every = {**services, **other}
    of = lambda names: {"Network": {"Service": {n: {"__LINK__": "/NetworkServices/" + n} for n in names}}}
    with open(path, "wb") as f:
        plistlib.dump({"CurrentSet": "/Sets/here", "Sets": {"here": of(services), "away": of(other)},
                       "NetworkServices": {n: {"UserDefinedName": n, "Proxies": p} for n, p in every.items()}}, f)


def proxy():
    """A proxy on this Mac that was left on, in made-up network settings with a stand-in for networksetup."""
    on = lambda host, port=9050: {"SOCKSEnable": 1, "SOCKSProxy": host, "SOCKSPort": port}
    web = lambda host: {"HTTPEnable": 1, "HTTPProxy": host, "HTTPPort": 8080}
    pac = lambda url: {"ProxyAutoConfigEnable": 1, "ProxyAutoConfigURLString": url}
    left = lambda w: plist(w.d + "/proxy.plist", {"Wi-Fi": on("127.0.0.1")})
    named = lambda w: w.until("A proxy on this Mac is on") and w.until("Wi-Fi: 127.0.0.1:9050")
    w = Lokal("proxy", before=left)
    check(named(w), "a leftover proxy is named when Lokal opens")
    w.type("\n"); check(not w.until("COMMANDS", 1) and w.read("proxy-set") == [], "Enter does nothing")
    w.type("\x1b"); check(w.home() and w.read("proxy-set") == [], "Esc leaves it on")
    w.open(); w.leave(); check(w.home() and not w.until("A proxy on this Mac", 1), "the one that was kept is not asked about again in this run")
    w.type("q"); check(w.until(None) and w.code == 0, "nor when Lokal quits")
    w = Lokal("proxy-off", before=left); named(w); w.type("y")
    check(w.home() and w.read("proxy-set") == ["-setsocksfirewallproxystate Wi-Fi off"], "Y turns off that one and nothing else"); w.type("q"); w.until(None)
    w = Lokal("proxy-later"); w.home(); w.open(); left(w); w.leave()
    check(named(w), "one that appears during a session is named when the project closes"); w.type("\x1b"); w.home()
    plist(w.d + "/proxy.plist", {"Wi-Fi": on("127.0.0.1", 9999)}); w.type("q")
    check(w.until("127.0.0.1:9999"), "and a new one before Lokal quits"); w.type("\x1b"); check(w.until(None) and w.code == 0, "which it then does")

    def no_admin(w):
        open(w.d + "/no-admin", "w").close()
        plist(w.d + "/proxy.plist", {"Dock\nLAN": {**web("localhost"), "HTTPSEnable": 1, "HTTPSProxy": "::1", "HTTPSPort": 8443, **on("127.0.0.2"), **pac("http://127.0.0.1:8000/p.pac")}})
    w = Lokal("proxy-no-admin", before=no_admin)
    check(w.until("Dock?LAN: localhost:8080"), "a control character in a service's name is not passed to the Terminal"); w.type("y")
    check(w.until("The proxy is still on") and w.until("System Settings") and w.until("Dock?LAN"), "when it cannot be turned off, Lokal says where to do it")
    check(w.read("proxy-set") == [x for k in ("web", "secureweb", "socksfirewall", "auto") for x in (f"-set{k}proxystate Dock", "LAN off")], "each kind has its own networksetup option")
    w.type("\n"); check(w.home(), "and Lokal goes on"); w.type("q")
    check(w.until("A proxy on this Mac"), "one that could not be turned off is asked about again"); w.type("\x1b"); w.until(None)

    sys.path.insert(0, ROOT + "/scripts"); from dash import status
    status.PROXY_SETTINGS = f = T + "/direct.plist"
    for what, p, want in (("localhost", web("localhost"), [("web", "localhost:8080")]), ("::1", on("::1"), [("socksfirewall", "::1:9050")]),
                          ("127.0.0.2", on("127.0.0.2"), [("socksfirewall", "127.0.0.2:9050")]), ("a script on this Mac", pac("http://127.0.0.1:8000/p.pac"), [("auto", "http://127.0.0.1:8000/p.pac")]),
                          ("another computer", {**web("10.0.0.5"), **on("proxy.example.com")}, []), ("a script elsewhere", pac("http://proxy.example.com/p.pac"), []),
                          ("a script in a file", pac("file://localhost/etc/p.pac"), []),
                          ("switched off", {**on("127.0.0.1"), "SOCKSEnable": 0}, [])):
        plist(f, {"Wi-Fi": p}); got = status.local_proxies()
        check(got == [("Wi-Fi", *x) for x in want], f"local_proxies, {what}: {got}")
    plist(f, {"Bad": pac("http://[oops/p.pac"), "Off": {"ProxyAutoConfigURLString": "http://[oops/p.pac"}, "Wi-Fi": on("127.0.0.1")})
    check(status.local_proxies() == [("Wi-Fi", "socksfirewall", "127.0.0.1:9050")], "a malformed script address does not hide the proxy of another service")
    plist(f, {}, other={"Wi-Fi": on("127.0.0.1")}); check(status.local_proxies() == [], "a service of another location is left out")
    open(f, "w").write("not a plist"); broken = status.local_proxies(); os.unlink(f)
    check(broken == [] and status.local_proxies() == [], "a broken or missing file gives nothing")


ASKS, CHANGED = "Open alpha without the sandbox?", "Files of Lokal changed while the sandbox was off"
NAMES = (".git/hooks/x (new)", "scripts/agent.sb", "scripts/new.sh (new)")


def tamper(w):
    """What an AI without the sandbox could leave behind."""
    os.makedirs(w.kit + "/.git/hooks", exist_ok=True)
    for f in (".git/hooks/x", "scripts/new.sh"): open(f"{w.kit}/{f}", "w").write("#!/bin/sh\n")
    open(w.kit + "/scripts/agent.sb", "a").write("(allow default)\n")


def untamper_new(w):
    for f in (".git/hooks/x", "scripts/new.sh"): os.unlink(f"{w.kit}/{f}")


def untamper(w):
    untamper_new(w)
    shutil.copy(ROOT + "/scripts/agent.sb", w.kit + "/scripts/agent.sb")


def note(w): return w.d + "/home/Library/Application Support/Lokal/before-no-sandbox.json"


def unsandboxed(w):
    w.type("s")
    if not w.shows(ASKS): return False
    w.type("y")
    return w.until("SESSION-OPEN") and w.read("sandbox")[-1] == "off"


def no_sandbox():
    w = Lokal("no-sandbox", before=lambda w: w.env.update(LOKAL_SANDBOX="off")); w.home()
    check(w.shows("[S] Open without the sandbox") and w.screen().split("\n")[13].startswith("   [S] Open without the sandbox "), "row 13 offers S")
    w.open(); w.leave(); w.home(); check(w.read("sandbox") == ["on"], "Enter opens in the sandbox, whatever the shell says")
    w.type("syyy"); check(w.shows(ASKS) and not w.until("SESSION-OPEN", 1), "S asks, and keys typed ahead do not answer")
    check("\n  [Y] Open without the sandbox     [ESC] Go back\n" in w.screen(), "both buttons stand there whole")
    w.type("\n"); check(not w.until("SESSION-OPEN", 1), "nor does Enter")
    w.size(20); w.type("y"); check(not w.until("SESSION-OPEN", 1), "nor Y in a window too small for the warning"); w.size(24)
    w.type("\x1b"); check(w.home(), "Esc goes back")
    check(unsandboxed(w), "Y opens without it")
    w.ask("tor on ses_a1"); check(w.shows("Go back") and CHANGED not in w.screen(), "with nothing changed, no page about files"); w.type("q")
    check(w.until("SESSION-OPEN") and w.read("sandbox")[-1] == "on" and not os.path.exists(note(w)), "after a switch the chat is back in the sandbox")
    w.leave(); w.home(); w.open(); check(w.read("sandbox")[-1] == "on", "and so is the next opening"); w.leave(); w.home()
    w.type("t"); time.sleep(.3); n = len(w.read("sandbox")); w.type("s")
    check(w.shows("Turn Tor off first", "it is what blocks direct connections") and not w.until("SESSION-OPEN", 1) and len(w.read("sandbox")) == n, "with Tor on, S is refused"); w.type("\n"); w.home()
    w.type("t"); time.sleep(.3)
    check(unsandboxed(w) and os.path.exists(note(w)), "the files are noted outside the kit before the session")
    tamper(w); w.leave("fail"); w.until("Press Enter"); w.type("\n")
    check(w.shows(CHANGED, *NAMES, "as git itself runs it", "Delete those marked (new)", "git does not track", "[Y] These changes are mine     [ESC] Go on"), "changed files are named after a failed session, with what puts them right")
    w.type("x"); check(w.home() and os.path.exists(note(w)), "any other key goes on, and the note stays")
    w.type("s"); check(w.shows(CHANGED, *NAMES), "S names them again"); w.type("x"); w.shows(ASKS); w.type("y"); w.until("SESSION-OPEN"); w.leave()
    check(w.shows(CHANGED, *NAMES), "another such session does not forget them"); w.type("x"); w.home(); untamper(w)
    check(unsandboxed(w) and CHANGED not in w.screen(), "with the files put back the note goes silently"); tamper(w); w.leave("kill"); w.until("Press Enter"); w.type("\n")
    check(w.shows(CHANGED, *NAMES), "changes are named after a crash"); w.size(20); w.type("y")
    check(w.shows("Make the window bigger") and os.path.exists(note(w)), "a window too small for the page says so, and Y does nothing"); w.size(24); w.shows(CHANGED); w.type("y")
    check(w.home() and not os.path.exists(note(w)), "Y says they are yours, and the note goes"); untamper(w)
    check(unsandboxed(w), "again"); tamper(w); w.ask("tor off ses_a1"); n = len(w.read("sandbox"))
    check(w.shows(CHANGED, "[Y] These changes are mine     [ESC] Back to Lokal", "Any other key goes back to Lokal") and len(w.read("sandbox")) == n, "a switched chat waits for the page"); w.type("y")
    check(w.until("SESSION-OPEN") and w.read("sandbox")[-1] == "on", "Y there opens the chat, in the sandbox"); w.leave(); w.home(); untamper(w)
    check(unsandboxed(w), "again"); tamper(w); w.ask("tor off ses_a1"); n = len(w.read("sandbox")); w.shows(CHANGED); w.type("\x1b")
    check(w.home() and len(w.read("sandbox")) == n and os.path.exists(note(w)), "Esc there goes back to Lokal, without the chat"); untamper(w)
    check(unsandboxed(w), "again")
    for i in range(30): open(f"{w.kit}/CHANGE{i:02}\x1b[2J", "w").close()
    open(w.kit + "/scripts/zzz", "w").close()
    w.leave(); check(w.shows(CHANGED, "scripts/zzz (new)", "CHANGE00?[2J (new)", "and 20 more.", "(new)", "[ESC] Go on"), "a long list fits the page, names made safe, those in scripts first"); w.type("y"); w.home(); w.type("q"); w.until(None)


def no_sandbox_left():
    """The window closes during a session without the sandbox: the next launch compares."""
    w = Lokal("no-sandbox-left"); w.home(); unsandboxed(w); first = w.pid, w.fd; tamper(w)
    w.start(); check(w.home() and CHANGED not in w.screen() and os.path.exists(note(w)), "a second window leaves the note of the first alone")
    w.type("s"); check(w.shows("Another window") and not w.until("SESSION-OPEN", 1), "and opens nothing without the sandbox meanwhile"); w.type("\n"); w.home(); w.type("q"); w.until(None)
    os.kill(first[0], 9); os.waitpid(first[0], 0); os.close(first[1]); w.all = b""; w.start()
    check(w.shows(CHANGED, *NAMES), "after a closed window the next launch names the files"); w.type("\n"); check(w.home() and os.path.exists(note(w)), "Enter goes on, and the note stays")
    left = w.pid, w.fd; w.all = b""; w.start(); check(w.shows(CHANGED, *NAMES), "a window that went on does not hold the note: the next one names them too"); w.type("x"); w.home(); w.type("q"); w.until(None)
    os.kill(left[0], 9); os.waitpid(left[0], 0); os.close(left[1]); untamper(w)
    w.all = b""; w.start(); check(w.home() and CHANGED not in w.screen() and not os.path.exists(note(w)), "with the files put back the note goes silently")
    w.type("s"); w.shows(ASKS); first = w.pid, w.fd, w.all
    w.all = b""; w.start(); w.home(); check(unsandboxed(w), "a second window opens one while the first still shows the warning"); second = w.pid, w.fd, w.all
    (w.pid, w.fd, w.all), n = first, len(w.read("sandbox")); w.type("y")
    check(w.shows("Another window") and len(w.read("sandbox")) == n, "Y on that old warning opens nothing"); w.type("\n"); w.home(); w.type("q"); w.until(None)
    (w.pid, w.fd, w.all), w.code = second, None; w.leave(); w.home(); w.type("q"); w.until(None)
    for what, text in (("damaged", "{\"kit\": "), ("foreign", "[1, 2]"), ("other kit's", f'{{"kit": "{w.d}/bin", "pid": 0, "files": {{"gone": "1"}}}}')):
        open(note(w), "w").write(text); w.all = b""; w.start(); title = CHANGED if what == "other kit's" else "Lokal cannot check its files"
        check(w.shows(title, "[Y]"), f"a {what} note is not taken for no change"); w.type("x"); w.home(); n = len(w.read("sandbox"))
        w.type("s"); w.shows(title); w.type("x"); w.shows(ASKS); w.type("y")
        check(w.shows("Not opened") and len(w.read("sandbox")) == n and open(note(w)).read().startswith(text[:5]), "and is not written over"); w.type("\n"); w.home(); w.type("q"); w.until(None)
        w.all = b""; w.start(); w.shows(title); w.type("y"); check(w.home() and not os.path.exists(note(w)), "until Y"); w.type("q"); w.until(None)
    w.all = b""; w.start(); w.home(); unsandboxed(w); tamper(w); w.leave(); w.shows(CHANGED); w.type("x"); w.home(); w.type("q"); w.until(None)
    w.all = b""; w.start(); w.shows(CHANGED); first = w.pid, w.fd, w.all
    w.all = b""; w.start(); w.shows(CHANGED); w.type("x"); w.home(); w.type("s"); w.shows(CHANGED); w.type("x"); w.shows(ASKS); w.type("y")
    check(w.until("SESSION-OPEN") and w.read("sandbox")[-1] == "off", "a second window opens one while the first still shows the page"); second = w.pid, w.fd, w.all; theirs = open(note(w)).read()
    (w.pid, w.fd, w.all) = first; w.type("y"); check(w.home() and os.path.exists(note(w)) and open(note(w)).read() == theirs, "Y on that old page leaves the other window's note alone"); w.type("q"); w.until(None)
    (w.pid, w.fd, w.all), w.code = second, None; w.leave(); w.shows(CHANGED); w.type("y"); w.home(); w.type("q"); w.until(None)


def by_launch():
    """scripts/launch with a project: a value in the shell never turns the sandbox off, and a waiting note is said."""
    w = Lokal("by-launch", before=lambda w: w.env.update(LOKAL_SANDBOX="off", START_TOR="n", START_PERF="n")); w.home(); w.type("q"); w.until(None)
    def launch(): w.start(w.kit + "/scripts/launch", "projects/alpha"); ok = w.until("SESSION-OPEN"); said = "Open Lokal in a window of at least 80×24, without a project name.".encode() in w.all; w.leave(); w.until(None); w.all = b""; return ok, said
    w.all = b""; check(launch() == (True, False) and w.read("sandbox")[-1] != "off", "launch projects/x keeps the sandbox on")
    os.makedirs(os.path.dirname(note(w)), exist_ok=True); open(note(w), "w").write("{}")
    check(launch() == (True, True) and os.path.exists(note(w)), "and says that a check waits, then goes on")


def advice():
    sys.path.insert(0, ROOT + "/scripts"); from dash import ui
    kit, tracked = "/Users/me/my kit", ["scripts/a", "scripts/b", "README.md"] + [f"scripts/long-name-{i:02}" for i in range(40)]
    some = ui.change_lines(["scripts/a", "scripts/b (gone)", "scripts/c (new)", ".git/config", "local.env"], kit, tracked)
    was = ui.change_lines(["scripts/a"], kit, tracked, "0123456789abcdef0123456789abcdef01234567")
    check("  git -C '/Users/me/my kit' checkout 0123456789ab -- scripts/a" in was, "the command names the commit from before the session")
    odd = ui.change_lines(["scripts/a"], kit, tracked, "main; rm -rf ~")
    check("  git -C '/Users/me/my kit' checkout HEAD -- scripts/a" in odd, "what is no commit is not passed on")
    check("  git -C '/Users/me/my kit' checkout HEAD -- scripts/a scripts/b" in some and not any("own edits" in l for l in some), "the command names the changed files that git has, and no others")
    check(any("git does not track" in l for l in some) and "Then delete those marked (new)." in some, "one that git does not track is said, and new ones are to be deleted")
    every = ui.change_lines([f"scripts/long-name-{i:02}" for i in range(40)] + [".git/config", "local.env", "x (new)"], kit, tracked)
    check("  git -C '/Users/me/my kit' checkout HEAD -- ." in every and "This also undoes your own edits to Lokal's files." in every, "too many to name: every file, and it says what that costs")
    check(every[1:3] == [".git/config", "scripts/long-name-00"] and "and 32 more." in every and len(every) <= 22 and max(map(len, every)) <= 76, f"12 lines of names and all the advice fit 80x24: {len(every)}")
    far = ui.change_lines(["scripts/a"], "/Users/me/" + "x" * 80, tracked)
    check("  git checkout HEAD -- scripts/a" in far, "a long path is left to the reader")
    none = ui.change_lines(["local.env", "scripts/c (new)"], kit, tracked)
    check(not any(l.startswith("  git") for l in none) and "Delete those marked (new)." in none, "with nothing git can put back there is no command")


def put_back():
    """A real git repo: the command on the page puts the files back, and keeps the owner's own edits."""
    who = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    def git(w, *a): return subprocess.run(["git", "-C", w.kit, *a], env=who, capture_output=True, text=True, check=True).stdout
    def repo(w): git(w, "init", "-q"); git(w, "add", "-A"); git(w, "commit", "-qm", "one"); open(w.kit + "/scripts/dash/art.py", "a").write("# mine\n")
    w = Lokal("put-back", before=repo); w.home(); before = git(w, "rev-parse", "HEAD")[:12]; unsandboxed(w); tamper(w); git(w, "commit", "-qm", "by the AI", "scripts/agent.sb"); w.leave()
    check(w.shows(CHANGED, f"checkout {before} -- scripts/agent.sb"), "the page names the one file git can put back")
    command = next(l for l in w.screen().split("\n") if "checkout" in l).split()
    w.type("x"); w.home(); w.type("q"); w.until(None)
    subprocess.run(command, cwd=w.kit, check=True); untamper_new(w); w.all = b""; w.start()
    check(w.home() and CHANGED not in w.screen() and not os.path.exists(note(w)), "after that command the note goes silently")
    check("# mine" in open(w.kit + "/scripts/dash/art.py").read() and "allow default)\n(allow" not in git(w, "diff", "--cached"), "the owner's own edit stays, and nothing stays staged"); w.type("q"); w.until(None)


def versions():
    """The amber line: only for a version that nobody tried with Lokal. Each program prints its version in its own way."""
    sys.path.insert(0, ROOT + "/scripts"); from dash import status
    d = T + "/versions"; os.makedirs(d); real = status._out
    for oc, ll, want in (("opencode v2.5.1", "llama.cpp 1.2.0", None), ("opencode v2.6.7", "llama.cpp 1.2.0", None), ("opencode v2.5.1", "llama.cpp 13710", None), ("opencode v2.5.1", "llama.cpp 1.2.0-dev", None),
                         ("opencode v2.6.8", "llama.cpp 1.2.0", "OpenCode 2.6.8"), ("opencode v2.5.1", "llama.cpp 1.3.0", "llama.cpp 1.3.0"), ("opencode v2.5.1", "llama.cpp 13999", "llama.cpp 13999"), ("", "", None)):
        status._out = lambda cmd, *a, **k: (0, oc if cmd[0] == "opencode" else ll)
        got = status.version_warning(); check(got is None if want is None else bool(got) and got.startswith(want) and len(got) <= 77, f"{oc}, {ll}: {got}")
    status._out = real
    first = subprocess.run(["bash", "-c", f"{next(l for l in open(ROOT + '/install.sh') if l.startswith('tested_ver()'))}\nTESTED_TXT=$(cat '{ROOT}/scripts/tested-versions'); tested_ver opencode; tested_ver llama.cpp"], capture_output=True, text=True).stdout.split()
    check(first == ["2.5.1", "1.2.0"], f"the installer takes the first version of each: {first}")


def fingerprints():
    sys.path.insert(0, ROOT + "/scripts"); from dash import state
    kit = T + "/print-kit"
    def write(f, text="1"): os.makedirs(os.path.dirname(f"{kit}/{f}"), exist_ok=True); open(f"{kit}/{f}", "w").write(text)
    out = ["projects/a/x", "brain/x", "work/x", "models/x", ".sessions/x", "node_modules/x", "scripts/node_modules/x", ".superpowers/x", ".impeccable/x", ".git/index", ".git/objects/x", ".DS_Store", "scripts/.DS_Store"]
    inside = [".git/config", ".git/hooks/x", "scripts/a.sh", "scripts/work/x", "scripts/dash/__pycache__/x.pyc", "locked", ".git/commondir", ".git/config.worktree"]
    for f in out + inside: write(f)
    for d in ("node_modules", "scripts/node_modules"): inside.append(d)
    os.symlink("/etc/hosts", kit + "/scripts/link"); os.symlink(kit + "/projects", kit + "/scripts/folder"); os.mkfifo(kit + "/scripts/pipe")
    before = state.fingerprint(kit)
    check(sorted(before) == sorted(inside + ["scripts/link", "scripts/folder", "scripts/pipe"]), f"Lokal's own files and no others: {sorted(before)}")
    check(before["scripts/link"] == "link to /etc/hosts" and before["scripts/folder"] == f"link to {kit}/projects", "a link is noted by its target and not followed")
    for f in out: write(f, "2")
    check(state.changed(before, state.fingerprint(kit)) == [], "a change in the folders left out is not named")
    write("scripts/a.sh", "2"); write("scripts/b.sh"); os.unlink(kit + "/.git/hooks/x"); os.chmod(kit + "/locked", 0)
    after = state.fingerprint(kit)
    check(after["locked"] == "unreadable" and state.changed(before, after) == [".git/hooks/x (gone)", "locked", "scripts/a.sh", "scripts/b.sh (new)"], "what changed, came and went is named")
    os.chmod(kit + "/locked", 0o644)
    before = state.fingerprint(kit); os.chmod(kit + "/scripts/a.sh", 0o755); write("tests/node_modules/y/z"); os.symlink("/tmp", kit + "/docs")
    check(state.changed(before, state.fingerprint(kit)) == ["docs (new)", "scripts/a.sh", "tests/node_modules (new)"], "so are permission bits, and a new node_modules as one entry")


def guard(fn):
    try: fn()
    except Exception as e: check(False, f"{fn.__name__}: {type(e).__name__} {e}")


# curses sends only the letters that changed, so these tests look for text on a cleared line or for what happened on disk.
jobs = [threading.Thread(target=guard, args=(f,)) for f in (switching, widening, loading, tor, tor_switch, tor_list, tor_down, old_tor, requests, performance, closed_window, making, other_model, folders, updating, old_token, changelog, by_hand, proxy, no_sandbox, no_sandbox_left, fingerprints, by_launch, advice, put_back, versions) if not sys.argv[1:] or f.__name__ in sys.argv[1:]]
try:
    for j in jobs: j.start()
    for j in jobs: j.join(60)
    for j in jobs: j.is_alive() and check(False, "a test did not finish")
finally:
    shutil.rmtree(T, ignore_errors=True)
print("all passed" if results and all(results) else "FAILED", flush=True)
os._exit(0 if results and all(results) else 1)
