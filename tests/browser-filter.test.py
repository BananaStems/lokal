"""The tracker filter: what it refuses, what it lets through, and that Tor mode never looks a name up itself. No internet."""
import importlib.util
import os
import socket
import subprocess
import sys
import threading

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
r = subprocess.run([sys.executable, PATH, "0", "open"], input=LIST, capture_output=True, text=True, timeout=10)
check(r.returncode == 1 and "tracker list" in r.stderr, "a missing list stops it, so nothing goes out unfiltered")
print("FAILED" if bad else "all passed")
sys.exit(bool(bad))
