"""The model server runs hidden: it outlives the launcher window and stops only on request. Usage: python3 tests/model-hidden.test.py
Works on a copy of the scripts with another port and alias and a stand-in llama-server, so a real model is never touched."""
import fcntl, glob, os, pty, re, select, shutil, signal, socket, struct, subprocess, sys, tempfile, termios, threading, time, urllib.request

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
T = os.path.realpath(tempfile.mkdtemp(prefix="lokal-model-"))
KIT, BIN = T + "/my kit", T + "/bin"  # a space in the path, as a user may have
START = KIT + "/scripts/start.sh"
ENV = {**os.environ, "HOME": T + "/home", "PATH": BIN + ":" + os.environ["PATH"], "TERM": "xterm-256color",
       "START_TOR": "n", "START_PERF": "n", "LOKAL_BREW": "/nonexistent"}
with socket.socket() as s: s.bind(("127.0.0.1", 0)); PORT = str(s.getsockname()[1])
ALIAS = f"lokal-hidden-{os.getpid()}-"  # its own, so that two runs at the same time leave each other's model alone
OC = ALIAS + "oc"
failed = 0


def check(ok, what):
    global failed
    failed += not ok
    print(("ok   " if ok else "FAIL ") + what)


def script(path, text):
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, 0o755)


def until(fn, secs):
    end = time.time() + secs
    while time.time() < end:
        if fn():
            return True
        time.sleep(0.2)
    return False


def healthy():
    try:
        return b'"ok"' in urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=1).read()
    except OSError:
        return False


class Window:
    """Runs argv as a Terminal window does: its own pseudo-terminal, 80x24."""
    def __init__(self, *argv):
        self.out, self.open = b"", True
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.execve(argv[0], argv, ENV)
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))
        self.reader = threading.Thread(target=self.read, daemon=True)
        self.reader.start()

    def read(self):
        try:
            while self.open:
                if select.select([self.fd], [], [], 0.2)[0]:
                    self.out += os.read(self.fd, 4096)
        except OSError:
            pass

    def type(self, keys):
        os.write(self.fd, keys)
        time.sleep(1)

    def close(self):
        """What closing the window does: the kernel hangs up everything on that terminal."""
        self.open = False
        self.reader.join()  # macOS blocks a close while another thread is still reading
        os.close(self.fd)
        return os.waitpid(self.pid, 0)[1]


def put_model():
    """Stand-ins for the two model files, at the path serve.sh names."""
    f = KIT + re.search(r'^MODEL="\$ROOT(.*)"', open(KIT + "/scripts/serve.sh").read(), re.M)[1]
    os.makedirs(os.path.dirname(f), exist_ok=True)
    for n in ("00001-of", "00002-of"):
        open(f.replace("00001-of", n), "w").write("x")


def put(name, text):
    open(f"{T}/{name}", "w").write(text)


# How the stand-in ends. With --cache-disk it notes what is in the folder at its start, and at its stop saves the chats that T/chats names, after T/slow seconds.
STOP = f"""import glob, http.server as h, os, signal, sys, time
D = sys.argv[sys.argv.index('--cache-disk') + 1] if '--cache-disk' in sys.argv else None
if D: open('{T}/at-start', 'w').write(' '.join(sorted(os.listdir(D))))
def read(name): return open('{T}/' + name).read() if os.path.exists('{T}/' + name) else ''
def stop(*a):
    time.sleep(float(read('slow') or 0))
    for name in read('chats').split() if D else (): open(D + '/' + name, 'w').write('x')
    os._exit(0)
signal.signal(signal.SIGTERM, stop)
"""
CACHES = T + "/home/Library/Caches/Lokal"; CHATS, NOTE = CACHES + "/chats", CACHES + "/tor-session"


def saved():
    """The chats on disk, whatever folder they are in."""
    return sorted(os.path.basename(f) for f in glob.glob(CHATS + "/*/*"))


def model_args():
    return next((l for l in subprocess.run(["ps", "-axwwo", "command="], capture_output=True, text=True).stdout.splitlines() if l.startswith("llama-server ") and "--alias " + ALIAS in l), "")


class Session:
    """A session of the real start.sh and agent.sh, up to an OpenCode that only waits."""
    def __init__(self, name, tor=False, by="start.sh", **env):
        self.seen = f"{T}/open.{name}"
        if os.path.exists(self.seen): os.remove(self.seen)
        argv = [f"{KIT}/scripts/{by}", *(["--tor"] if tor and by == "agent.sh" else []), "projects/" + name]
        self.p = subprocess.Popen(argv, env={**ENV, "START_TOR": "y" if tor else "n", "EGO_RUNNING": "0", "TOR_BROWSER": "/usr/bin/true", **env},
                                  stdin=subprocess.DEVNULL, stdout=(out := open(f"{T}/out.{name}", "w")), stderr=out, start_new_session=True)
        self.ok = until(lambda: os.path.exists(self.seen) and open(self.seen).read().strip(), 40)
        if not self.ok: print(open(f"{T}/out.{name}").read())

    def leave(self):
        """OpenCode ends, and agent.sh tidies up."""
        os.kill(int(open(self.seen).read()), signal.SIGTERM)
        return self.p.wait(60)

    def crash(self):
        """What a power cut leaves: nobody has tidied up."""
        self.p.kill(); self.p.wait(); os.kill(int(open(self.seen).read()), signal.SIGKILL)


def end(pid):
    os.kill(pid, signal.SIGKILL); until(lambda: not subprocess.run(["ps", "-o", "pid=", "-p", str(pid)], capture_output=True).stdout, 5)


def shutdown():
    """The Mac ends the model, and nobody tidies up."""
    os.kill(int(model_ps("pid")), signal.SIGTERM); until(lambda: not model_ps("pid"), 15)


def stop_model(): subprocess.run([START, "--stop-model"], env=ENV)
def forget(): return subprocess.run([KIT + "/scripts/serve.sh", "--forget-tor-chats"], env=ENV, capture_output=True, text=True)
def serve():
    """serve.sh by itself, until its server answers."""
    subprocess.Popen([KIT + "/scripts/serve.sh"], env=ENV, stdin=subprocess.DEVNULL, stdout=(log := open(T + "/serve.log", "w")), stderr=log, start_new_session=True)
    return until(healthy, 15)


def old_llama():
    a = Session("p1"); args, before = model_args(), model_ps("pid"); a.leave()
    b = Session("demo", tor=True); same = model_ps("pid") == before; note = os.path.lexists(NOTE); b.leave()
    check(a.ok and args and "--cache-disk" not in args, "a llama.cpp without --cache-disk gets no new option")
    check(b.ok and same and not note and model_ps("pid") == before, "a Tor session then writes no note and restarts nothing")
    stop_model()


def on_disk():
    serve(); args = model_args(); keys = os.listdir(CHATS)
    check(len(keys) == 1 and f"--cache-disk {CHATS}/{keys[0]} --cache-disk-max-size 20480 " in args + " ", "one that has it keeps chats on disk, 20 GB at most")
    check(os.path.isdir(args.split("--slot-save-path ")[1].split(" --")[0]), "and the saved starts keep their own folder")
    check(bool(re.fullmatch(r"\d+-\d+-[0-9a-f]{12}", keys[0])) and [os.stat(p).st_mode & 0o777 for p in (CHATS, f"{CHATS}/{keys[0]}")] == [0o700] * 2, "in a folder for this model and version that only you can open")
    put("slow", "12"); put("chats", "long"); t = time.time(); stop_model(); took = time.time() - t; put("slow", "0")
    check(took > 11 and saved() == ["long"], "a stop that takes 12 seconds is waited for")
    serve(); check(os.listdir(CHATS) == keys and open(T + "/at-start").read() == "long", "the chats are still there at the next start"); put("chats", ""); stop_model()
    put("version", "version: 1.1 (build 2)"); serve(); new = os.listdir(CHATS); stop_model()
    check(len(new) == 1 and new != keys and saved() == [], "another version of llama.cpp starts with an empty folder, and the old one is gone")
    os.utime(glob.glob(KIT + "/models/*/*00001-of*")[0], (1, 1)); serve(); newer = os.listdir(CHATS); stop_model()
    check(len(newer) == 1 and newer != new, "so does another model")
    full = "#!/bin/bash\necho 'Filesystem 1024-blocks Used Available Capacity Mounted'\necho '/dev/x 1 1 %d 1%% /'\n"
    script(BIN + "/df", full % (29 << 20)); up = serve(); args = model_args(); stop_model()
    check(up and "--cache-disk" not in args and "less than 30 GB is free, counting what the saved chats already take" in open(T + "/serve.log").read(), "with less than 30 GB free the model starts without it, and its log says why")
    script(BIN + "/df", full % (31 << 20)); serve(); args = model_args(); stop_model(); os.remove(BIN + "/df")
    check("--cache-disk" in args, "with more it is on")


def tor_session():
    put("chats", "normal"); a = Session("p1"); a.leave(); before = model_ps("pid")
    t = Session("demo", tor=True); holder = open(NOTE).read().strip() if os.path.exists(NOTE) else ""
    check(before and t.ok and saved() == ["normal"] and healthy() and model_ps("pid") != before, "before a Tor session the model stops, which saves the open chats, and starts again")
    check(holder == str(t.p.pid), "the note holds the session's process number")
    put("chats", "tor"); code = t.leave()
    check(code != 1 and saved() == ["normal"] and not os.path.lexists(NOTE), "after it the Tor chat is gone from the disk, the normal one is there, and so the note is gone")
    check(not model_ps("pid"), "the model stays stopped")
    put("chats", ""); a = Session("p1"); check(a.ok and healthy() and open(T + "/at-start").read() == "normal", "the next project starts it again"); a.leave(); stop_model()
    # The user closes the Terminal window, and the server needs a moment to save.
    put("chats", "tor"); put("slow", "3"); ENV.update(START_TOR="y", EGO_RUNNING="0", TOR_BROWSER="/usr/bin/true"); os.remove(T + "/open.demo")
    w = Window(START, "projects/demo"); up = until(lambda: os.path.exists(T + "/open.demo"), 30); noted = os.path.exists(NOTE); w.close()
    check(up and noted and until(lambda: not os.path.lexists(NOTE), 20) and saved() == ["normal"], "closing the window deletes the Tor chat too"); put("slow", "0"); ENV["START_TOR"] = "n"
    # agent.sh by hand, and a Tor chat that goes on after Tor was turned off in the sidebar.
    for what, how in (("agent.sh --tor by hand", dict(tor=True, by="agent.sh")), ("a Tor chat that goes on without Tor", dict(LOKAL_LIST="tor"))):
        put("chats", "tor"); serve(); s = Session("demo", **how); noted = os.path.exists(NOTE); s.leave()
        check(noted and saved() == ["normal"] and not os.path.lexists(NOTE), what + " leaves nothing on disk either")


def two_sessions():
    put("chats", ""); a = Session("p1"); before = model_ps("pid"); t = Session("demo", tor=True); put("chats", "tor")
    check(before and t.ok and model_ps("pid") == before and os.path.exists(NOTE), "with another project open a Tor session does not stop the model")
    t.leave(); check(model_ps("pid") == before and os.path.exists(NOTE), "nor does its end")
    key = os.listdir(CHATS)[0]; open(f"{CHATS}/{key}/tor-1", "w").close()  # the server saves a chat too when its memory is full
    t = Session("demo", tor=True); t.leave(); a.leave()
    check(saved() == ["normal"] and not os.path.lexists(NOTE) and not model_ps("pid"), "when that project closes, the chats of both Tor sessions go")
    put("chats", ""); a = Session("p1"); before = model_ps("pid"); t = Session("demo", tor=True); put("chats", "tor"); a.leave()
    check(before and model_ps("pid") == before and os.path.exists(NOTE), "a project that closes first leaves the Tor session its model and its note")
    t.leave(); check(saved() == ["normal"] and not os.path.lexists(NOTE), "and the Tor chat goes when that one closes")
    # A project opened while a Tor session is closing: the model must not be stopped under it.
    put("chats", "tor"); put("slow", "4"); t = Session("demo", tor=True); os.kill(int(open(t.seen).read()), signal.SIGTERM); time.sleep(.5)
    a = Session("p1"); t.p.wait(60); time.sleep(1)
    check(a.ok and healthy() and saved() == ["normal"] and not os.path.lexists(NOTE), "a project opened while a Tor session closes gets a running model"); put("slow", "0"); put("chats", ""); a.leave(); stop_model()


def broken_off():
    for what, pid in (("a dead process number", None), ("the number of another program", os.getpid())):
        t = Session("demo", tor=True); t.crash(); put("chats", "tor"); shutdown(); was = saved()
        if pid: at = os.stat(NOTE); open(NOTE, "w").write(str(pid)); os.utime(NOTE, ns=(at.st_atime_ns, at.st_mtime_ns))
        put("chats", ""); serve(); check(was == ["normal", "tor"] and open(T + "/at-start").read() == "normal" and not os.path.lexists(NOTE), f"after a shutdown, with {what} in the note, serve.sh deletes the Tor chat before the server starts"); stop_model()
    t = Session("demo", tor=True); t.crash(); put("chats", "tor"); shutdown(); put("chats", ""); n = Session("demo", tor=True); at = saved(); n.leave()
    check(was == ["normal", "tor"] and n.ok and at == ["normal"], "so does the next Tor session")
    t = Session("demo", tor=True); note = os.stat(NOTE).st_mtime_ns; put("chats", "tor"); stop_model(); put("chats", ""); serve()
    check(open(T + "/at-start").read() == "normal tor" and os.stat(NOTE).st_mtime_ns == note, "with a live session serve.sh leaves the note alone")
    check(until(lambda: "tor" in saved(), 1), "its chat stays there meanwhile")
    r = forget(); check(r.returncode == 1 and os.path.exists(NOTE) and "tor" in saved(), "nothing is forgotten while a server could still write")
    t.leave(); check(saved() == ["normal"] and not os.path.lexists(NOTE), "and the session's end deletes the chat")


def abnormal():
    """Orders of events in which a Tor chat could stay."""
    # agent.sh is killed, and its OpenCode lives on.
    put("chats", ""); t = Session("demo", tor=True); note = os.stat(NOTE).st_mtime_ns; orphan = int(open(t.seen).read()); t.p.kill(); t.p.wait()
    put("chats", "tor"); a = Session("p1"); check(a.ok and os.path.exists(NOTE) and os.stat(NOTE).st_mtime_ns == note, "an OpenCode that outlives its agent.sh counts as a session: the note stays")
    a.leave(); check(os.path.exists(NOTE) and bool(model_ps("pid")), "also when another project closes")
    stop_model(); put("chats", ""); serve(); check(os.path.exists(NOTE), "also when the model is started again")
    put("chats", "tor-late"); end(orphan); a = Session("p1"); check(a.ok and saved() == ["normal"] and not os.path.lexists(NOTE), "once it has ended, the next start deletes its chats"); a.leave()
    # Two sessions close close together: the Tor one is still tidying up when the other one is done with OpenCode.
    put("chats", ""); a = Session("p1"); t = Session("demo", tor=True); put("chats", "tor")
    real = KIT + "/scripts/start.sh"; src = open(real).read(); assert src.count("lpm_restore; exit 0;") == 1
    script(real, src.replace("lpm_restore; exit 0;", f"[ ! -e '{T}/hold' ] || {{ touch '{T}/held'; sleep 4; }}; exit 0;"))  # as when it asks for the password
    note = os.stat(NOTE).st_mtime_ns; put("hold", ""); os.kill(int(open(t.seen).read()), signal.SIGTERM); held = until(lambda: os.path.exists(T + "/held"), 20); os.remove(T + "/hold")
    kept = os.path.exists(NOTE) and os.stat(NOTE).st_mtime_ns == note and not open(NOTE).read().strip(); alive = t.p.poll() is None; a.leave(); alive = alive and t.p.poll() is None; t.p.wait(60); script(real, src)
    check(held and kept, "a Tor session that closes beside an open one leaves its note without its number, with its time")
    check(alive and saved() == ["normal"] and not os.path.lexists(NOTE), "so the other one deletes the Tor chat, even if the first is still ending")
    # M after a crash.
    put("chats", ""); t = Session("demo", tor=True); t.crash(); put("chats", "tor"); stop_model()
    check(saved() == ["normal"] and not os.path.lexists(NOTE), "M after a crash deletes the Tor chat that the stop has saved")
    put("chats", ""); t = Session("demo", tor=True); put("chats", "tor"); stop_model(); check("tor" in saved() and os.path.exists(NOTE), "M during a Tor session leaves that to its end"); t.leave(); check(saved() == ["normal"], "which does it")
    # A Tor chat carried on without Tor: as at the start of a Tor session, what was open before is saved first.
    put("chats", "before"); serve(); was = model_ps("pid"); s = Session("demo", LOKAL_LIST="tor"); out = open(T + "/out.demo").read(); again = model_ps("pid") != was; put("chats", "tor"); s.leave()
    check(again and saved() == ["before", "normal"] and "It stops when" in out, "a Tor chat that goes on without Tor keeps the chats of before, and the window says that the model stops")
    os.remove(glob.glob(CHATS + "/*/before")[0]); put("chats", ""); serve(); was = model_ps("pid"); s = Session("demo", LOKAL_LIST="tor", LOKAL_SANDBOX="off"); check(s.ok and model_ps("pid") == was and not os.path.exists(NOTE), "without the sandbox no Tor chat is opened, so nothing restarts"); s.leave(); stop_model()
    # A dry run of agent.sh.
    serve(); open(NOTE, "w").write("1"); was = model_ps("pid"); subprocess.run([KIT + "/scripts/agent.sh", "projects/demo"], env={**ENV, "AGENT_DRYRUN": "1"}, stdin=subprocess.DEVNULL, capture_output=True)
    check(was and model_ps("pid") == was and os.path.exists(NOTE), "a dry run stops nothing and deletes nothing"); stop_model()
    # Another window is opening a Tor session: this one says that it waits.
    put("loading", ""); w = subprocess.Popen([START, "projects/demo"], env={**ENV, "START_TOR": "y", "EGO_RUNNING": "0", "TOR_BROWSER": "/usr/bin/true"}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    os.path.exists(T + "/open.demo") and os.remove(T + "/open.demo"); noted = until(lambda: os.path.exists(NOTE), 15)
    n = subprocess.Popen([START, "projects/p1"], env={**ENV, "EGO_RUNNING": "0", "TOR_BROWSER": "/usr/bin/true"}, stdin=subprocess.DEVNULL, stdout=(out := open(T + "/out.wait", "w")), stderr=out, start_new_session=True)
    says = until(lambda: "waiting" in open(T + "/out.wait").read(), 5); os.path.exists(T + "/open.p1") and os.remove(T + "/open.p1"); os.remove(T + "/loading")
    both = until(lambda: all(os.path.exists(f"{T}/open.{p}") for p in ("demo", "p1")), 40); check(noted and says and both, "a window that waits for another one says so, and both open")
    for p, name in ((w, "demo"), (n, "p1")): os.kill(int(open(f"{T}/open.{name}").read()), signal.SIGTERM); p.wait(60)


def linked():
    """~/Library/Caches/Lokal itself is a link: nothing could be deleted there, so nothing is saved there."""
    os.rename(CACHES, T + "/moved"); os.symlink(T + "/moved", CACHES)
    up = serve(); args = model_args(); stop_model(); check(up and "--cache-disk" not in args and "is a link" in open(T + "/serve.log").read(), "with a linked folder above it no chat is saved to disk, and the log says why")
    t = Session("demo", tor=True); check(t.ok and "--cache-disk" not in model_args() and t.leave() != 1 and not os.path.lexists(NOTE), "a Tor session still opens and closes")
    stop_model(); os.remove(CACHES); os.rename(T + "/moved", CACHES)


def only_those():
    """What --forget-tor-chats deletes, and what it refuses."""
    folder = glob.glob(CHATS + "/*")[0]; keep = T + "/keep"; os.mkdir(keep); open(keep + "/file", "w").close()
    def note(): time.sleep(.02); open(NOTE, "w").write("1"); time.sleep(.02)
    note(); os.symlink(keep + "/file", folder + "/link"); os.mkdir(folder + "/sub"); open(folder + "/sub/deep", "w").close(); os.symlink(keep, CHATS + "/linked"); open(CHATS + "/beside", "w").close(); open(CACHES + "/other", "w").close(); open(folder + "/tor", "w").close()
    r = forget(); check(r.returncode == 0 and saved() == ["file", "link", "normal", "sub"] and all(map(os.path.exists, (folder + "/sub/deep", CHATS + "/beside", CACHES + "/other", keep + "/file"))), "only files directly in the folder go, and no link is followed")
    os.remove(folder + "/link"); shutil.rmtree(folder + "/sub"); os.remove(CHATS + "/linked"); os.remove(CHATS + "/beside")
    note(); open(folder + "/tor", "w").close(); os.chflags(folder + "/tor", 2); r = forget(); os.chflags(folder + "/tor", 0)  # 2: locked, as in Finder
    check(r.returncode == 1 and r.stderr and os.path.exists(NOTE), "when one cannot be deleted the note stays, and it ends with 1")
    os.rename(NOTE, T + "/real-note"); os.symlink(T + "/real-note", NOTE); r = forget(); check(r.returncode == 1 and "tor" in saved(), "a note that is a link is refused"); os.remove(NOTE); os.rename(T + "/real-note", NOTE)
    os.rename(CHATS, T + "/elsewhere"); os.symlink(T + "/elsewhere", CHATS); r = forget(); check(r.returncode == 1 and os.path.exists(NOTE) and "tor" in saved(), "so is a folder that is a link")
    up = serve(); check(up and "--cache-disk" not in model_args(), "and the model does not use that folder"); stop_model(); os.remove(CHATS); os.rename(T + "/elsewhere", CHATS)
    check(forget().returncode == 0 and saved() == ["normal"] and forget().returncode == 0, "then it works, also a second time with no note")
    os.mkdir(NOTE); t = subprocess.run([START, "projects/demo"], env={**ENV, "START_TOR": "y"}, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    check(t.returncode == 1 and "Tor" in t.stderr, "a Tor session whose note cannot be written does not open"); os.rmdir(NOTE)


def model_ps(field):
    """One ps field of the stand-in model, or ''."""
    for line in subprocess.run(["ps", "-axo", f"{field}=,command="], capture_output=True, text=True).stdout.splitlines():
        if "--alias " + ALIAS in line and "llama-server" in line.split(None, 1)[1][:13]:
            return line.split()[0]
    return ""


try:
    os.makedirs(BIN); os.makedirs(KIT + "/projects/demo"); os.makedirs(T + "/home")
    shutil.copytree(ROOT + "/scripts", KIT + "/scripts", ignore=shutil.ignore_patterns("__pycache__"))
    for f in ("start.sh", "serve.sh", "dash/status.py"):
        p = f"{KIT}/scripts/{f}"
        script(p, open(p).read().replace("8080", PORT).replace("alias qwen4-heretic", "alias " + ALIAS))
    real = 'PROXY_SETTINGS = "/Library/Preferences/SystemConfiguration/preferences.plist"'
    s = open(KIT + "/scripts/dash/status.py").read(); assert s.count(real) == 1
    script(KIT + "/scripts/dash/status.py", s.replace(real, f'PROXY_SETTINGS = "{T}/proxy.plist"'))  # this Mac's own proxy must not come up
    script(BIN + "/networksetup", "#!/bin/bash\nexit 1\n")
    put_model()
    script(KIT + "/scripts/agent.sh", f"#!/bin/bash\ntouch '{T}/session'\nexec sleep 600\n")  # stands in for the open session
    script(BIN + "/osascript", f"#!/bin/bash\necho \"$@\" >> '{T}/osascript'\n")
    script(T + "/server.py", STOP + "class H(h.BaseHTTPRequestHandler):\n"
           f"    def do_GET(s): wait = os.path.exists('{T}/loading'); s.send_response(503 if wait else 200); s.end_headers(); s.wfile.write(b'Loading model' if wait else b'{{\"status\":\"ok\"}}')\n"
           "    def log_message(*a): pass\nh.ThreadingHTTPServer(('127.0.0.1', int(sys.argv[sys.argv.index('--port') + 1])), H).serve_forever()\n")
    put("version", "version: 1.0 (build 1)"); put("help", "--cache-ram N   set the maximum cache size")
    script(BIN + "/llama-server", f"#!/bin/bash\ncase \"$1\" in --help | --version) cat '{T}/'${{1#--}}; exit ;; esac\nexec -a llama-server python3 '{T}/server.py' \"$@\"\n")

    w = Window(START, "projects/demo")
    check(until(lambda: os.path.exists(T + "/session"), 25) and healthy(), "the model starts and the session opens")
    check(not os.path.exists(T + "/osascript"), "no second Terminal window is opened")
    check(model_ps("tty") == "??", "the model has no terminal")
    w.type(b"\x03")
    check(healthy(), "Ctrl-C in the launcher window leaves the model running")
    w.close()
    check(healthy(), "closing the launcher window leaves the model running")

    before = model_ps("pid")
    os.remove(T + "/session"); open(T + "/loading", "w").close()
    w = Window(START, "projects/demo")
    waits = until(lambda: b"still loading" in w.out, 10); time.sleep(2)
    check(waits and model_ps("pid") == before and not os.path.exists(T + "/session"), "the next start waits while the model is still loading")
    os.remove(T + "/loading")
    check(until(lambda: os.path.exists(T + "/session"), 25) and before != "" and model_ps("pid") == before, "then it uses that one")
    w.close()
    check(healthy(), "closing the window with a session open leaves the model running")

    for name in ("p1", "p2", "p3", "p4", "zebra"):  # curses sends only changed letters, so the last name shares none
        os.makedirs(f"{KIT}/projects/{name}")
    w = Window(sys.executable, KIT + "/scripts/dash/ui.py", KIT)
    check(until(lambda: b"ready" in w.out, 10), "the launcher shows the model as ready")
    hidden = b"zebra" not in w.out
    w.type(b"\x1bOB" * 5)  # Down
    check(hidden and b"zebra" in w.out, "the project list scrolls to the last project")
    w.type(b"m"); w.type(b"\x1b"); time.sleep(1.5)
    check(healthy(), "M then Esc keeps the model")
    w.type(b"m"); w.type(b"\n")
    check(until(lambda: not healthy() and not model_ps("pid"), 15), "M then Enter stops the model")
    w.type(b"q")
    check(w.close() == 0, "the launcher still quits cleanly")

    shutil.move(KIT + "/models", T + "/models"); os.remove(T + "/session")
    script(KIT + "/install.sh", f"#!/bin/bash\necho \"$INSTALL_DIR\" > '{T}/installer'\nmv '{T}/models' \"$INSTALL_DIR/\"\n")
    w = Window(START, "projects/demo")
    asked = until(lambda: b"Download it now?" in w.out, 10)
    w.type(b"n\n")
    check(asked and w.close() != 0 and not os.path.exists(T + "/installer") and not healthy(), "with no model it asks first; no downloads nothing")
    r = subprocess.run([START, "projects/demo"], env=ENV, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    check(r.returncode != 0 and not os.path.exists(T + "/installer"), "nor does a start with nobody to answer")
    w = Window(START, "projects/demo")
    until(lambda: b"Download it now?" in w.out, 10); w.type(b"\n")
    check(until(lambda: os.path.exists(T + "/session"), 25) and healthy() and open(T + "/installer").read().strip() == KIT, "yes runs the installer, then starts the model")
    w.close(); subprocess.run([START, "--stop-model"], env=ENV)

    server = open(BIN + "/llama-server").read(); script(BIN + "/llama-server", "#!/bin/bash\necho 'error: stand-in could not load the model' >&2\nexit 1\n")
    t = time.time()
    r = subprocess.run([START, "projects/demo"], env=ENV, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    check(r.returncode != 0 and "stand-in could not load the model" in r.stderr, "a failed start shows the reason from the log")
    check(time.time() - t < 8, "and does so quickly")
    subprocess.run([START, "projects/demo"], env=ENV, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    check("could not load" in open(T + "/home/Library/Logs/Lokal/model.previous.log").read(), "the log before it is kept")

    # Chats on disk: the real agent.sh, with stand-ins for Tor, its browser, sandbox-exec and OpenCode. start.sh must see none of the real ones.
    script(BIN + "/llama-server", server); shutil.copy(ROOT + "/scripts/agent.sh", KIT + "/scripts/agent.sh")
    src = open(START).read()
    for a, b in (("/Applications/ego lite.app", "/nonexistent"), ("opencode --standalone", OC + " --standalone"), ("9222 9224", "19222 19224")):
        assert a in src, "start.sh changed: this test must not see real processes"; src = src.replace(a, b)
    script(START, src); src = open(KIT + "/scripts/serve.sh").read(); script(KIT + "/scripts/serve.sh", src.replace("opencode --standalone", OC + " --standalone"))
    script(KIT + "/scripts/tor-check", "#!/bin/bash\n"); script(BIN + "/brew", "#!/bin/bash\necho 'tor started'\n"); script(BIN + "/opencode", "#!/bin/bash\n")
    # As the real one: OpenCode runs with the session's mark, so stop-leftovers finds it.
    script(BIN + "/sandbox-exec", f"#!/bin/bash\nfor a in \"$@\"; do case \"$a\" in MARK=*) M=$a ;; esac; done\necho $$ > '{T}/open.'${{PWD##*/}}\n"
           f"exec /usr/bin/sandbox-exec -D \"$M\" -p '(version 1)(allow default)(deny mach-lookup (global-name (param \"MARK\")))' /bin/bash -c \"exec -a '{OC} --standalone' /bin/sleep 600\"\n")
    old_llama()
    put("help", "-cdisk, --cache-disk PATH   directory of the disk prompt cache\n--cache-disk-max-size N")
    for part in (on_disk, tor_session, two_sessions, broken_off, abnormal, linked, only_those):
        try: part()
        except Exception as e: check(False, f"{part.__name__}: {type(e).__name__} {e}")
finally:
    if (p := model_ps("pid")):
        os.kill(int(p), signal.SIGKILL)
    for f in glob.glob(T + "/open.*"):
        if subprocess.run(["ps", "-o", "command=", "-p", pid := open(f).read().strip()], capture_output=True, text=True).stdout.startswith(OC): os.kill(int(pid), signal.SIGKILL)
    shutil.rmtree(T, ignore_errors=True)
print("FAILED" if failed else "all passed")
sys.exit(1 if failed else 0)
