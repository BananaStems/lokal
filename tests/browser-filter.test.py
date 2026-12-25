"""The tracker filter: what it refuses, what it lets through, and that Tor mode never looks a name up itself. No internet."""
import importlib.util
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = next(p for p in (f"{HERE}/../scripts/browser-filter.py", f"{HERE}/browser-filter.py") if os.path.exists(p))
spec = importlib.util.spec_from_file_location("browser_filter", PATH)
f = importlib.util.module_from_spec(spec)
sys.dont_write_bytecode = True
spec.loader.exec_module(f)
bad = 0


def check(ok, what):
    global bad
    bad += not ok
    print("ok  " if ok else "FAIL", what)


LIST = "# comment\n127.0.0.1 localhost\n0.0.0.0 0.0.0.0\n0.0.0.0 tracker.test # note\n0.0.0.0 ads.shop.test\n"
names = f.read_list(LIST.splitlines())
check(names == {"tracker.test", "ads.shop.test"}, "the list gives names only")
for host, want in (("tracker.test", 1), ("a.b.TRACKER.test.", 1), ("nottracker.test", 0), ("shop.test", 0), ("ads.shop.test", 1), ("test", 0), ("127.0.0.1", 0)):
    check(f.blocked(host, names) == bool(want), f"{host} is {'refused' if want else 'let through'}")


def listener(reply):
    s, seen = socket.create_server(("127.0.0.1", 0)), []

    def run():
        while True:
            c = s.accept()[0]
            seen.append(reply(c))
            c.close()
    threading.Thread(target=run, daemon=True).start()
    return s.getsockname()[1], seen


def ask(port, host, to, send=b"hello"):
    """What the browser would do: connect through the filter and send something."""
    s = socket.create_connection(("127.0.0.1", port), 5)
    s.settimeout(5)
    s.sendall(b"\5\1\0")
    s.recv(2)
    s.sendall(b"\5\1\0\3" + bytes([len(host)]) + host.encode() + to.to_bytes(2, "big"))
    code = f.exactly(s, 10)[1]
    if code:
        return code, b""
    s.sendall(send)
    s.shutdown(socket.SHUT_WR)
    data = b""
    while more := s.recv(4096):
        data += more
    return code, data


def echo(c):
    data = b""
    while more := c.recv(4096):
        data += more
    c.sendall(b"got " + data)
    return data


def start(tor):
    s = socket.create_server(("127.0.0.1", 0))
    threading.Thread(target=lambda: [threading.Thread(target=f.serve, args=(s.accept()[0], tor, names), daemon=True).start() for _ in range(20)], daemon=True).start()
    return s.getsockname()[1]


site, got = listener(echo)
port = start(False)
check(ask(port, "localhost", site) == (0, b"got hello"), "an ordinary address works both ways")
big = os.urandom(900_000)
check(ask(port, "localhost", site, big)[1] == b"got " + big, "a large page arrives whole")
check(ask(port, "x.tracker.test", site)[0] == 2 and len(got) == 2, "a tracker is refused and never contacted")
check(ask(port, "localhost", 1)[0] == 4, "a site that is down gives an error")


def fake_tor(c):
    f.exactly(c, 3)
    c.sendall(b"\5\0")
    n = f.exactly(c, 5)[4]
    host = f.exactly(c, n + 2)[:n].decode()
    c.sendall(b"\5\0\0\1" + bytes(6))
    echo(c)
    return host


tor_port, asked = listener(fake_tor)
f.TOR = ("127.0.0.1", tor_port)
real, looked = socket.getaddrinfo, []
socket.getaddrinfo = lambda h, *a, **k: (looked.append(h), real(h, *a, **k))[1]
port = start(True)
check(ask(port, "news.invalid", 443) == (0, b"got hello") and asked == ["news.invalid"], "Tor mode hands Tor the name")
check(ask(port, "tracker.test", 443)[0] == 2 and len(asked) == 1, "Tor mode refuses trackers too")
check(set(looked) <= {"127.0.0.1"}, "Tor mode looks nothing up itself")

# A session's route: the filter signs in with LOKAL_ROUTE first, and without that it gets no connection.
said = []


def route_tor(method, verdict):
    def reply(c):
        said.append(f.exactly(c, 3))
        c.sendall(b"\5" + method)
        if method == b"\2":
            said.append(f.exactly(c, 12))
            c.sendall(b"\1" + verdict)
        if method == b"\2" and verdict == b"\0":
            said.append(f.exactly(c, 5 + len("news.invalid") + 2))
            c.sendall(b"\5\0\0\1" + bytes(6))
            echo(c)
        else:  # whatever the filter still sends, to Tor that has refused it
            c.settimeout(2)
            try:
                while more := c.recv(4096):
                    said.append(more)
            except OSError:
                pass
    return reply


def browse(port):
    try:
        return ask(port, "news.invalid", 443)
    except OSError:
        return None


REQUEST = b"\5\1\0\3\x0cnews.invalid\x01\xbb"
os.environ["LOKAL_ROUTE"] = "lokal-t1"
port = start(True)
for method, verdict, want, what in ((b"\2", b"\0", [b"\5\1\2", b"\1\x08lokal-t1\1x", REQUEST], "the filter signs in with the session's route, and only then asks"),
                                    (b"\2", b"\1", [b"\5\1\2", b"\1\x08lokal-t1\1x"], "a refused sign-in gives no connection, and nothing is tried without it"),
                                    (b"\xff", b"", [b"\5\1\2"], "nor does a Tor that takes no sign-in"),
                                    (b"\0", b"", [b"\5\1\2"], "nor one that would go on without it")):
    said.clear()
    tor_port, asked = listener(route_tor(method, verdict))
    f.TOR = ("127.0.0.1", tor_port)
    got = browse(port)
    time.sleep(0.2)
    check(said == want and len(asked) <= 1 and (got == (0, b"got hello") if len(want) == 3 else not got or got[0]), what)
del os.environ["LOKAL_ROUTE"]
said.clear()


def plain_tor(c):
    said.append(f.exactly(c, 3))
    c.sendall(b"\5\0")
    said.append(f.exactly(c, len(REQUEST)))
    c.sendall(b"\5\0\0\1" + bytes(6))
    echo(c)


f.TOR = ("127.0.0.1", listener(plain_tor)[0])
check(browse(start(True)) == (0, b"got hello") and said == [b"\5\1\0", REQUEST], "without a route the filter says what it always said")


def slow_tor(c):
    f.exactly(c, 3)
    c.sendall(b"\5\0")
    f.exactly(c, len(REQUEST))
    c.sendall(b"\5\0\0\1" + bytes(6))
    time.sleep(1)
    c.sendall(b"late")


# A command-line tool sends one request and then only listens, for as long as the download takes.
f.IDLE, f.TOR = 0.3, ("127.0.0.1", listener(slow_tor)[0])
s = socket.create_connection(("127.0.0.1", start(True)), 5)
s.settimeout(5)
s.sendall(b"\5\1\0")
s.recv(2)
s.sendall(REQUEST)
check(f.exactly(s, 10)[1] == 0 and s.recv(4) == b"late", "in Tor mode a connection is not cut while the client only listens")
os.environ["LOKAL_ROUTE"] = "lokal-t1"
said.clear()
check(ask(start(False), "localhost", site) == (0, b"got hello") and said == [], "in open mode a route changes nothing")
del os.environ["LOKAL_ROUTE"]
# More connections than it may have open: it waits for some to end, and is still there.
with socket.create_server(("127.0.0.1", 0)) as s:
    free = s.getsockname()[1]
p = subprocess.Popen(["/bin/bash", "-c", 'ulimit -n 32; exec "$0" "$@"', sys.executable, PATH, str(free), "open", "--short-list"], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
p.stdin.write(LIST); p.stdin.close()
for _ in range(50):
    try:
        held = [socket.create_connection(("127.0.0.1", free), 5)]
        break
    except OSError:
        time.sleep(.1)
held += [socket.create_connection(("127.0.0.1", free), 5) for _ in range(60)]
time.sleep(.5)
for s in held:
    s.close()
time.sleep(.5)
try:
    ok = ask(free, "localhost", site) == (0, b"got hello")
except OSError:
    ok = False
check(ok and p.poll() is None, "running out of open files does not end the filter")
p.kill(); p.wait()
r = subprocess.run([sys.executable, PATH, "0", "open"], input=LIST, capture_output=True, text=True, timeout=10)
check(r.returncode == 1 and "tracker list" in r.stderr, "a missing list stops it, so nothing goes out unfiltered")

# scripts/tor-browser itself, on other ports, with a stand-in browser that needs a second to start and answers with its limit of open files.
STAND_IN = r"""
#include <arpa/inet.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <unistd.h>
int main(int c, char **v) { sleep(1); int s = socket(AF_INET, SOCK_STREAM, 0); struct sockaddr_in a = {0}; struct rlimit r; char b[32];
  int y = 1; setsockopt(s, SOL_SOCKET, SO_REUSEADDR, &y, sizeof y); a.sin_family = AF_INET; a.sin_port = htons(atoi(v[4])); a.sin_addr.s_addr = htonl(INADDR_LOOPBACK); getrlimit(RLIMIT_NOFILE, &r); snprintf(b, 32, "%llu", r.rlim_cur);
  if (bind(s, (void *)&a, sizeof a) || listen(s, 5)) return 1; for (;;) { int k = accept(s, 0, 0); write(k, b, strlen(b)); close(k); } }"""
KIT = os.path.realpath(f"{HERE}/..")
signal.signal(signal.SIGINT, signal.default_int_handler)  # ignored when this test runs in the background, and the scripts would inherit that
if not os.path.exists(KIT + "/scripts/tor-browser") or not shutil.which("cc"):
    print("SKIP the start of the browser")
else:
    T = os.path.realpath(tempfile.mkdtemp(prefix="lokal-browser-"))
    try:
        os.makedirs(T + "/kit/scripts"); os.makedirs(T + "/home/Library/Application Support/Lokal/browser"); tb = T + "/kit/scripts/tor-browser"
        for n in ("browser-filter.py", "browser.sb", "browser-open.sb"):
            shutil.copy(f"{KIT}/scripts/{n}", T + "/kit/scripts")
        shutil.copytree(KIT + "/scripts/trackers", T + "/kit/scripts/trackers")
        text = open(KIT + "/scripts/tor-browser").read()
        open(tb, "w").write(text.replace("PORT=9223; FPORT=9225", "PORT=19223; FPORT=19225")); os.chmod(tb, 0o755)
        version = re.search(r"^VERSION=(.*)", text, re.M)[1]
        subprocess.run(["cc", "-w", "-x", "c", "-o", f"{T}/home/Library/Application Support/Lokal/browser/obscura-{version}", "-"], input=STAND_IN, text=True, check=True)
        env = {**os.environ, "HOME": T + "/home"}

        def busy():
            return [p for p in (19223, 19225) if subprocess.run(["lsof", "-nP", f"-iTCP:{p}", "-sTCP:LISTEN"], capture_output=True).stdout]

        def left():
            return subprocess.run(["pgrep", "-f", T], capture_output=True).stdout or busy()

        def run(*a, **k):
            return subprocess.Popen(["/bin/bash", "-c", 'ulimit -Sn 256; "$@"; echo went on', "x", tb, *a, T + "/s", "--open"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        for wait in (0.15, 0.6):  # before the filter answers, and after
            p = run("start"); time.sleep(wait); os.killpg(p.pid, signal.SIGINT); out = p.communicate(timeout=20)[0]; time.sleep(1.2)
            check(not left() and "went on" not in out, f"Ctrl-C {wait} s after the start of the browser leaves nothing running, and ends its caller")
        # The worst moments: as a command ends well before the first program starts; then while one is still starting, so ps does not show its name, and its number is not noted yet.
        for line, press in (('mkdir -p "$SCRATCH" && mkdir "$D" || exit 1', '/bin/sh -c "kill -INT $$"'), ("filter=$!", "kill -INT $$"), ("browser=$!", "kill -INT $$")):
            good = open(tb).read(); assert good.count(f"    {line}\n") == good.count("\nours() {\n") == 1
            open(tb, "w").write(good.replace(f"    {line}\n", f"    {press}; {line}\n").replace("\nours() {\n", "\nours() {\n  return\n")); run("start").communicate(timeout=20); time.sleep(1.2)
            check(not left(), f"nor does Ctrl-C right before {line}"); open(tb, "w").write(good)
        out, err = run("start").communicate(timeout=20)
        check("http://127.0.0.1:19223/mcp" in out and busy() == [19223, 19225], "the next start works" + err)
        s = socket.create_connection(("127.0.0.1", 19223), 5)
        check(int(s.recv(32)) >= 4096, "with room for many connections"); s.close()
        run("stop").communicate(timeout=20)
        check(not busy() and not os.path.exists(T + "/s/browser-open"), "and stop ends both")
    finally:
        for pid in subprocess.run(["pgrep", "-f", T], capture_output=True, text=True).stdout.split():
            os.kill(int(pid), signal.SIGKILL)
        shutil.rmtree(T, ignore_errors=True)
print("FAILED" if bad else "all passed")
sys.exit(bool(bad))
