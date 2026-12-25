"""The saved start of a new chat (scripts/session-start), in the real OpenCode with a stand-in for the model. Usage: python3 tests/saved-start.test.py
Works on a copy of the kit's scripts with another port, so a real model is never touched. Run it again after an OpenCode update."""
import fcntl, glob, http.server, json, os, pty, re, select, shutil, signal, sqlite3, struct, subprocess, sys, tempfile, termios, threading, time

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.makedirs(ROOT + "/work", exist_ok=True)
KIT = tempfile.mkdtemp(prefix="start test ", dir=ROOT + "/work")
calls, failed = [], 0


class Model(http.server.BaseHTTPRequestHandler):
    read, helper, prompt = 0, False, ""  # tokens the start takes to read; start a helper agent first; the last chat's system prompt
    shell = ""  # a command to run first
    start, tokens = "", 100  # the system prompt of the last start that was read; how full each reply says the chat is
    sums = 0  # summaries asked for

    def send(self, body):
        self.send_response(200); self.end_headers(); self.wfile.write(body.encode())

    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "messages" not in b:
            calls.append(f"{self.path.split('=')[-1]} {b.get('filename', '')}".strip()); return self.send("{}")
        last, tools = str(b["messages"][-1]["content"]), {t["function"]["name"] for t in b.get("tools", [])}
        calls.append("name" if not tools else "helper" if "subagent" not in tools else "start" if last == "hi" else "chat")
        if calls[-1] == "chat": Model.prompt = " ".join(str(m["content"]) for m in b["messages"] if m["role"] == "system")
        Model.sums += "structured summary" in last
        if calls[-1] == "start": Model.start = " ".join(str(m["content"]) for m in b["messages"] if m["role"] == "system")
        if not b.get("stream"): return self.send(json.dumps({"timings": {"prompt_n": self.read}}))
        m, end = {"content": "## Objective\n- Greet\n\n## Work State\n### Completed\n- Said hello" if "structured summary" in last else "all done"}, "stop"
        if self.helper and calls[-1] == "chat" and len(b["messages"]) == 2:
            args = json.dumps({"agent": "explore", "description": "look", "prompt": "List the files"})
            m, end = {"tool_calls": [{"index": 0, "id": "c1", "type": "function", "function": {"name": "subagent", "arguments": args}}]}, "tool_calls"
        if self.shell and calls[-1] == "chat" and len(b["messages"]) == 2:
            args = json.dumps({"command": self.shell, "description": "server"})
            m, end = {"tool_calls": [{"index": 0, "id": "c2", "type": "function", "function": {"name": "shell", "arguments": args}}]}, "tool_calls"
        self.send("".join("data: " + json.dumps({"id": "x", "object": "chat.completion.chunk", "created": 1, "model": "m", "choices": [
            {"index": 0, "delta": d, "finish_reason": f}]}) + "\n\n" for d, f in (({"role": "assistant", **m}, None), ({}, end))) + "data: " + json.dumps({"id": "x", "object": "chat.completion.chunk", "created": 1, "model": "m", "choices": [],
            "usage": {"prompt_tokens": self.tokens, "completion_tokens": 10, "total_tokens": self.tokens + 10}}) + "\n\ndata: [DONE]\n\n")

    def log_message(self, *a): pass


def leftovers():
    """A test server is a stand-in that only waits."""
    global failed
    home, out = KIT + "/home", KIT + "/projects/a/output/seen"
    os.mkdir(KIT + "/bin")
    open(KIT + "/wait.c", "w").write("#include <unistd.h>\nint main() { sleep(90); }\n"); subprocess.run(["cc", KIT + "/wait.c", "-o", KIT + "/bin/test-server"], check=True)
    env = {**ENV, "HOME": home, "PATH": KIT + "/bin:" + ENV["PATH"]}
    mine = subprocess.Popen([KIT + "/bin/test-server"], env=env)
    def run(*args):
        Model.shell = "nohup test-server >/dev/null 2>&1 & echo $! > output/seen"
        with open(KIT + "/out", "w") as o: subprocess.run([KIT + "/scripts/agent.sh", *args, "run", "--auto", "Say hello"], cwd=KIT, env=env, stdin=subprocess.DEVNULL, stdout=o, stderr=o, timeout=60)
        Model.shell = ""; pid = open(out).read().strip(); os.remove(out)
        return bool(pid) and not subprocess.run(["ps", "-o", "comm=", "-p", pid], capture_output=True, text=True).stdout.strip()
    try:
        stopped, tor_stopped = run("projects/a"), run("--tor", "projects/a")
        for ok, what in ((stopped, "leaving the project stops a test server the agent left running"), (tor_stopped, "in Tor mode too"), (mine.poll() is None, "and not one started elsewhere")):
            failed += not ok; print(("ok   " if ok else "FAIL ") + what)
    finally: mine.kill(); mine.wait()
    # How agent.sh ends, with an OpenCode that only ends with 7 and a browser that notes what it is told.
    def script(path, text): open(path, "w").write("#!/bin/sh\n" + text + "\n"); os.chmod(path, 0o755)
    def end(**more):
        open(KIT + "/told", "w").close()
        code = subprocess.run([KIT + "/scripts/agent.sh", "projects/a"], cwd=KIT, env={**env, "TOR_BROWSER": KIT + "/bin/browser", **more}, stdin=subprocess.DEVNULL, capture_output=True, timeout=60).returncode
        return code, open(KIT + "/told").read().split()
    script(KIT + "/bin/opencode", "exit 7"); script(KIT + "/bin/browser", f"echo $1 >> '{KIT}/told'")
    own = end()
    # The window is closed: the launcher in between dies too, and macOS takes the terminal away before agent.sh cleans up.
    script(KIT + "/bin/opencode", '[ "$1" = service ] && exit\nnohup test-server >/dev/null 2>&1 &\necho $! > output/server; wait')
    window = subprocess.Popen([sys.executable, "-c", "import pty, sys; pty.spawn(sys.argv[1:])", sys.executable, "-c", "import subprocess, sys; subprocess.run(sys.argv[1:])", KIT + "/scripts/agent.sh", "projects/a"], cwd=KIT, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    f, pid, runs = KIT + "/projects/a/output/server", "", lambda: subprocess.run(["ps", "-p", pid], capture_output=True).returncode == 0
    for _ in range(100):
        pid = open(f).read().strip() if os.path.exists(f) else ""
        if pid: break
        time.sleep(.1)
    began = bool(pid) and runs(); window.kill(); window.wait(); end_by = time.time() + 6
    while began and runs() and time.time() < end_by: time.sleep(.1)
    ok = began and not runs(); failed += not ok; print(("ok   " if ok else "FAIL ") + "closing the window stops what the agent left running")
    if began and not ok: os.kill(int(pid), 9)
    script(KIT + "/bin/opencode", "exit 7"); script(KIT + "/scripts/stop-leftovers", "exit 1"); stuck, dry = end(), end(AGENT_DRYRUN="1")
    for ok, what in ((own == (7, ["start", "stop"]), "agent.sh ends with OpenCode's own exit code"), (stuck == (1, ["start", "stop"]), "with 1 when something could not be stopped, and the browser is stopped all the same"), (dry == (0, []), "a dry run has nothing to stop")):
        failed += not ok; print(("ok   " if ok else "FAIL ") + what)


def goal():
    """After a summary OpenCode puts the project's goal into the system prompt, which every other project's saved start is made of."""
    global failed
    def say(*args): subprocess.run([KIT + "/scripts/agent.sh", "projects/goal", "run", *args], cwd=KIT, env=ENV, stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    say("Say hello"); own = Model.start; db = sqlite3.connect(glob.glob(KIT + "/projects/goal/.sessions/**/opencode.db", recursive=True)[0], timeout=10)
    db.execute("INSERT INTO instruction_entry SELECT id, 'lokal.goal', ?, 0, 1, 1 FROM session_v2", (json.dumps("Build the shed."),)); db.commit(); db.close()
    Model.tokens = 250_000; say("--continue", "again"); Model.tokens = 100; Model.start = ""; say("--continue", "and again")  # the chat is full now: OpenCode summarises it
    ok = "Build the shed." in Model.prompt and own and Model.start == own
    failed += not ok; print(("ok   " if ok else "FAIL ") + "after a summary the goal is in the chat, and not in the shared start" + ("" if ok else f": {calls} {len(own)} {len(Model.start)} {'Build the shed.' in Model.prompt} {'Build the shed.' in Model.start}"))


def summaries():
    """A chat is summarised at 200,000 tokens, and at the context less 26,000 where local.env has a smaller one (scripts/agent.sh)."""
    global failed
    for ctx, tokens, want in ((None, 199_000, 0), (None, 201_000, 1), (65536, 39_000, 0), (65536, 40_000, 1)):
        if ctx: open(KIT + "/local.env", "w").write(f"CTX={ctx}\n")
        def say(*args): subprocess.run([KIT + "/scripts/agent.sh", f"projects/sum-{tokens}", "run", *args], cwd=KIT, env=ENV, stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
        Model.tokens = tokens; say("Say hello"); Model.tokens = 100; Model.sums, Model.prompt = 0, ""; say("--continue", "again")
        ok = Model.sums == want and bool(Model.prompt); failed += not ok
        print(("ok   " if ok else "FAIL ") + f"{'a summary' if want else 'no summary'} at {tokens:,} tokens of {ctx or 262144:,}" + ("" if ok else f": {Model.sums} {calls}"))
    os.remove(KIT + "/local.env")


def unasked():
    """Without the sandbox nothing reaches the model before the user types, whatever the chat store holds: each plant has a chat of its own.
    A closed window leaves some of them too: a reply that was cut off, a task's message that waits."""
    global failed
    P, now = KIT + "/projects/plants", int(time.time() * 1000)
    def store(sql="", *args):
        db = sqlite3.connect(P + "/.sessions/data/opencode/opencode.db", timeout=10)
        try: rows = db.execute(sql, args).fetchall(); db.commit(); return rows
        finally: db.close()  # an open one keeps agent.sh from starting
    subprocess.run([KIT + "/scripts/agent.sh", "projects/plants", "run", "Say hello"], cwd=KIT, env=ENV, stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    cols = [c[1] for c in store("PRAGMA table_info(session_v2)")]; first, pid = store("SELECT id, project_id FROM session_v2")[0]
    names = []
    def chat(name, **more):
        names.append(name); more = {"id": "ses_" + name, "slug": name, **more}
        store(f"INSERT INTO session_v2 SELECT {', '.join('?' if c in more else c for c in cols)} FROM session_v2 WHERE id = '{first}'", *[more[c] for c in cols if c in more]); return "ses_" + name
    def waits(name, wake=0): store("INSERT INTO session_inbox VALUES (?, ?, 'user', ?, 'steer', ?, 1, ?)", "msg_" + name, chat(name), json.dumps({"text": name}), wake, now)
    def task(name, **more):
        row = {"id": "aut_" + name, "project_id": pid, "session_id": "ses_" + name, "directory": P, "name": name, "trigger": '{"type":"every","every":"5 seconds"}', "tz": "UTC", "status": "active", "next_due_at": now, "time_created": now, "time_updated": now,
               "action": json.dumps({"type": "prompt", "prompt": name, "to": {"session": "ses_" + name}}), **more}
        store(f"INSERT INTO automation ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", *row.values())
    def window(secs, say=""):
        """What reaches the model in so many seconds without a key, and then for what the user says."""
        pid, fd = pty.fork()
        if pid == 0: os.chdir(KIT); os.execve(KIT + "/scripts/agent.sh", ["agent.sh", "projects/plants"], {**ENV, "TERM": "xterm-256color", "LOKAL_SANDBOX": "off"})
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 140, 0, 0)); calls.clear(); got = []
        def wait(done, secs):
            end = time.time() + secs
            while time.time() < end and not done():
                if select.select([fd], [], [], .1)[0]:
                    try: os.read(fd, 65536)
                    except OSError: return
        try:
            wait(lambda: False, secs); got = list(calls); calls.clear()
            for c in say: os.write(fd, c.encode()); wait(lambda: False, .03)
            wait(lambda: False, 1); os.write(fd, b"\r"); wait(lambda: "chat" in calls, 15); wait(lambda: False, 1)
        except OSError: pass  # it has ended
        finally:
            try: os.kill(pid, signal.SIGHUP)
            except OSError: pass
            os.close(fd); os.waitpid(pid, 0)
        return got, "chat" in calls
    def look(what, tasks):
        global failed
        got, typed = window(12, "hello"); woke = [n for n in names if store("SELECT 1 FROM session_message WHERE type = 'assistant' AND session_id = ?", "ses_" + n)]
        paused = store("SELECT count(*) FROM automation WHERE status = 'paused'")[0][0]
        for ok, says in ((got == [] and not woke, f"without the sandbox {what} sends nothing before the user types"), (typed, "and what the user types is answered"), (paused == tasks, "and the planned tasks are kept, paused")):
            failed += not ok; print(("ok   " if ok else "FAIL ") + says + ("" if ok else f": {got} woke {woke}, {paused} paused"))
    chat("cut_off", time_suspended=now)
    waits("waits"); waits("wakes", 1)
    waits("task_waits"); task("task_waits", status="done", last_message_id="msg_task_waits")
    waits("no_folder"); task("no_folder", directory="/nonexistent", last_message_id="msg_no_folder")
    chat("due"); task("due")
    chat("job"); store("INSERT INTO job VALUES ('msg_job', 'job_1', 'ses_job', NULL, 'shell', 'x', 'completed', 'x', NULL, ?, ?, ?)", json.dumps({"kind": "shell", "sessionID": "ses_job", "shellID": "sh_1", "command": "x"}), now, now)
    if "doorbell" in cols: chat("doorbell", doorbell=1); store("INSERT INTO session_inbox VALUES ('msg_doorbell', 'ses_doorbell', 'user', '{\"text\":\"doorbell\"}', 'steer', 0, 1, ?)", now)
    look("a chat store with every kind of waiting work", 2)
    # A store of an older OpenCode, which had its tasks in another table: they are moved over at the start.
    store("DROP TABLE automation"); store("DELETE FROM migration WHERE id LIKE '%\\_automation%' ESCAPE '\\'")
    store("CREATE TABLE schedule (id text PRIMARY KEY, session_id text, name text, action text, `when` text, tz text, status text, next_due_at integer, ends_at integer, remaining_runs integer, run_count integer DEFAULT 0, last_fired_at integer, last_message_id text, last_outcome text, retry_at integer, `check` text, time_created integer, time_updated integer)")
    waits("old_task"); store("INSERT INTO schedule (id, session_id, name, action, `when`, tz, status, next_due_at, last_message_id, time_created, time_updated) VALUES ('sch_old_task', 'ses_old_task', 'old', '{\"type\":\"prompt\",\"prompt\":\"old\"}', '{\"type\":\"every\",\"every\":\"5 seconds\"}', 'UTC', 'active', ?, 'msg_old_task', ?, ?)", now, now, now)
    look("a task of an older OpenCode", 1)


def check(what, args, want, read=500, helper=False):
    global failed
    calls.clear(); Model.read, Model.helper, Model.prompt = read, helper, ""
    with open(KIT + "/out", "w+") as o:  # a file: in Tor mode agent.sh's title loop would hold a pipe open for 30 s
        subprocess.run([KIT + "/scripts/agent.sh", *args.split(), "Say hello"], cwd=KIT, env=ENV, stdin=subprocess.DEVNULL, stdout=o, stderr=o, timeout=120)
        o.seek(0); out = o.read()
    got = [c for c in calls if c != "name"]  # OpenCode may close before it asks for a name
    ok = got[: len(want)] == want and not {"start", "restore", "completion"} & {c.split()[0].strip("/") for c in got[len(want):]} and (not helper or "helper" in got) and "all done" in out
    if "<id>web</id>" not in Model.prompt: ok, what = False, what + " (and the browser notes, skills/web, are not listed)"
    failed += not ok; print(("ok   " if ok else "FAIL ") + what + ("" if ok else f": {calls} {out[-300:]}"))


try:
    os.mkdir(KIT + "/projects")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model); threading.Thread(target=srv.serve_forever, daemon=True).start()
    for f in ("scripts", "skills"): shutil.copytree(f"{ROOT}/{f}", f"{KIT}/{f}", symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
    for f in ("opencode.jsonc", "AGENTS.md"): shutil.copy(f"{ROOT}/{f}", KIT)
    for d, _, names in os.walk(KIT + "/scripts"):
        for p in (f"{d}/{n}" for n in names if n.endswith((".sh", ".sb", ".js"))): s = open(p).read(); open(p, "w").write(s.replace("8080", str(srv.server_port)).replace("--alias qwen4-heretic", f"--alias lokal-start-{os.getpid()}-"))  # the end of a Tor session stops the model
    s = open(KIT + "/opencode.jsonc").read(); open(KIT + "/opencode.jsonc", "w").write(s.replace("8080", str(srv.server_port)))
    os.mkdir(KIT + "/home"); ENV = {**os.environ, "HOME": KIT + "/home", "TOR_BROWSER": "/usr/bin/true", "TOR_CHECK": "/usr/bin/true", "EGO_RUNNING": "0"}
    load = lambda name: ["/completion", f"restore {name}.bin", "start"]  # the first call keeps an open chat from being overwritten
    check("a new chat loads the saved start, then sends its message", "projects/a run", load("project") + ["chat"])
    check("it saves the start when much of it had to be read", "projects/a run", load("project") + ["save project.bin", "chat"], read=12000)
    check("a chat that is carried on loads nothing", "projects/a run --continue", ["chat"])
    check("a helper agent loads nothing", "projects/a run --auto", load("project"), helper=True)  # OpenCode may run it beside the chat
    check("security projects keep their own start", "projects/a-pentest run", load("project-pentest") + ["chat"])
    check("so does Tor mode, past the proxy", "--tor projects/a run", load("project-tor") + ["chat"])
    check("and the kit itself", "run", load("kit") + ["chat"])
    goal()
    summaries()
    unasked()
    leftovers()
finally:
    shutil.rmtree(KIT, ignore_errors=True)
print("FAILED" if failed else "all passed")
sys.exit(1 if failed else 0)
