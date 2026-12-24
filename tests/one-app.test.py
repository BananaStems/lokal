"""The launcher comes back when a project is left, and performance mode is set up once. Usage: python3 tests/one-app.test.py
Works on a copy of the scripts with stand-ins for the session, the model, sudo and pmset: it stops no real process and changes no setting."""
import fcntl, os, pty, re, select, shutil, struct, subprocess, sys, tempfile, termios, threading, time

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
    def __init__(self, name, lpm=(0, 0)):
        self.d = d = f"{T}/{name}"; self.kit = kit = d + "/my kit"; self.out, self.code = b"", None
        os.makedirs(d + "/bin"); os.makedirs(d + "/home")
        for p in ("alpha", "beta"): os.makedirs(f"{kit}/projects/{p}")
        shutil.copytree(ROOT + "/scripts", kit + "/scripts", symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
        src = open(kit + "/scripts/start.sh").read()
        for line, new in (("pids() {", "pids() { :; }"), ("holder() {", "holder() { :; }"), ("healthy() {", f"healthy() {{ [ ! -e '{d}/loading' ]; }}")):
            src, n = re.subn(r"^" + re.escape(line) + r".*$", lambda m: new, src, flags=re.M)
            assert n == 1, "start.sh changed: this test must not see real processes"
        script(kit + "/scripts/start.sh", src)
        script(kit + "/scripts/serve.sh", "#!/bin/bash\n[ \"$1\" = --check ] || sleep 8\n")
        script(kit + "/scripts/tor-check", "#!/bin/bash\n[ \"$1\" = exit ] && echo 1.2.3.4\nexit 0\n")
            # The session: notes how it was opened, then ends as told.
        script(kit + "/scripts/agent.sh", f"""#!/bin/bash
echo "$* perf=$AGENT_PERF ui=$LOKAL_UI restore=$PERF_RESTORE_LPM_AC $PERF_RESTORE_LPM_BATT" >> '{d}/sessions'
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
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            time.sleep(.2); os.execve(sys.executable, [sys.executable, kit + "/scripts/dash/ui.py", kit], self.env)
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
                if data: self.out += data
                else: self.code = os.waitstatus_to_exitcode(os.waitpid(self.pid, 0)[1])
            if self.code is not None: return want is None
        return False

    def home(self, secs=8): return self.until("COMMANDS", secs) and self.until("STATUS", 3) and not self.until("\0", .3)
    def type(self, keys): os.write(self.fd, keys.encode())
    def open(self, keys="\n"): self.type(keys); return self.until("SESSION-OPEN")
    def leave(self, how=""): self.type(how + "\n")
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
    w.leave(); check(b"\x1b[8;" not in w.out and w.home(), "but only once"); w.type("q"); w.until(None)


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
    w.leave(); w.home(); w.open()
    check("perf=1" in w.read("sessions")[-1] and len(w.read("quit")) == 1 and len(w.read("sudo")) == 1, "a switch neither quits apps nor asks for the password again")
    w.leave(); w.home(); w.type("p"); time.sleep(.3); w.open()
    check("perf= " in w.read("sessions")[-1] and open(w.lpm).read().split() == ["0", "1"], "turning it off puts Low Power Mode back, on battery only")
    w.leave(); w.home(); w.type("p"); time.sleep(.3); w.type("\n"); w.until("Go back"); w.open(); w.leave(); w.home(); n = len(w.read("sudo")); w.type("q")
    check(w.until(None) and w.code == 0 and open(w.lpm).read().split() == ["0", "1"] and len(w.read("sudo")) == n + 1, "so does quitting")


def folders():
    w = Lokal("folders"); w.home(); out = w.kit + "/projects/alpha/output"; os.symlink("/System/Applications/Chess.app", out)
    w.type("o"); time.sleep(.6); check(w.read("finder") == ["-R " + out], "O shows the output folder and never opens what is there")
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


def by_hand():
    """start.sh without the launcher: agent.sh is told to put Low Power Mode back."""
    w = Lokal("by-hand", lpm=(0, 1)); w.home(); w.type("q"); w.until(None)
    subprocess.run([w.kit + "/scripts/start.sh", "projects/alpha"], env={**w.env, "START_TOR": "n", "START_PERF": "y"}, input=b"\n", capture_output=True)
    check(w.read("sessions")[-1:] == ["projects/alpha perf=1 ui= restore=0 1"], "started by hand, the session puts Low Power Mode back itself")


def guard(fn):
    try: fn()
    except Exception as e: check(False, f"{fn.__name__}: {type(e).__name__} {e}")


# curses sends only the letters that changed, so these tests look for text on a cleared line or for what happened on disk.
jobs = [threading.Thread(target=guard, args=(f,)) for f in (switching, widening, loading, tor, performance, folders, by_hand)]
try:
    for j in jobs: j.start()
    for j in jobs: j.join(60)
finally:
    shutil.rmtree(T, ignore_errors=True)
print("all passed" if results and all(results) else "FAILED", flush=True)
os._exit(0 if results and all(results) else 1)
