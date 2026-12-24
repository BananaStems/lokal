"""Lokal's panels and the way back to the launcher, in the real OpenCode with a stand-in for the model. Usage: python3 tests/opencode-panels.test.py
Works on a copy of the plugin with another port, so a real model is never touched. Run it again after an OpenCode update."""
import codecs, fcntl, http.server, json, os, pty, re, select, shutil, signal, struct, sys, tempfile, termios, threading, time

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
T = os.path.realpath(tempfile.mkdtemp(prefix="lokal-panels-"))
# As agent.sh starts OpenCode, so without its own context block.
CLI = re.search(r"OPENCODE_CLI_CONFIG_CONTENT='(.+?)'", open(ROOT + "/scripts/agent.sh").read())[1]
SUMMARY = "## Objective\n- Build the shed\n\n## Work State\n### Completed\n" + "\n".join(f"- Step {i} is done" for i in range(1, 61))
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
            if "slow" in said:
                for _ in range(300): out({"role": "assistant", "reasoning_content": "hm "}); time.sleep(.1)
            if "work" in said:
                for _ in range(15): out({"role": "assistant", "reasoning_content": "hm "}); time.sleep(.1)
                args = {k: "wait" for k in tools["shell"].get("required", [])}
                out({"tool_calls": [{"index": 0, "id": "c1", "type": "function", "function": {"name": "shell", "arguments": json.dumps({**args, "command": "sleep 2"})}}]})
                out({}, "tool_calls")
            else:
                out({"role": "assistant", "content": SUMMARY if sums else "Reply number one." if tools else "A chat"}); out({}, "stop")
            use = {"id": "x", "object": "chat.completion.chunk", "created": 1, "model": "m", "choices": [], "usage": {"prompt_tokens": 52000, "completion_tokens": 430, "total_tokens": 52430}}
            self.wfile.write(b"data: " + json.dumps(use).encode() + b"\n\ndata: [DONE]\n\n")
        except OSError:
            pass  # OpenCode left


class OpenCode:
    """OpenCode in a pseudo-terminal, the text on its screen, and each cell's background and underline."""
    def __init__(self, name, cols=140, rows=36, model=True, busy=False, goal="", **env):
        self.rows, self.cols, self.y, self.x, self.raw, self.code = rows, cols, 0, 0, "", None
        self.cells, self.pens, self.pen = [[" "] * cols for _ in range(rows)], [[(None, False)] * cols for _ in range(rows)], (None, False)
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
                "OPENCODE_DISABLE_PROJECT_CONFIG": "1", "OPENCODE_DISABLE_MODELS_FETCH": "1", "OPENCODE_DISABLE_AUTOUPDATE": "1", "NO_PROXY": "127.0.0.1,localhost", "OPENCODE_CLI_CONFIG_CONTENT": CLI,
                "XDG_DATA_HOME": home + "/d", "XDG_STATE_HOME": home + "/s", "XDG_CACHE_HOME": home + "/c", **env}
        self.decode = codecs.getincrementaldecoder("utf-8")("replace").decode  # a character can be split over two reads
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
                if self.y < self.rows and self.x < self.cols: self.cells[self.y][self.x], self.pens[self.y][self.x] = ch, self.pen
                self.x += 1
            elif line == "\r": self.x = 0
            elif line == "\n": self.y += 1
            elif mark: pass
            elif end == "m":
                n = n or [0]
                while n:
                    if n[0] == 48 and n[1] == 2: self.pen = (tuple(n[2:5]), self.pen[1])
                    elif n[0] in (0, 49): self.pen = (None, self.pen[1] and n[0] != 0)
                    elif n[0] in (4, 24): self.pen = (self.pen[0], n[0] == 4)
                    n = n[5 if n[0] in (38, 48) and n[1] == 2 else 3 if n[0] in (38, 48) else 1:]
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
                if data: self.feed(self.decode(data))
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
    art = [pen[1] for r, p in zip(o.cells, o.pens) for ch, pen in zip(r[100:], p[100:]) if ch == "▄"]
    check(len(art) > 10 and all(art), "the worm's half blocks are underlined, so no thin lines show through")
    check(re.search(r"Tor +ON", o.screen()) and re.search(r"Performance +ON", o.screen()), "Tor and performance show as on")
    check(re.search(r"Memory +\d+ of \d+ GB", o.screen()) and "48 tok/s" in o.screen(), "memory and model speed show")
    check(o.until(lambda s: re.search(r"◄ projects +Tor +Perf +\d+/\d+ GB", s)), "the bottom line shows the same, short")
    o.click("◄ PROJECTS"); check(o.until(None, 5) and o.code == 0, "the sidebar button leaves"); o.close()


def context():
    o = OpenCode("context", goal="- Launch the site by February. Then show it to the neighbours, e.g. at a party.")
    o.until(READY); o.type("hello")
    check(o.until("52,430 of 262,144 tokens (20%)"), "the context shows as tokens and percent")
    y = next((y for y, r in enumerate(o.screen().split("\n")) if "52,430 of" in r), 1); bar = [p[0] for p in o.pens[y - 1]]
    full, empty = bar.count(MID), bar.count(DIM)
    check(full + empty > 25 and abs(full - .2 * (full + empty)) <= 1, f"the bar above it is filled to match ({full} of {full + empty})")
    check("% used" not in o.screen(), "OpenCode's own context block does not repeat it")
    check(o.until("Launch the site by February.") and "neighbours" not in o.screen(), "the sidebar has the goal's first sentence only")
    o.click("GOAL"); check(o.until("or with /compact.") and "neighbours, e.g. at a party." in o.screen(), "a click on the goal shows all of it, and that there is no summary yet")
    os.write(o.fd, b"\x1b"); check(o.until(lambda s: "Latest summary" not in s, 3), "esc closes the pop-up")
    o.type("/compact"); check(o.until("Counted after the next reply"), "after a summary the size is unknown until the next reply")
    popup = lambda text: lambda s: any(text in r[26:114] for r in s.split("\n"))  # the chat behind it shows the summary too
    o.click("GOAL"); check(o.until(popup("Build the shed")) and not popup("Step 60 is done")(o.screen()), "the click now shows the chat's latest summary")
    os.write(o.fd, b"\x1b[F"); check(o.until(popup("Step 60 is done"), 3), "which scrolls to its end")
    o.close()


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
    o.click("◄ PROJECTS"); check(o.until(lambda s: "STOP THE REPLY?" in s and "◄ stop the reply?" in s, 5) and o.code is None, "a running reply gives a warning first")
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


jobs = [threading.Thread(target=guard, args=(f,)) for f in (worm, context, small, fresh, running, running_small, dead)]
try:
    for j in jobs: j.start(); time.sleep(.3)
    for j in jobs: j.join(60)
finally:
    shutil.rmtree(T, ignore_errors=True)
print("all passed" if results and all(results) else "FAILED", flush=True)
os._exit(0 if results and all(results) else 1)
