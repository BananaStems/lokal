"""For the tests of Lokal's part of the OpenCode screen: the real OpenCode in a pseudo-terminal, with a stand-in for the model.
Works on a copy of the plugin with another port, so a real model is never touched. Run those tests again after an OpenCode update."""
import codecs, fcntl, glob, http.server, json, os, pty, re, select, shutil, signal, struct, subprocess, sys, tempfile, termios, threading, time

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
T = os.path.realpath(tempfile.mkdtemp(prefix="lokal-panels-"))
# As agent.sh starts OpenCode, so without its own context, connector and path blocks.
CLI = re.search(r"OPENCODE_CLI_CONFIG_CONTENT='(.+?)'", open(ROOT + "/scripts/agent.sh").read())[1]
SUMMARY = "## Objective\n- Build the shed\n\n## Work State\n### Completed\n" + "\n".join(f"- Step {i} is done" for i in range(1, 61))
# OpenCode copies every text that is selected, and a test must not replace what the user has copied.
NO_CLIPBOARD = '(version 1)(allow default)(deny mach-lookup (global-name "com.apple.pasteboard.1"))'
MID, DIM = (0, 215, 95), (0, 95, 0)  # the filled and the empty part of the context bar
results, lock = [], threading.Lock()


def check(ok, what):
    with lock:
        results.append(bool(ok)); print(("ok   " if ok else "FAIL ") + what, flush=True)


class Model(http.server.BaseHTTPRequestHandler):
    """The last word decides: "work" reasons, runs a command, answers; "slow" never ends; anything else is answered at once.
    Every reply says that it took 52,430 tokens."""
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

    def answer(self, said, sums, tools, out):
        if "slow" in said:
            for _ in range(300): out({"role": "assistant", "reasoning_content": "hm "}); time.sleep(.1)
        if "work" in said:
            for _ in range(15): out({"role": "assistant", "reasoning_content": "hm "}); time.sleep(.1)
            args = {k: "wait" for k in tools["shell"].get("required", [])}
            out({"tool_calls": [{"index": 0, "id": "c1", "type": "function", "function": {"name": "shell", "arguments": json.dumps({**args, "command": "sleep 2"})}}]})
            out({}, "tool_calls")
        else:
            out({"role": "assistant", "content": SUMMARY if sums else "Reply number one." if tools else "A chat"}); out({}, "stop")

    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        tools, last = {t["function"]["name"]: t["function"]["parameters"] for t in b.get("tools", [])}, b["messages"][-1]
        asked = json.dumps(last["content"]) if last["role"] == "user" else ""
        sums, said = "structured summary" in asked, asked if tools else ""  # sums: OpenCode is compacting the chat
        self.reply("", "text/event-stream")

        def out(delta, end=None):
            self.wfile.write(b"data: " + json.dumps({"id": "x", "object": "chat.completion.chunk", "created": 1, "model": "m",
                             "choices": [{"index": 0, "delta": delta, "finish_reason": end}]}).encode() + b"\n\n"); self.wfile.flush()
        try:
            if sums: said = ""
            self.answer(said, sums, tools, out)
            use = {"id": "x", "object": "chat.completion.chunk", "created": 1, "model": "m", "choices": [], "usage": {"prompt_tokens": 52000, "completion_tokens": 430, "total_tokens": 52430}}
            self.wfile.write(b"data: " + json.dumps(use).encode() + b"\n\ndata: [DONE]\n\n")
        except OSError:
            pass  # OpenCode left


class OpenCode:
    """OpenCode in a pseudo-terminal, the text on its screen (cells), and each cell's background, underline and text colour (pens)."""
    def __init__(self, name, cols=140, rows=40, model=True, busy=False, goal="", server=Model, mcp={}, plugins=[], context=262144, **env):
        self.y, self.x, self.raw, self.code, self.pen = 0, 0, "", None, (None, False, None)
        self.drawing, self.each = False, None  # each: called with the screen after every whole drawing
        self.model = http.server.ThreadingHTTPServer(("127.0.0.1", 0), server); self.model.busy, self.model.daemon_threads = busy, True
        port = self.model.server_port
        if model: threading.Thread(target=self.model.serve_forever, daemon=True).start()
        else: self.model.server_close()
        home = f"{T}/{name}"; proj = home + "/projects/client-site"
        if not os.path.exists(home):  # a second start of the same name finds the same chats
            os.makedirs(proj + "/brain")
            open(proj + "/brain/INDEX.md", "w").write(f"# Brain index\n\n## Goal\n{goal}\n\n## Doing\n- not the goal\n")
        shutil.rmtree(home + "/cfg", ignore_errors=True); shutil.copytree(ROOT + "/scripts/project/plugins", home + "/cfg/plugins")
        for f in glob.glob(home + "/cfg/plugins/lokal-status/*.ts*"):
            src = open(f).read().replace("127.0.0.1:8080", f"127.0.0.1:{port}"); open(f, "w").write(src)
        conf = {"model": "llamacpp/m", "small_model": "llamacpp/m", "enabled_providers": ["llamacpp"], "share": "disabled", "plugins": plugins, "mcp": {"servers": mcp}, "providers": {"llamacpp": {
            "name": "local", "package": "@opencode/ai/providers/openai-compatible", "settings": {"baseURL": f"http://127.0.0.1:{port}/v1"},
            "models": {"m": {"name": "Stand-in", "limit": {"context": context, "output": 32768}}}}}}
        base = {k: v for k, v in os.environ.items() if not k.upper().endswith("_PROXY") and not k.startswith(("OPENCODE", "LOKAL", "AGENT_"))}
        full = {**base, "TERM": "xterm-256color", "COLORTERM": "truecolor", "OPENCODE_CONFIG_DIR": home + "/cfg", "OPENCODE_CONFIG_CONTENT": json.dumps(conf),
                "OPENCODE_DISABLE_PROJECT_CONFIG": "1", "OPENCODE_DISABLE_MODELS_FETCH": "1", "OPENCODE_DISABLE_AUTOUPDATE": "1", "NO_PROXY": "127.0.0.1,localhost", "OPENCODE_CLI_CONFIG_CONTENT": CLI,
                "XDG_DATA_HOME": home + "/d", "XDG_STATE_HOME": home + "/s", "XDG_CACHE_HOME": home + "/c", **env}
        self.decode = codecs.getincrementaldecoder("utf-8")("replace").decode  # a character can be split over two reads
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            time.sleep(.2); os.chdir(proj); os.execvpe("sandbox-exec", ["sandbox-exec", "-p", NO_CLIPBOARD, "opencode", "--standalone", "--auto"], full)
        self.resize(cols, rows)

    def resize(self, cols, rows):
        self.cols, self.rows, self.cells, self.pens = cols, rows, [[" "] * cols for _ in range(rows)], [[(None, False, None)] * cols for _ in range(rows)]
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))

    def feed(self, data):
        self.raw += data
        m = re.search(r"\x1b(?:\[[0-9;?<>=]*|[P\]_][^\x07\x1b]*)?$", self.raw)  # keep a sequence that is not all here yet
        text, self.raw = (self.raw[:m.start()], self.raw[m.start():]) if m else (self.raw, "")
        for m in re.finditer(r"\x1b[P_].*?\x1b\\|\x1b\].*?(?:\x07|\x1b\\)|\x1b\[([?<>=]?)([0-9;]*)[ $]*([@-~])|\x1b.|([\r\n])|([^\x1b\x00-\x1f])", text, re.S):
            mark, args, end, line, ch = m.groups()
            n = [int(a or 0) for a in args.split(";")] if args else []
            if ch:
                if self.y < self.rows and self.x < self.cols: self.cells[self.y][self.x], self.pens[self.y][self.x] = ch, self.pen
                self.x += 1
            elif line == "\r": self.x = 0
            elif line == "\n": self.y += 1
            elif mark:
                if args == "2026": self.drawing = end == "h"
                if args + end == "2026l" and self.each: self.each(self.screen())
            elif end == "m":
                n = n or [0]
                while n:
                    bg, line, fg = self.pen
                    if n[0] == 48 and n[1] == 2: bg = tuple(n[2:5])
                    elif n[0] == 38 and n[1] == 2: fg = tuple(n[2:5])
                    elif n[0] == 0: bg, line, fg = None, False, None
                    elif n[0] == 49: bg = None
                    elif n[0] == 39: fg = None
                    elif n[0] in (4, 24): line = n[0] == 4
                    self.pen = (bg, line, fg)
                    n = n[5 if n[0] in (38, 48) and n[1] == 2 else 3 if n[0] in (38, 48) else 1:]
            elif end == "H": self.y, self.x = (n or [1])[0] - 1, (n[1] if len(n) > 1 else 1) - 1
            elif end == "C": self.x += (n or [1])[0]
            elif end == "G": self.x = (n or [1])[0] - 1
            elif end == "J": self.cells = [[" "] * self.cols for _ in range(self.rows)]

    def screen(self): return "\n".join("".join(r) for r in self.cells)

    def more(self):
        if self.code is None and select.select([self.fd], [], [], .05)[0]:
            try: data = os.read(self.fd, 65536)
            except OSError: data = b""
            if data: self.feed(self.decode(data))
            else: self.code = os.waitstatus_to_exitcode(os.waitpid(self.pid, 0)[1])  # macOS: an empty read

    def until(self, want, secs=10):
        """True once `want` (text, or a function of the screen) shows. want=None: once OpenCode has ended."""
        end = time.time() + secs
        while time.time() < end:
            self.more()
            if want is None and self.code is not None: return True
            if want is not None and (want(self.screen()) if callable(want) else want in self.screen()):
                while self.drawing and self.code is None and time.time() < end + 2: self.more()  # a drawing arrives in pieces, and tests look at the rest of it next
                return True
            if self.code is not None: return False
        return False

    def box(self):
        """The input box as (its text without white space, the line under it, which names the model); ("", "") when there is none."""
        rows = self.screen().split("\n")
        end = next((y for y in reversed(range(len(rows))) if "╹▀" in rows[y]), 0)
        x, top = rows[end].find("╹"), end
        while top and rows[top - 1][x] == "┃": top -= 1
        if top == end: return "", ""
        width = len(rows[end][x + 1:]) - len(rows[end][x + 1:].lstrip("▀"))
        inside = [r[x + 1:x + 1 + width] for r in rows[top:end]]
        return "".join("".join(inside[:-2]).split()), inside[-1]

    def type(self, text, enter=True):
        for c in text: os.write(self.fd, c.encode()); self.until(lambda s: False, .02)
        if not enter: return
        self.until(lambda s: False, .4); want = "".join(text.lstrip("!").split())  # "!" turns the box into a shell's
        # OpenCode draws and takes keys before it has read its config: the box then names a model of its own, and an Enter is refused or fails the chat.
        if self.box()[1]: self.until(lambda s: "Stand-in" in self.box()[1] or "Shell" in self.box()[1], 10)
        still = lambda s: re.sub(r"\d", "", s); was = still(self.screen())
        # It can ignore an Enter and keep the text, while other parts of the screen still change.
        taken = (lambda s: want not in self.box()[0]) if want in self.box()[0] else (lambda s: still(s) != was)  # else: a dialog
        os.write(self.fd, b"\r")
        if not self.until(taken, 10) and self.code is None: raise AssertionError(f"Enter did not send {text!r}:\n{self.screen()}")

    def ctrl_x(self, key): os.write(self.fd, b"\x18"); self.until(lambda s: False, .2); os.write(self.fd, key.encode())

    def at(self, text):
        if not self.until(text): raise AssertionError(f"nothing to click on for {text!r}:\n{self.screen()}")
        return next(("".join(r).index(text) + 2, y) for y, r in enumerate(self.cells) if text in "".join(r))

    def click(self, text): self.click_at(*self.at(text))

    def drag(self, start, end):
        """Selects from one text to another with the mouse, and lets go there."""
        (x, y), (to, down) = self.at(start), self.at(end)
        for code, a, b, key in ((0, x, y, "M"), (32, x + 9, y, "M"), (32, to, down, "M"), (0, to, down, "m")): os.write(self.fd, f"\x1b[<{code};{a + 1};{b + 1}{key}".encode()); self.until(lambda s: False, .1)

    def click_at(self, x, y):
        """x, y: the cell, counted from 0."""
        for end in "Mm": os.write(self.fd, f"\x1b[<0;{x + 1};{y + 1}{end}".encode()); self.until(lambda s: False, .05)

    def close(self):
        if self.code is None: os.kill(self.pid, signal.SIGKILL)
        os.close(self.fd)  # before the wait: macOS keeps a killed program until its last output is read or the terminal is gone
        if self.code is None: os.waitpid(self.pid, 0)


READY = "ctrl+p"


def request(name):
    """What the launcher would find once OpenCode has closed."""
    f = f"{T}/{name}.req"
    return open(f).read() if os.path.exists(f) else None


def run(*tests):
    """Runs the tests side by side, or those named on the command line, then ends the program. A loaded model leaves little memory: 2 at a time beside it."""
    tests = [f for f in tests if f.__name__ in sys.argv[1:] or not sys.argv[1:]]
    turn = threading.Semaphore(2 if subprocess.call(["pgrep", "-qx", "llama-server"]) == 0 else len(tests))
    def guard(fn):
        with turn:
            try: fn()
            except Exception as e: check(False, f"{fn.__name__}: {type(e).__name__} {e}")
    jobs = [threading.Thread(target=guard, args=(f,)) for f in tests]
    try:
        for j in jobs: j.start(); time.sleep(.3)
        for f, j in zip(tests, jobs):
            j.join(60)
            if j.is_alive(): check(False, f"{f.__name__}: did not end")
    finally:
        shutil.rmtree(T, ignore_errors=True)
    print("all passed" if results and all(results) else "FAILED", flush=True)
    os._exit(0 if results and all(results) else 1)
