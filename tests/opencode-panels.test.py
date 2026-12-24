"""Lokal's panels and the way back to the launcher, in the real OpenCode with a stand-in for the model. Usage: python3 tests/opencode-panels.test.py
Works on a copy of the plugin with another port, so a real model is never touched. Run it again after an OpenCode update."""
import fcntl, http.server, json, os, pty, re, select, shutil, signal, struct, sys, tempfile, termios, threading, time

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
T = os.path.realpath(tempfile.mkdtemp(prefix="lokal-panels-"))
results, lock = [], threading.Lock()


def check(ok, what):
    with lock:
        results.append(bool(ok)); print(("ok   " if ok else "FAIL ") + what, flush=True)


class Model(http.server.BaseHTTPRequestHandler):
    """The last word decides: "work" reasons, runs a command, answers; "slow" never ends; anything else is answered at once."""
    def log_message(self, *a): pass

    def handle(self):
        try: super().handle()
        except OSError: pass  # OpenCode stopped waiting

    def reply(self, body, kind="text/plain"):
        self.send_response(200); self.send_header("Content-Type", kind); self.end_headers(); self.wfile.write(body.encode())

    def do_GET(self):
        if self.path == "/metrics":
            if self.server.busy: time.sleep(4)
            return self.reply("llamacpp:predicted_tokens_seconds 48.2\n")
        self.reply('{"status":"ok"}')

    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        tools, last = {t["function"]["name"]: t["function"]["parameters"] for t in b.get("tools", [])}, b["messages"][-1]
        said = json.dumps(last["content"]) if last["role"] == "user" and tools else ""
        self.reply("", "text/event-stream")

        def out(delta, end=None):
            self.wfile.write(b"data: " + json.dumps({"id": "x", "object": "chat.completion.chunk", "created": 1, "model": "m",
                             "choices": [{"index": 0, "delta": delta, "finish_reason": end}]}).encode() + b"\n\n"); self.wfile.flush()
        try:
            if "slow" in said:
                for _ in range(300): out({"role": "assistant", "reasoning_content": "hm "}); time.sleep(.1)
            if "work" in said:
                for _ in range(15): out({"role": "assistant", "reasoning_content": "hm "}); time.sleep(.1)
                args = {k: "wait" for k in tools["shell"].get("required", [])}
                out({"tool_calls": [{"index": 0, "id": "c1", "type": "function", "function": {"name": "shell", "arguments": json.dumps({**args, "command": "sleep 2"})}}]})
                out({}, "tool_calls")
            else:
                out({"role": "assistant", "content": "Reply number one." if tools else "A chat"}); out({}, "stop")
            self.wfile.write(b"data: [DONE]\n\n")
        except OSError:
            pass  # OpenCode left


class OpenCode:
    """OpenCode in a pseudo-terminal, and the text on its screen."""
    def __init__(self, name, cols=140, rows=36, model=True, busy=False, goal="", **env):
        self.rows, self.cols, self.y, self.x, self.raw, self.code = rows, cols, 0, 0, "", None
        self.cells = [[" "] * cols for _ in range(rows)]
        self.model = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model); self.model.busy, self.model.daemon_threads = busy, True
        port = self.model.server_port
        if model: threading.Thread(target=self.model.serve_forever, daemon=True).start()
        else: self.model.server_close()
        home = f"{T}/{name}"; proj = home + "/projects/client-site"
        if not os.path.exists(home):  # a second start of the same name finds the same chats
            os.makedirs(proj + "/brain")
            open(proj + "/brain/INDEX.md", "w").write(f"# Brain index\n\n## Goal\n{goal}\n\n## Doing\n- not the goal\n")
        shutil.rmtree(home + "/cfg", ignore_errors=True); shutil.copytree(ROOT + "/scripts/project/plugins", home + "/cfg/plugins")
        f = home + "/cfg/plugins/lokal-status/tui.tsx"; src = open(f).read().replace("127.0.0.1:8080", f"127.0.0.1:{port}"); open(f, "w").write(src)
        conf = {"model": "llamacpp/m", "small_model": "llamacpp/m", "enabled_providers": ["llamacpp"], "share": "disabled", "providers": {"llamacpp": {
            "name": "local", "package": "@opencode/ai/providers/openai-compatible", "settings": {"baseURL": f"http://127.0.0.1:{port}/v1"},
            "models": {"m": {"name": "Stand-in", "limit": {"context": 262144, "output": 32768}}}}}}
        base = {k: v for k, v in os.environ.items() if not k.upper().endswith("_PROXY") and not k.startswith(("OPENCODE", "LOKAL", "AGENT_"))}
        full = {**base, "TERM": "xterm-256color", "COLORTERM": "truecolor", "OPENCODE_CONFIG_DIR": home + "/cfg", "OPENCODE_CONFIG_CONTENT": json.dumps(conf),
                "OPENCODE_DISABLE_PROJECT_CONFIG": "1", "OPENCODE_DISABLE_MODELS_FETCH": "1", "OPENCODE_DISABLE_AUTOUPDATE": "1", "NO_PROXY": "127.0.0.1,localhost",
                "XDG_DATA_HOME": home + "/d", "XDG_STATE_HOME": home + "/s", "XDG_CACHE_HOME": home + "/c", **env}
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            time.sleep(.2); os.chdir(proj); os.execvpe("opencode", ["opencode", "--standalone", "--auto"], full)
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))

    def feed(self, data):
        self.raw += data
        m = re.search(r"\x1b(?:\[[0-9;?<>=]*|[P\]_][^\x07\x1b]*)?$", self.raw)  # keep a sequence that is not all here yet
        text, self.raw = (self.raw[:m.start()], self.raw[m.start():]) if m else (self.raw, "")
        for m in re.finditer(r"\x1b[P_].*?\x1b\\|\x1b\].*?(?:\x07|\x1b\\)|\x1b\[([?<>=]?)([0-9;]*)[ $]*([@-~])|\x1b.|([\r\n])|([^\x1b\x00-\x1f])", text, re.S):
            mark, args, end, line, ch = m.groups()
            n = [int(a or 0) for a in args.split(";")] if args else []
            if ch:
                if self.y < self.rows and self.x < self.cols: self.cells[self.y][self.x] = ch
                self.x += 1
            elif line == "\r": self.x = 0
            elif line == "\n": self.y += 1
            elif mark: pass
            elif end == "H": self.y, self.x = (n or [1])[0] - 1, (n[1] if len(n) > 1 else 1) - 1
            elif end == "C": self.x += (n or [1])[0]
            elif end == "G": self.x = (n or [1])[0] - 1
            elif end == "J": self.cells = [[" "] * self.cols for _ in range(self.rows)]

    def screen(self): return "\n".join("".join(r) for r in self.cells)

    def until(self, want, secs=10):
        """True once `want` (text, or a function of the screen) shows. want=None: once OpenCode has ended."""
        end = time.time() + secs
        while time.time() < end:
            if self.code is None and select.select([self.fd], [], [], .05)[0]:
                try: data = os.read(self.fd, 65536)
                except OSError: data = b""
                if data: self.feed(data.decode("utf-8", "replace"))
                else: self.code = os.waitstatus_to_exitcode(os.waitpid(self.pid, 0)[1])  # macOS: an empty read
            if want is None and self.code is not None: return True
            if want is not None and (want(self.screen()) if callable(want) else want in self.screen()): return True
            if self.code is not None: return False
        return False

    def type(self, text, enter=True):
        for c in text: os.write(self.fd, c.encode()); self.until(lambda s: False, .02)
        if enter: self.until(lambda s: False, .4); os.write(self.fd, b"\r")

    def click(self, text):
        y, x = next((y, "".join(r).index(text)) for y, r in enumerate(self.cells) if text in "".join(r))
        for end in "Mm": os.write(self.fd, f"\x1b[<0;{x + 3};{y + 1}{end}".encode()); self.until(lambda s: False, .05)

    def close(self):
        if self.code is None: os.kill(self.pid, signal.SIGKILL); os.waitpid(self.pid, 0)
        os.close(self.fd)


READY = "ctrl+p"


def worm():
    o = OpenCode("worm", goal="- Launch the site by February.", ALL_PROXY="socks5h://127.0.0.1:9", AGENT_PERF="1")
    o.until(READY); o.type("work"); seen = []
    def note(s):
        now = next((w for w in ("THINKING", "DOING", "IDLE") if f" {w} " in s), None)
        if now and seen[-1:] != [now]: seen.append(now)
        return "DOING" in seen and seen[-1] == "IDLE"  # it may think again after the command
    check(o.until(note, 15) and seen.index("THINKING") < seen.index("DOING"), f"the worm goes from thinking to doing to idle {seen}")
    check(o.until("Launch the site by February.") and "not the goal" not in o.screen(), "the goal comes from the project's brain, that section only")
    check(re.search(r"Tor +ON", o.screen()) and re.search(r"Performance +ON", o.screen()), "Tor and performance show as on")
    check(re.search(r"Memory +\d+ of \d+ GB", o.screen()) and "48 tok/s" in o.screen(), "memory and model speed show")
    check(o.until(lambda s: re.search(r"◄ projects +Tor +Perf +\d+/\d+ GB", s)), "the bottom line shows the same, short")
    o.click("◄ PROJECTS"); check(o.until(None, 5) and o.code == 0, "the sidebar button leaves"); o.close()


def small():
    o = OpenCode("small", cols=80, rows=24)
    o.until(READY); o.type("hello"); o.until("Reply number one.")
    check(o.until(lambda s: re.search(r"◄ projects +\d+/\d+ GB", s)) and "STATUS" not in o.screen(), "an 80x24 window has the bottom line, without Tor and Perf when off")
    o.click("◄ projects"); check(o.until(None, 5) and o.code == 0, "the bottom button leaves"); o.close()
    o = OpenCode("small", cols=80, rows=24, LOKAL_UI="1")
    check(o.until("Reply number one."), "a project opens at its last chat")
    os.write(o.fd, b"\x18"); o.until(lambda s: False, .2); os.write(o.fd, b"p")
    check(o.until(None, 5) and o.code == 0, "ctrl+x p leaves"); o.close()


def fresh():
    o = OpenCode("fresh", cols=80, rows=24, LOKAL_UI="1")
    o.until(READY); o.until(lambda s: False, 1.5)
    check("Ask anything" in o.screen() and "Expected" not in o.screen(), "a project with no chats opens on the start screen, with no error")
    o.type("/projects"); check(o.until(None, 5) and o.code == 0, "/projects leaves"); o.close()


def running():
    o = OpenCode("running", busy=True)
    o.until(READY); o.type("slow"); o.until(" THINKING ")
    o.click("◄ PROJECTS"); check(o.until("STOP THE REPLY?", 3) and "◄ stop the reply?" in o.screen() and o.code is None, "a running reply gives a warning first")
    check(o.until("◄ PROJECTS", 7) and o.code is None, "the warning goes away by itself")
    check("● ready" in o.screen(), "a model too busy to give its speed still shows as ready")
    check("None yet." in o.screen(), "no goal gives a hint")
    o.click("◄ PROJECTS"); o.until("STOP THE REPLY?", 3); o.click("STOP THE REPLY?")
    check(o.until(None, 5) and o.code == 0, "the second press leaves"); o.close()


def running_small():
    o = OpenCode("running-small", cols=80, rows=24)
    o.until(READY); o.type("slow"); o.until("interrupt")
    for want in ("stop the reply?", None):
        os.write(o.fd, b"\x18"); o.until(lambda s: False, .2); os.write(o.fd, b"p"); ok = o.until(want, 5)
        if want: check(ok and "again to leave" in o.screen(), "the warning fits an 80x24 window")
    check(ok and o.code == 0, "by key, too, the second press leaves"); o.close()


def dead():
    o = OpenCode("dead", model=False)
    o.until(READY); o.type("hello"); check(o.until("not answering", 8), "a dead model shows as not answering"); o.close()


def guard(fn):
    try: fn()
    except Exception as e: check(False, f"{fn.__name__}: {type(e).__name__} {e}")


jobs = [threading.Thread(target=guard, args=(f,)) for f in (worm, small, fresh, running, running_small, dead)]
try:
    for j in jobs: j.start(); time.sleep(.3)
    for j in jobs: j.join(60)
finally:
    shutil.rmtree(T, ignore_errors=True)
print("all passed" if results and all(results) else "FAILED", flush=True)
os._exit(0 if results and all(results) else 1)
