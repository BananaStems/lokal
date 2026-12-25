"""Each Tor session signs in to Tor with a name of its own, so it gets a route of its own. Usage: python3 tests/tor-route.test.py
Works on a copy of the kit's scripts in which port 9050 is a stand-in that notes who asks for what. It refuses all but two made-up websites,
and keeps what reaches those, so a name that leaks to a website shows. No Tor, no internet."""
import base64, os, re, shutil, socket, subprocess, sys, tempfile, threading, time

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.makedirs(ROOT + "/work", exist_ok=True)
KIT = tempfile.mkdtemp(prefix="route test ", dir=ROOT + "/work")
failed, ended = 0, {}
asked, direct, web = [], [], []  # (name, host, port) at the stand-in Tor; connections that came past it; what reached the made-up websites
SOCKS_PY = subprocess.run([sys.executable, "-c", "import requests, socks"], capture_output=True).returncode == 0


def check(ok, what):
    global failed
    failed += not ok; print(("ok   " if ok else "FAIL ") + what)


def exactly(c, n):
    data = b""
    while len(data) < n:
        more = c.recv(n - len(data))
        if not more: raise OSError("closed")
        data += more
    return data


# one.invalid sends the visitor on to two.invalid; git.invalid is a repository with one branch.
SITES = {"one.invalid": ("301 Moved\r\nLocation: http://two.invalid/end", ""), "two.invalid": ("200 OK", "hello"),
         "git.invalid": ("200 OK", "1" * 40 + "\trefs/heads/main\n")}


def tor(c):
    """Like Tor, it takes a sign-in when one is offered."""
    with c:
        try:
            c.settimeout(10)
            methods, name = exactly(c, exactly(c, 2)[1]), None
            c.sendall(b"\5\2" if 2 in methods else b"\5\0")
            if 2 in methods:
                name = exactly(c, exactly(c, 2)[1]).decode()
                exactly(c, exactly(c, 1)[0]); c.sendall(b"\1\0")
            kind = exactly(c, 4)[3]
            host = exactly(c, exactly(c, 1)[0]).decode() if kind == 3 else socket.inet_ntop(socket.AF_INET if kind == 1 else socket.AF_INET6, exactly(c, 4 if kind == 1 else 16))
            asked.append((name, host, int.from_bytes(exactly(c, 2), "big")))
            if host not in SITES: return c.sendall(b"\5\5\0\1" + bytes(6))
            c.sendall(b"\5\0\0\1" + bytes(6))
            head = b""
            while b"\r\n\r\n" not in head:
                more = c.recv(4096)
                if not more: return
                head += more
            web.append((host, head.decode("latin-1")))
            status, body = SITES[host]
            c.sendall(f"HTTP/1.1 {status}\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n{body}".encode())
        except OSError:
            pass


def serve(s, then):
    def run():
        while True: threading.Thread(target=then, args=(s.accept()[0],), daemon=True).start()
    threading.Thread(target=run, daemon=True).start()
    return s.getsockname()[1]


def free(n):
    held = [socket.create_server(("127.0.0.1", 0)) for _ in range(n)]
    ports = [s.getsockname()[1] for s in held]
    for s in held: s.close()
    return ports


def own_address():
    """This Mac's own network address: the Tor profile lets a program reach it without Tor, so a tool that ignores the proxy shows up there."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try: s.connect(("10.255.255.255", 9)); return s.getsockname()[0]  # sends nothing
        except OSError: return None


# What the stand-in OpenCode runs, in the session's sandbox. Each tool asks another port, which tells them apart.
TOOLS = """#!/bin/sh
[ "$1" = service ] && exit
env | grep -i -E '^(LOKAL_ROUTE|[a-z_]*proxy)=' > output/seen
[ -n "$ALL_PROXY" ] || exit 0
nc -z -w3 127.0.0.1 @FPORT@ && echo > output/up   # the filter, before anything else
tools() {
  curl -s -m10 http://@HOST@:@CURL@/; echo curl $?
  curl -sk -m10 https://@HOST@:@CURL@/; echo curls $?
  npm view lokal-nothing --registry=http://@HOST@:@NPM@/ --fetch-retries=0 >/dev/null 2>&1; echo npm $?
  "@PYTHON@" -m pip download --no-deps --no-cache-dir --disable-pip-version-check --retries 0 --timeout 10 --dest output --trusted-host @HOST@ --index-url http://@HOST@:@PIP@/simple lokal-nothing >/dev/null 2>&1; echo pip $?
  GIT_TERMINAL_PROMPT=0 git ls-remote http://git.invalid/repo >/dev/null 2>&1; echo git $?
  curl -s -m10 -x socks5h://127.0.0.1:@FPORT@ http://browser.invalid:@BROWSER@/; echo browser $?
}
tools > output/codes
curl -sL -m10 http://one.invalid/ >/dev/null
@REQUESTS@
# The test ends the filter now; then every tool is tried again.
echo > output/first
n=0; while [ ! -e output/dead ] && [ $n -lt 300 ]; do sleep .1; n=$((n+1)); done
tools > output/after
"""
STAND_IN = r"""
#include <arpa/inet.h>
#include <stdlib.h>
#include <sys/socket.h>
#include <unistd.h>
int main(int c, char **v) { int s = socket(AF_INET, SOCK_STREAM, 0), y = 1; struct sockaddr_in a = {0};
  setsockopt(s, SOL_SOCKET, SO_REUSEADDR, &y, sizeof y); a.sin_family = AF_INET; a.sin_port = htons(atoi(v[4])); a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
  if (bind(s, (void *)&a, sizeof a) || listen(s, 5)) return 1; for (;;) close(accept(s, 0, 0)); }"""

try:
    for f in ("scripts", "skills"): shutil.copytree(f"{ROOT}/{f}", f"{KIT}/{f}", symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
    for f in ("opencode.jsonc", "AGENTS.md"): shutil.copy(f"{ROOT}/{f}", KIT)
    os.makedirs(KIT + "/projects"); os.makedirs(KIT + "/bin")
    port = serve(socket.create_server(("127.0.0.1", 0)), tor)
    tb = KIT + "/scripts/tor-browser"; text = open(tb).read()
    PORT, FPORT = free(2)
    assert "PORT=9222; FPORT=9224" in text
    open(tb, "w").write(text.replace("PORT=9222; FPORT=9224", f"PORT={PORT}; FPORT={FPORT}"))
    a = KIT + "/scripts/agent.sh"; s = open(a).read()
    open(a, "w").write(s.replace("9224", str(FPORT)))
    for f in ("agent.sh", "tor-browser", "browser-filter.py"):
        s = open(f"{KIT}/scripts/{f}").read(); assert f == "agent.sh" or "9050" in s
        open(f"{KIT}/scripts/{f}", "w").write(s.replace("9050", str(port)))
    for f in ("start.sh", "serve.sh"):  # the end of a Tor session stops the model: never the real one
        s = open(f"{KIT}/scripts/{f}").read(); assert "--alias qwen4-heretic" in s
        open(f"{KIT}/scripts/{f}", "w").write(s.replace("--alias qwen4-heretic", f"--alias lokal-route-{os.getpid()}-"))
    # The real scripts/tor-browser and filter, with a stand-in for the browser itself, which only holds its port.
    data = KIT + "/home/Library/Application Support/Lokal/browser"; os.makedirs(data)
    subprocess.run(["cc", "-w", "-x", "c", "-o", f"{data}/obscura-{re.search(r'^VERSION=(.*)', text, re.M)[1]}", "-"], input=STAND_IN, text=True, check=True)

    own = own_address()
    if own: CURL, NPM, PIP, BROWSER = [serve(socket.create_server((own, 0)), lambda c: (direct.append(c.getsockname()[1]), c.close())) for _ in range(4)]
    else: CURL, NPM, PIP, BROWSER = free(4); print("SKIP nothing connects past Tor (this Mac has no network address)")
    host = own or "direct.invalid"
    text = TOOLS
    for k, v in (("HOST", host), ("PYTHON", sys.executable), ("FPORT", FPORT), ("CURL", CURL), ("NPM", NPM), ("PIP", PIP), ("BROWSER", BROWSER),
                 ("REQUESTS", f'"{sys.executable}" -c \'import requests; requests.get("http://one.invalid/", timeout=10)\'' if SOCKS_PY else ":")):
        text = text.replace(f"@{k}@", str(v))
    open(KIT + "/bin/opencode", "w").write(text)
    # A credential helper that notes that it was asked. The system's own (the keychain) is left out.
    os.makedirs(KIT + "/home"  , exist_ok=True)
    open(KIT + "/home/.gitconfig", "w").write('[credential]\n\thelper = "!f() { echo $1 >> output/helper; }; f"\n')
    os.chmod(KIT + "/bin/opencode", 0o755)
    # A user whose shell already has proxies and a route of its own.
    ENV = {**os.environ, "HOME": KIT + "/home", "PATH": KIT + "/bin:" + os.environ["PATH"], "TOR_CHECK": "/usr/bin/true", "EGO_RUNNING": "0", "LOKAL_ROUTE": "mine",
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": KIT + "/home/.gitconfig"}
    mine = f"socks5h://127.0.0.1:{port}"
    ENV.update({n: mine for n in ("http_proxy", "https_proxy", "all_proxy", "ftp_proxy", "FTP_PROXY", "npm_config_proxy", "NPM_CONFIG_HTTPS_PROXY")}, no_proxy=host, npm_config_noproxy=host)

    def end_filter(out):
        """When the tools have run once: end the session's own filter, then let them run again."""
        for _ in range(900):
            if os.path.exists(out + "first"): break
            time.sleep(.1)
        else: return
        subprocess.run(["pkill", "-9", "-f", f"{KIT}/scripts/browser-filter.py {FPORT} "])
        time.sleep(.5)
        ended.update(asked=len(asked), direct=len(direct))
        open(out + "dead", "w").close()

    def session(*args, **more):
        del asked[:], web[:], direct[:]
        out_dir = KIT + "/projects/a/output/"
        shutil.rmtree(out_dir, ignore_errors=True); os.makedirs(out_dir)
        ended.clear()
        threading.Thread(target=end_filter, args=(out_dir,), daemon=True).start()
        with open(KIT + "/out", "w+") as o:  # a file: in Tor mode agent.sh's title loop would hold a pipe open for 30 s
            code = subprocess.run([KIT + "/scripts/agent.sh", *args, "projects/a"], cwd=KIT, env={**ENV, **more}, stdin=subprocess.DEVNULL, stdout=o, stderr=o, timeout=180).returncode
            o.seek(0); out = o.read()
        if code: print(out[-600:])
        read = lambda n: open(out_dir + n).read() if os.path.exists(out_dir + n) else ""
        seen = dict(line.split("=", 1) for line in read("seen").splitlines())
        before = asked[:ended.get("asked", len(asked))]
        got = {p: {n for n, _, q in before if q == p} for p in (CURL, NPM, PIP, BROWSER)}
        got.update(route=seen.pop("LOKAL_ROUTE", None), env=seen, code=code, all=before, web=list(web), up=os.path.exists(out_dir + "up"), helper=read("helper"),
                   codes=dict(l.split() for l in read("codes").splitlines()), after=dict(l.split() for l in read("after").splitlines()),
                   late=asked[len(before):], direct=list(direct))
        return got

    one, two = session("--tor"), session("--tor")
    route = one["route"] or ""
    check(one["code"] == 0 and re.fullmatch(r"lokal-[0-9a-f-]{36}", route), f"a Tor session has a route: {route!r}")
    want = dict.fromkeys(("ALL_PROXY", "HTTP_PROXY", "HTTPS_PROXY"), f"socks5h://127.0.0.1:{FPORT}") | {"NO_PROXY": "127.0.0.1,localhost"}
    check(one["env"] == want, f"the proxy variables name the session's filter and no other proxy is left: {one['env']}")
    check(one["up"], "the filter is up before OpenCode starts")
    check(one[CURL] == one[NPM] == {route}, f"curl and npm get the session's route: {one['all']}")
    check(one[BROWSER] == {route}, f"and so does the browser: {one['all']}")
    if SOCKS_PY: check(one[PIP] == {route}, f"and pip: {one['all']}")
    else: print("SKIP pip and requests through the proxy (this Python lacks requests or PySocks)")
    there = [h for h, _ in one["web"]]
    check(there.count("two.invalid") == 1 + SOCKS_PY and "git.invalid" in there, f"the made-up websites were reached, also after a redirect: {there}")
    leaked = [(h, r) for h, r in one["web"] if route in r or "proxy-authorization" in r.lower() or base64.b64encode(f"{route}:x".encode()).decode() in r]
    check(route and not leaked, f"no website is told the route: {leaked}")
    check(one["helper"] == "", f"git does not hand it to its credential helper: {one['helper']!r}")
    check(len(one["after"]) == 6 and all(v != "0" for v in one["after"].values()), f"with the filter gone every tool fails: {one['after']}")
    check(one["late"] == [], f"and nothing reaches Tor, so never the shared route: {one['late']}")
    check(two["route"] and two["route"] != route and two[CURL] == {two["route"]}, "each session has its own")
    if own: check(one["direct"] == two["direct"] == [], f"nothing connects past Tor: {one['direct']} {two['direct']}")

    open_ = session(TOR_BROWSER="/usr/bin/true", ALL_PROXY="")
    check(open_["code"] == 0 and open_["route"] is None, f"open mode has no route, even if the user's shell has one: {open_['route']!r}")

    # Two sessions starting at once: another listener on the filter's port, which may sign in under another route, is never taken for this one's.
    open(KIT + "/scripts/browser-filter.py", "w").write("import os, socket, sys, time\nif os.fork() == 0: s = socket.create_server(('127.0.0.1', int(sys.argv[1])))\ntime.sleep(30)\n")
    s = open(tb).read(); assert "seq 1 60" in s
    open(tb, "w").write(s.replace("seq 1 60", "seq 1 8"))
    r = subprocess.run([tb, "start", KIT + "/race"], env=ENV, capture_output=True, text=True, timeout=60)
    check(r.returncode == 1 and "did not start" in r.stderr, f"only its own filter will do: {r.returncode} {r.stdout.strip()} {r.stderr.strip()[-200:]}")
    # The address on screen: tor-check and tor-title against canned control-port answers. The first circuit has no name.
    fps = ["A" * 40, "B" * 40, "C" * 40]
    def circuit(n, name="", exit=None):
        return f"{n} BUILT ${'1' * 40}~guard,${exit or fps[n - 1]}~exit BUILD_FLAGS=NEED_CAPACITY PURPOSE=GENERAL" + (f' SOCKS_USERNAME="{name}" SOCKS_PASSWORD="x"' if name else "")
    CIRCUITS = [circuit(1), circuit(2, "lokal-other"), circuit(3, "lokal-t1")]
    RELAY = "r exit c2VlZA c2VlZA 2026-12-26 00:00:00 1.2.3.4 9001 0"
    def run(script, route=None, circuits=CIRCUITS, relay=RELAY, pct=100):
        open(KIT + "/ctl", "w").write("\r\n".join([f"250-status/bootstrap-phase=NOTICE BOOTSTRAP PROGRESS={pct}", "250+circuit-status=", *circuits, ".", relay, "250 OK", ""]))
        env = {k: v for k, v in os.environ.items() if k not in ("LOKAL_ROUTE", "TOR_CHECK")} | {"TOR_CTL_STUB": KIT + "/ctl"} | ({"LOKAL_ROUTE": route} if route else {})
        r = subprocess.run([f"{ROOT}/scripts/{script[0]}", *script[1:]], env=env, capture_output=True, text=True, timeout=30)
        return r.returncode, r.stdout.strip(), r.stderr.strip()
    EXIT, TITLE = ("tor-check", "exit"), ("tor-title", "demo")
    asks = lambda route, **kw: run(EXIT, route, relay="", **kw)[2]  # with no relay entry the reason names the exit it asked for
    check(run(EXIT, "lokal-t1") == (0, "1.2.3.4", "") and asks("lokal-t1").endswith(fps[2]), f"a route's address is its own circuit's exit: {asks('lokal-t1')!r}")
    for route in ("lokal-t", "lokal-none"):
        got = run(EXIT, route)
        check(got[:2] == (1, "") and got[2] == "no connection through Tor yet", f"{route} has no circuit, so no address: {got}")
    check(run(EXIT) == (0, "1.2.3.4", "") and asks(None).endswith(fps[0]), "without a route it takes the first, as before")
    got = run(EXIT, "lokal-t1", circuits=CIRCUITS + [circuit(4, "lokal-t1", fps[2])])
    check(got[:2] == (0, "1.2.3.4"), f"two circuits of the route with one exit: {got}")
    got = run(EXIT, "lokal-t1", circuits=CIRCUITS + [circuit(4, "lokal-t1", "D" * 40)])
    check(got == (1, "", "this session has more than one Tor address"), f"two exits for one route: which one a website sees is not known, so no address: {got}")
    for want, kw, what in (("Lokal · Tor ✓ 1.2.3.4 · demo", {"route": "lokal-t1"}, "with a route"),
                           ("Lokal · Tor ✓ · demo", {"route": "lokal-none"}, "before the route has a circuit"),
                           ("Lokal · Tor ✓ · demo", {}, "with no route"),
                           ("Lokal · Tor ✗ · demo", {"route": "lokal-t1", "pct": 45}, "when tor-check status fails")):
        got = run(TITLE, **kw)[1]
        check(got == want, f"title {what}: {got!r}")
finally:
    subprocess.run(["pkill", "-9", "-f", KIT], capture_output=True)
    shutil.rmtree(KIT, ignore_errors=True)
print("FAILED" if failed else "all passed")
sys.exit(1 if failed else 0)
