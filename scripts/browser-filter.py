"""The browser's only way out: a SOCKS5 relay that refuses trackers. scripts/tor-browser starts it, sandboxed.
    browser-filter.py <port> open|tor < <hosts file>
The list comes in on stdin, as the sandbox keeps this program out of the home folder. In Tor mode every name goes to Tor unresolved."""
import socket
import sys
import threading

TOR = ("127.0.0.1", 9050)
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
            up.sendall(b"\5\1\0")
            exactly(up, 2)
            up.sendall(head + size + raw + port)
        else:
            c.sendall(b"\5\0\0\1" + bytes(6))
        for s in (c, up):
            s.settimeout(600)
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
        threading.Thread(target=serve, args=(s.accept()[0], sys.argv[2] == "tor", names), daemon=True).start()


if __name__ == "__main__":
    main()
