"""The model server runs hidden: it outlives the launcher window and stops only on request. Usage: python3 tests/model-hidden.test.py
Works on a copy of the scripts with another port and alias and a stand-in llama-server, so a real model is never touched."""
import fcntl, os, pty, re, select, shutil, signal, struct, subprocess, sys, tempfile, termios, threading, time, urllib.request

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
T = os.path.realpath(tempfile.mkdtemp(prefix="lokal-model-"))
KIT, BIN = T + "/my kit", T + "/bin"  # a space in the path, as a user may have
START = KIT + "/scripts/start.sh"
ENV = {**os.environ, "HOME": T + "/home", "PATH": BIN + ":" + os.environ["PATH"], "TERM": "xterm-256color",
       "START_TOR": "n", "START_PERF": "n", "LOKAL_BREW": "/nonexistent"}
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
        return b'"ok"' in urllib.request.urlopen("http://127.0.0.1:18080/health", timeout=1).read()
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


def model_ps(field):
    """One ps field of the stand-in model, or ''."""
    for line in subprocess.run(["ps", "-axo", f"{field}=,command="], capture_output=True, text=True).stdout.splitlines():
        if "--alias lokal-selftest" in line and "llama-server" in line.split(None, 1)[1][:13]:
            return line.split()[0]
    return ""


try:
    os.makedirs(BIN); os.makedirs(KIT + "/projects/demo"); os.makedirs(T + "/home")
    shutil.copytree(ROOT + "/scripts", KIT + "/scripts", ignore=shutil.ignore_patterns("__pycache__"))
    for f in ("start.sh", "serve.sh", "dash/status.py"):
        p = f"{KIT}/scripts/{f}"
        script(p, open(p).read().replace("8080", "18080").replace("alias qwen4-heretic", "alias lokal-selftest"))
    put_model()
    script(KIT + "/scripts/agent.sh", f"#!/bin/bash\ntouch '{T}/session'\nexec sleep 600\n")  # stands in for the open session
    script(BIN + "/osascript", f"#!/bin/bash\necho \"$@\" >> '{T}/osascript'\n")
    script(T + "/server.py", "import http.server as h, os\nclass H(h.BaseHTTPRequestHandler):\n"
           f"    def do_GET(s): wait = os.path.exists('{T}/loading'); s.send_response(503 if wait else 200); s.end_headers(); s.wfile.write(b'Loading model' if wait else b'{{\"status\":\"ok\"}}')\n"
           "    def log_message(*a): pass\nh.ThreadingHTTPServer(('127.0.0.1', 18080), H).serve_forever()\n")
    script(BIN + "/llama-server", f"#!/bin/bash\nexec -a llama-server python3 '{T}/server.py' \"$@\"\n")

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

    script(BIN + "/llama-server", "#!/bin/bash\necho 'error: stand-in could not load the model' >&2\nexit 1\n")
    t = time.time()
    r = subprocess.run([START, "projects/demo"], env=ENV, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    check(r.returncode != 0 and "stand-in could not load the model" in r.stderr, "a failed start shows the reason from the log")
    check(time.time() - t < 8, "and does so quickly")
    subprocess.run([START, "projects/demo"], env=ENV, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    check("could not load" in open(T + "/home/Library/Logs/Lokal/model.previous.log").read(), "the log before it is kept")
finally:
    if (p := model_ps("pid")):
        os.kill(int(p), signal.SIGKILL)
    shutil.rmtree(T, ignore_errors=True)
print("FAILED" if failed else "all passed")
sys.exit(1 if failed else 0)
