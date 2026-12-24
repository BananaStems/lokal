"""The launcher comes back when a project is left, and performance mode is set up once. Usage: python3 tests/one-app.test.py
Works on a copy of the scripts with stand-ins for the session, the model, sudo and pmset: it stops no real process and changes no setting."""
import fcntl, os, pty, re, select, shutil, signal, struct, subprocess, sys, tempfile, termios, threading, time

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
        script(kit + "/scripts/serve.sh", "#!/bin/bash\n[ \"$1\" = --check ] || sleep 8\n")
        script(kit + "/scripts/tor-check", f"#!/bin/bash\n[ ! -e '{d}/tor-down' ] || exit 1\n[ \"$1\" = exit ] && echo 1.2.3.4\nexit 0\n")
        s = open(kit + "/scripts/dash/status.py").read(); assert s.count('EGO_APP = "/Applications/ego lite.app"') == 1
        open(kit + "/scripts/dash/status.py", "w").write(s.replace('EGO_APP = "/Applications/ego lite.app"', 'EGO_APP = "/Applications"'))  # there on every Mac
        script(d + "/bin/pgrep", f"#!/bin/bash\n[ -e '{d}/ego' ]\n")  # ego lite runs when a test says so
            # The session: notes how it was opened, then ends as told.
        script(kit + "/scripts/agent.sh", f"""#!/bin/bash
echo "$* perf=$AGENT_PERF ui=$LOKAL_UI restore=$PERF_RESTORE_LPM_AC $PERF_RESTORE_LPM_BATT" >> '{d}/sessions'
echo "chat=$LOKAL_CHAT list=$LOKAL_LIST ngrok=$LOKAL_NGROK switch=$LOKAL_SWITCH" >> '{d}/opened'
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
    w.leave(); w.home(); check(w.open() and w.read("sessions")[-1].startswith("--tor "), "the switch stays on, and it is explained once"); w.leave(); w.home(); w.type("q"); w.until(None)


def performance():
    w = Lokal("performance", lpm=(0, 1)); w.home(); w.type("p"); time.sleep(.3); w.type("\n")
    check(w.until("quits these apps") and w.until("Example App") and w.until("Go back") and not w.read("quit"), "performance mode first names the apps it quits"); w.type("q")
    check(w.home() and not w.read("quit") and not w.read("sudo") and not w.read("sessions"), "Q there changes nothing"); w.type("\n"); w.until("Go back")
    check(w.open() and "perf=1 ui=1 restore= " in w.read("sessions")[-1] + " " and open(w.lpm).read().split() == ["0", "0"], "performance mode turns Low Power Mode off")
    w.ask("ngrok off ses_p1"); check(w.opened(False, "chat=ses_p1 list= ngrok=off") and "perf=1" in w.read("sessions")[-1] and len(w.read("quit")) == 1 and len(w.read("sudo")) == 1 and open(w.lpm).read().split() == ["0", "0"], "nor does a switch in a chat set it up again")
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


def ngrok():
    """The token is a dummy; nothing here runs ngrok."""
    w = Lokal("ngrok", before=lambda w: script(w.d + "/bin/ngrok", "#!/bin/bash\n")); w.home()
    folder = w.d + "/home/Library/Application Support/Lokal"; f = folder + "/ngrok-token"; one, two = "dummy_token_" + "A1b2" * 5, "dummy-token-" + "Z9y8" * 5
    seen = b""
    def enter(typed):
        nonlocal seen
        w.type("k"); w.until("Cancel"); w.type(typed); time.sleep(.4); w.type("\n"); time.sleep(.5); w.until("\0", .2); seen += w.out
    def saved(): return open(f).read().strip() if os.path.exists(f) else None
    enter("too short!"); check(saved() is None, "what cannot be an ngrok token is refused"); w.type("\x1b"); w.home()
    os.makedirs(folder, exist_ok=True); open(f, "w").write("old\n"); os.chmod(f, 0o644)
    enter("ngrok config add-authtoken " + one); check(saved() == one and os.stat(f).st_mode & 0o777 == 0o600, "K saves the token, also from the pasted ngrok command, for this Mac account only"); w.type("\n"); w.home()
    enter(two); check(saved() == two, "a new one replaces it"); w.type("\n"); w.home()
    check(one.encode() not in seen and two.encode() not in seen and b"A1b2" not in seen and b"*" in seen, "the token is never shown")  # one *: curses sends a run of them as a repeat code
    enter("remove"); check(saved() is None and os.listdir(folder) == [], "remove deletes it, with no copy left"); w.type("\n"); w.home(); w.type("q"); w.until(None)


def tor_switch():
    """Tor on and off from the sidebar of an open chat."""
    w = Lokal("tor-switch"); w.home(); w.open()
    check(w.read("opened") == [f"chat= list= ngrok=on switch={w.kit}/projects/alpha/.sessions/switch"], "a project opens on its last chat, with the place for the sidebar's request")
    w.ask("tor on ses_Ab1"); check(w.until("Go back"), "the first Tor switch shows the Tor page"); w.type("q"); check(w.opened(False, "chat=ses_Ab1 list= ngrok=on"), "going back opens the chat again without Tor")
    w.ask("tor on ses_Ab1"); w.until("Go back"); w.type("\n"); check(w.opened(True, "chat=ses_Ab1 list=open ngrok=on"), "Tor on opens the same chat through Tor, from the list it began in")
    w.leave(); w.home(); w.type("\n"); check(w.opened(True, "chat= list=open ngrok=on"), "leaving keeps Tor on and that list")
    w.wish("tor off ses_Ab1"); w.type("\nyyy"); check(w.until("Keep Tor on"), "Tor off asks first"); w.type("\n"); check(not w.until("SESSION-OPEN", 1), "neither a key from before the question nor Enter answers it")
    w.type("\x1b"); check(w.opened(True, "chat=ses_Ab1 list=open ngrok=on"), "Esc opens the chat again, still through Tor")
    w.ask("tor off new"); w.until("Keep Tor on"); w.type("y"); check(w.opened(False, "chat=new list=open ngrok=on"), "Y turns Tor off, and the start screen comes back as the start screen")
    open(w.d + "/ego", "w").close(); w.ask("tor on ses_Ab1"); check(w.until("closes ego lite") and w.until("Keep Tor off"), "with ego lite open, Tor on says that it closes"); w.type("\x1b")
    check(w.opened(False, "chat=ses_Ab1 list=open ngrok=on"), "Esc keeps Tor off"); w.ask("tor on ses_Ab1"); w.until("Keep Tor off"); w.type("\n"); check(w.opened(True, "chat=ses_Ab1 list=open ngrok=on"), "Enter goes on")
    w.leave(); w.home(); w.type("t"); time.sleep(.3); w.type("t"); time.sleep(.3); w.type("\n"); check(w.opened(True, "chat= list= ngrok=on"), "T goes back to the list of the mode chosen"); w.leave(); w.home(); w.type("q"); w.until(None)


def tor_down():
    """The real start.sh, with a Tor that never connects and a sleep that does not wait."""
    w = Lokal("tor-down", before=lambda w: script(w.d + "/bin/sleep", "#!/bin/bash\n")); w.home(); w.open(); open(w.d + "/tor-down", "w").close()
    w.ask("tor on ses_a1"); w.until("Go back"); w.type("\n"); check(w.until("Tor did not connect", 20) and w.until("Press Enter"), "when Tor does not connect the reason stays on screen"); w.type("\n")
    check(w.home() and len(w.read("sessions")) == 1, "then the launcher comes back, and the chat did not open without Tor")
    os.unlink(w.d + "/tor-down"); w.type("\n"); check(w.opened(True, "chat= list=open ngrok=on"), "Tor is still on there")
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
    check([take(b"tor on new"), take(b"ngrok off ses_" + b"aZ09" * 20)] == [("tor", True, "new"), ("ngrok", False, "ses_" + "aZ09" * 20)] and not os.path.exists(f), "the two forms of a request are read once")
    bad = (b"", b"tor on", b"tor on ses_", b"tor on new\n", b" tor on new", b"tor  on new", b"TOR on new", b"tor on new ses_a", b"wifi on new", b"tor on ../a", b"tor on ses_a-b", b"tor on ses_\xc3\xa9", b"\xff", b"tor on ses_" + b"a" * 81, b"tor on new" + b" " * 9999)
    check([b for b in bad if take(b) or os.path.exists(f)] == [], "anything else is dropped")
    open(kit + "/real", "w").write("tor on new"); os.symlink(kit + "/real", f); check(state.take_request(kit, "a") is None and not os.path.lexists(f) and os.path.exists(kit + "/real"), "so is a link, and what it points to stays")
    os.rename(folder, kit + "/elsewhere"); os.symlink(kit + "/elsewhere", folder); check(take(b"tor on new") is None and os.path.exists(kit + "/elsewhere/switch"), "a linked folder is not looked into"); os.unlink(folder); os.rename(kit + "/elsewhere", folder)
    os.chmod(folder, 0o555); got = state.take_request(kit, "a"); os.chmod(folder, 0o755); check(got is None and os.path.exists(f), "one that cannot be deleted does not count")
    def left(w): os.makedirs(w.kit + "/projects/alpha/.sessions"); open(w.kit + "/projects/alpha/.sessions/switch", "w").write("ngrok off ses_old")
    w = Lokal("requests", before=left); w.home(); w.open(); f = w.kit + "/projects/alpha/.sessions/switch"; gone = not os.path.exists(f); w.leave()
    check(gone and w.home() and len(w.read("sessions")) == 1, "one left from before is dropped when a project opens")
    w.open(); w.ask("ngrok off ses_a1\n"); check(w.home() and len(w.read("sessions")) == 2, "a malformed one leaves the project as usual")
    w.open(); os.mkfifo(f); w.leave(); check(w.home() and len(w.read("sessions")) == 3 and not os.path.lexists(f), "a named pipe does not hold Lokal up"); w.type("q"); w.until(None)


def ngrok_switch():
    """The tokens are dummies, and ngrok is missing at first, then a stand-in."""
    def without(w): w.env["PATH"] = w.d + "/bin:/usr/bin:/bin:/usr/sbin:/sbin"
    w = Lokal("ngrok-switch", before=without); w.home(); w.open(); f = w.d + "/home/Library/Application Support/Lokal/ngrok-token"; one, two = "dummy_token_" + "C3d4" * 5, "dummy-token-" + "X7w6" * 5
    def paste(token): w.until("Leave ngrok off"); w.type(token); time.sleep(.4); w.type("\n")
    w.ask("ngrok on ses_a1"); check(w.until("saved for every project") and w.until("brew install ngrok") and w.until("Save and turn on") and w.until("Leave ngrok off"), "ngrok on without a token opens the token box"); w.type("\x1b")
    check(w.opened(False, "chat=ses_a1 list= ngrok=off") and not os.path.exists(f), "Esc opens the chat again with ngrok off and nothing saved")
    w.ask("ngrok on ses_a1"); paste(one); check(w.opened(False, "chat=ses_a1 list= ngrok=off") and open(f).read().strip() == one, "without ngrok installed the token is saved and ngrok stays off")
    os.unlink(f); script(w.d + "/bin/ngrok", "#!/bin/bash\n")
    w.ask("ngrok on ses_a1"); paste(one); check(w.opened(False, "chat=ses_a1 list= ngrok=on") and open(f).read().strip() == one, "pasting one saves it and turns ngrok on, with no second question")
    w.ask("ngrok off ses_a1"); check(w.opened(False, "chat=ses_a1 list= ngrok=off") and os.path.exists(f), "ngrok off needs no question and keeps the token")
    w.ask("ngrok on ses_a1"); check(w.until("Leave ngrok off"), "with a token saved ngrok on asks first"); w.type("\n"); check(not w.until("SESSION-OPEN", 1), "Enter there does nothing")
    w.type("\x1b"); check(w.opened(False, "chat=ses_a1 list= ngrok=off"), "Esc leaves it off"); w.ask("ngrok on ses_a1"); w.until("Leave ngrok off"); w.type("y"); check(w.opened(False, "chat=ses_a1 list= ngrok=on"), "Y turns it on")
    w.ask("ngrok off ses_a1"); w.until("SESSION-OPEN"); w.leave(); w.home(); w.type("\n"); check(w.opened(False, "chat= list= ngrok=off"), "off stays off for this run of Lokal"); w.leave(); w.home()
    w.type("k"); w.until("Cancel"); w.type(two); time.sleep(.4); w.type("\n"); w.until("Continue"); w.type("\n"); w.home(); w.type("\n"); check(w.opened(False, "chat= list= ngrok=on") and open(f).read().strip() == two, "until a token is saved with K"); w.leave(); w.home(); w.type("q"); w.until(None)
    check(b"C3d4" not in w.all and b"X7w6" not in w.all and b"*" in w.all, "and no token was ever shown")


def changelog():
    sys.path.insert(0, ROOT + "/scripts"); from dash import state
    text = open(ROOT + "/CHANGELOG.md", encoding="utf-8").read(); found = state.versions(text)
    check(found and text.isascii() and all(notes and re.fullmatch(r"[\d.]+ - \d\d/\d\d/\d{4}", title) for _, title, notes in found), "every version in CHANGELOG.md has a number, a date and notes")
    lines = open(ROOT + "/scripts/dash/tor_explainer.txt", encoding="utf-8").read().splitlines()
    check(len(lines) == 17 and max(map(len, lines)) <= 78 and lines[0] == "Tor mode" and lines[5] == "Limits", "the Tor page fits on one screen")
    check([v[0] for v in found] == sorted({v[0] for v in found}, reverse=True), "newest first, no number twice")


def by_hand():
    """start.sh without the launcher: agent.sh is told to put Low Power Mode back."""
    w = Lokal("by-hand", lpm=(0, 1)); w.home(); w.type("q"); w.until(None)
    subprocess.run([w.kit + "/scripts/start.sh", "projects/alpha"], env={**w.env, "START_TOR": "n", "START_PERF": "y"}, input=b"\n", capture_output=True)
    check(w.read("sessions")[-1:] == ["projects/alpha perf=1 ui= restore=0 1"], "started by hand, the session puts Low Power Mode back itself")


def guard(fn):
    try: fn()
    except Exception as e: check(False, f"{fn.__name__}: {type(e).__name__} {e}")


# curses sends only the letters that changed, so these tests look for text on a cleared line or for what happened on disk.
jobs = [threading.Thread(target=guard, args=(f,)) for f in (switching, widening, loading, tor, tor_switch, tor_down, old_tor, requests, performance, closed_window, making, other_model, folders, updating, ngrok, ngrok_switch, changelog, by_hand)]
try:
    for j in jobs: j.start()
    for j in jobs: j.join(60)
    for j in jobs: j.is_alive() and check(False, "a test did not finish")
finally:
    shutil.rmtree(T, ignore_errors=True)
print("all passed" if results and all(results) else "FAILED", flush=True)
os._exit(0 if results and all(results) else 1)
