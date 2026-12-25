"""The browser's only way out, and in Tor mode the tools' too (scripts/agent.sh): a SOCKS5 relay that refuses trackers. scripts/tor-browser starts it, sandboxed.
    browser-filter.py <port> open|tor < <hosts file>
The list comes in on stdin, as the sandbox keeps this program out of the home folder. In Tor mode every name goes to Tor unresolved,
and with LOKAL_ROUTE set (scripts/agent.sh) it signs in to Tor under that name, which gives the session a route of its own."""
import os
import socket
import sys
import threading
import time

TOR = ("127.0.0.1", 9050)
IDLE = 600  # seconds, open mode only: a site that hangs must not hold its threads for good
# Trackers seen on Australian sites that the list does not hold.
EXTRA = {"brandmetrics.com", "clarity.ms", "connect.facebook.net", "eu-1-id5-sync.com", "eu-2-id5-sync.com", "eu-3-id5-sync.com", "eu-4-id5-sync.com", "evgnet.com",
         "id5-tech.io", "inside-graph.com", "intentiq.com", "ophan.co.uk", "permutive.app", "permutive.com", "prmutv.co", "riskified.com", "rtbhouse.com", "snap.licdn.com"}


def read_list(lines):
    """Names from a hosts file ("0.0.0.0 name")."""
    names = (line.split("#")[0].split() for line in lines)
    return {n[1].lower() for n in names if len(n) == 2 and "." in n[1]} - {"0.0.0.0", "localhost.localdomain"}


def blocked(host, names):
    """A listed name, or any name under it."""
    parts = host.lower().rstrip(".").split(".")
    return any(".".join(parts[i:]) in names for i in range(len(parts) - 1))


def exactly(s, n):
    data = b""
    while len(data) < n:
        more = s.recv(n - len(data))
        if not more:
            raise OSError("closed")
        data += more
    return data


def pipe(a, b):
    try:
        while data := a.recv(65536):
            b.sendall(data)
    except OSError:
        pass
    for s, how in ((b, socket.SHUT_WR), (a, socket.SHUT_RD)):
        try:
            s.shutdown(how)
        except OSError:
            pass


def serve(c, tor, names):
    up = None
    try:
        c.settimeout(30)
        exactly(c, exactly(c, 2)[1])
        c.sendall(b"\5\0")
        head = exactly(c, 4)
        size = exactly(c, 1) if head[3] == 3 else b""
        raw = exactly(c, size[0] if size else {1: 4, 4: 16}[head[3]])
        port = exactly(c, 2)
        host = raw.decode("ascii") if size else socket.inet_ntop(socket.AF_INET if head[3] == 1 else socket.AF_INET6, raw)
        if head[1] != 1 or blocked(host, names):
            return c.sendall(b"\5\2\0\1" + bytes(6))
        try:
            up = socket.create_connection(TOR if tor else (host, int.from_bytes(port, "big")), 30)
        except OSError:
            return c.sendall(b"\5\4\0\1" + bytes(6))
        if tor:  # Tor speaks the same protocol: pass the request on as it came, its answer goes back the same way
            route = os.environ.get("LOKAL_ROUTE", "").encode()
            up.sendall(b"\5\1\2" if route else b"\5\1\0")
            method = exactly(up, 2)
            if route:  # never on without it: that would be the route other sessions and programs share
                if method != b"\5\2":
                    raise OSError("Tor takes no sign-in")
                up.sendall(b"\1" + bytes([len(route)]) + route + b"\1x")
                if exactly(up, 2) != b"\1\0":
                    raise OSError("Tor refused the sign-in")
            up.sendall(head + size + raw + port)
        else:
            c.sendall(b"\5\0\0\1" + bytes(6))
        for s in (c, up):
            s.settimeout(None if tor else IDLE)   # Tor ends its own streams, and a long download sends nothing our way
        back = threading.Thread(target=pipe, args=(up, c), daemon=True)
        back.start()
        pipe(c, up)
        back.join()
    except (OSError, KeyError, UnicodeDecodeError):
        pass
    finally:
        for s in (c, up):
            if s:
                s.close()


def main():
    names = read_list(sys.stdin) | EXTRA
    if len(names) < 1000 and "--short-list" not in sys.argv:
        sys.exit("the tracker list is missing or broken off")
    s = socket.create_server(("127.0.0.1", int(sys.argv[1])), backlog=200)
    while True:
        try:
            c = s.accept()[0]
        except OSError:  # out of open files: the filter must outlast it, as nothing else gets the tools or the browser out
            time.sleep(0.1)
            continue
        threading.Thread(target=serve, args=(c, sys.argv[2] == "tor", names), daemon=True).start()


if __name__ == "__main__":
    main()
