"""The saved start of a new chat (scripts/session-start), in the real OpenCode with a stand-in for the model. Usage: python3 tests/saved-start.test.py
Works on a copy of the kit's scripts with another port, so a real model is never touched. Run it again after an OpenCode update."""
import http.server, json, os, shutil, subprocess, sys, tempfile, threading

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.makedirs(ROOT + "/work", exist_ok=True)
KIT = tempfile.mkdtemp(prefix="start test ", dir=ROOT + "/work")
calls, failed = [], 0


class Model(http.server.BaseHTTPRequestHandler):
    read, helper, prompt = 0, False, ""  # tokens the start takes to read; start a helper agent first; the last chat's system prompt

    def send(self, body):
        self.send_response(200); self.end_headers(); self.wfile.write(body.encode())

    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "messages" not in b:
            calls.append(f"{self.path.split('=')[-1]} {b.get('filename', '')}".strip()); return self.send("{}")
        last, tools = str(b["messages"][-1]["content"]), {t["function"]["name"] for t in b.get("tools", [])}
        calls.append("name" if not tools else "helper" if "subagent" not in tools else "start" if last == "hi" else "chat")
        if calls[-1] == "chat": Model.prompt = " ".join(str(m["content"]) for m in b["messages"] if m["role"] == "system")
        if not b.get("stream"): return self.send(json.dumps({"timings": {"prompt_n": self.read}}))
        m, end = {"content": "all done"}, "stop"
        if self.helper and calls[-1] == "chat" and len(b["messages"]) == 2:
            args = json.dumps({"agent": "explore", "description": "look", "prompt": "List the files"})
            m, end = {"tool_calls": [{"index": 0, "id": "c1", "type": "function", "function": {"name": "subagent", "arguments": args}}]}, "tool_calls"
        self.send("".join("data: " + json.dumps({"id": "x", "object": "chat.completion.chunk", "created": 1, "model": "m", "choices": [
            {"index": 0, "delta": d, "finish_reason": f}]}) + "\n\n" for d, f in (({"role": "assistant", **m}, None), ({}, end))) + "data: [DONE]\n\n")

    def log_message(self, *a): pass


def check(what, args, want, read=500, helper=False):
    global failed
    calls.clear(); Model.read, Model.helper, Model.prompt = read, helper, ""
    with open(KIT + "/out", "w+") as o:  # a file: in Tor mode agent.sh's title loop would hold a pipe open for 30 s
        subprocess.run([KIT + "/scripts/agent.sh", *args.split(), "Say hello"], cwd=KIT, env=ENV, stdin=subprocess.DEVNULL, stdout=o, stderr=o, timeout=120)
        o.seek(0); out = o.read()
    got = [c for c in calls if c != "name"]  # OpenCode may close before it asks for a name
    ok = got[: len(want)] == want and not {"start", "completion"} & {c.strip("/") for c in got[len(want):]} and "all done" in out
    if "<id>web</id>" not in Model.prompt: ok, what = False, what + " (and the browser notes, skills/web, are not listed)"
    failed += not ok; print(("ok   " if ok else "FAIL ") + what + ("" if ok else f": {calls} {out[-300:]}"))


try:
    os.mkdir(KIT + "/projects")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model); threading.Thread(target=srv.serve_forever, daemon=True).start()
    for f in ("scripts", "skills"): shutil.copytree(f"{ROOT}/{f}", f"{KIT}/{f}", symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
    for f in ("opencode.jsonc", "AGENTS.md"): shutil.copy(f"{ROOT}/{f}", KIT)
    for d, _, names in os.walk(KIT + "/scripts"):
        for p in (f"{d}/{n}" for n in names if n.endswith((".sh", ".sb", ".js"))): s = open(p).read(); open(p, "w").write(s.replace("8080", str(srv.server_port)))
    s = open(KIT + "/opencode.jsonc").read(); open(KIT + "/opencode.jsonc", "w").write(s.replace("8080", str(srv.server_port)))
    ENV = {**os.environ, "TOR_BROWSER": "/usr/bin/true", "TOR_CHECK": "/usr/bin/true", "EGO_RUNNING": "0"}
    load = lambda name: ["/completion", f"restore {name}.bin", "start"]  # the first call keeps an open chat from being overwritten
    check("a new chat loads the saved start, then sends its message", "projects/a run", load("project") + ["chat"])
    check("it saves the start when much of it had to be read", "projects/a run", load("project") + ["save project.bin", "chat"], read=12000)
    check("a chat that is carried on loads nothing", "projects/a run --continue", ["chat"])
    check("a helper agent loads nothing", "projects/a run --auto", load("project") + ["chat", "helper"], helper=True)
    check("security projects keep their own start", "projects/a-pentest run", load("project-pentest") + ["chat"])
    check("so does Tor mode, past the proxy", "--tor projects/a run", load("project-tor") + ["chat"])
    check("and the kit itself", "run", load("kit") + ["chat"])
finally:
    shutil.rmtree(KIT, ignore_errors=True)
print("FAILED" if failed else "all passed")
sys.exit(1 if failed else 0)
