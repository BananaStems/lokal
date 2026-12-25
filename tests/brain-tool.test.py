"""The tool brain_search (scripts/brain-search), in the real OpenCode with a stand-in for the model. Usage: python3 tests/brain-tool.test.py
No real model is touched. Run it again after an OpenCode update."""
import http.server, io, json, os, re, shutil, subprocess, tempfile, threading
from opencode_screen import ROOT, T, READY, Model, OpenCode, check, run

class Calls(Model):
    """"find:a+b" calls brain_search with the words, "do:shell" runs a command, "do:tell" gives an answer."""
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"])); self.rfile = io.BytesIO(body)
        b = json.loads(body or b"{}")
        if "messages" not in b: return self.reply("{}", "application/json")  # scripts/session-start loading a saved start
        last = b["messages"][-1]
        if b.get("tools"): self.offered.append({t["function"]["name"] for t in b["tools"]})
        if last.get("role") == "tool" and b["messages"][-2]["tool_calls"][0]["function"]["name"] == "brain_search":
            self.found.append(last["content"] if isinstance(last["content"], str) else "".join(c.get("text", "") for c in last["content"]))
        super().do_POST()

    def answer(self, said, sums, tools, out):
        def call(name, args):
            out({"role": "assistant", "tool_calls": [{"index": 0, "id": "c1", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}); out({}, "tool_calls")
        word = re.search(r"find:([\w+]+)", said)
        if word and "brain_search" in tools: call("brain_search", {"query": word[1].replace("+", " ")})
        elif "do:shell" in said: call("shell", {**{k: "wait" for k in tools["shell"].get("required", [])}, "command": "printf 'wom%s\\n' bat"})
        elif "do:tell" in said: out({"role": "assistant", "content": "The kingfisher nests in the bank."}); out({}, "stop")
        else: super().answer(said, sums, tools, out)


def stand_in():
    """A stand-in of its own for each test, as they run side by side. offered: the tools' names per request of a chat; found: the tool's results."""
    return type("Stand", (Calls,), {"offered": [], "found": []})


def screen():
    calls = stand_in(); offered, found = calls.offered, calls.found
    def start(**env): return OpenCode("tool", server=calls, plugins=[ROOT + "/scripts/brain-search"], **env)
    def find(o, word):
        n = len(found); o.type("find:" + word); o.until(lambda s: len(found) > n, 20); o.until(lambda s: False, 1)
        return found[-1] if len(found) > n else "no result"
    o = start(); o.until(READY)
    o.type("do:tell"); o.until("kingfisher", 20)
    o.type("do:shell"); o.until("Reply number one.", 20)
    o.type("!echo pla\"\"typus"); o.until("platypus"); o.until(lambda s: False, 1)
    o.ctrl_x("n"); o.until("Ask anything")
    o.type("The galah sits on the fence."); o.until("Reply number one.", 20)
    o.type("/compact"); o.until("Build the shed", 20); o.until(lambda s: False, 1)
    r = find(o, "galah")
    check(any("brain_search" in t for t in offered), "the model is offered brain_search")
    check("The galah sits on the fence." in r, f"a line said before /compact is found: {r}")
    for word, has, what in (("kingfisher", "The kingfisher nests in the bank.", "an answer"), ("printf", "printf 'wom%s", "a command"),
                            ("wombat", "wombat", "a command's output"), ("platypus", "pla\"\"typus\nplatypus", "a command the user ran")):
        r = find(o, word)
        check("chat of " in r and has in r and "could not be" not in r, f"{what} of an earlier chat is found: {r}")
    o.close()
    o = start(XDG_DATA_HOME=f"{T}/tool/tor-data"); o.until(READY)
    r = find(o, "kingfisher")
    check(r.startswith("Nothing found") and "nests" not in r, f"another list's chats are not found: {r}")
    o.close()


def sandboxed():
    """By scripts/agent.sh, on a copy of the kit with the stand-in's port and a made-up home folder."""
    calls = stand_in(); found = calls.found
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), calls); srv.busy, srv.daemon_threads = False, True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    os.makedirs(ROOT + "/work", exist_ok=True)
    kit = tempfile.mkdtemp(prefix="tool test ", dir=ROOT + "/work")
    try:
        for f in ("scripts", "skills"): shutil.copytree(f"{ROOT}/{f}", f"{kit}/{f}", symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
        for f in ("opencode.jsonc", "AGENTS.md"): shutil.copy(f"{ROOT}/{f}", kit)
        for f in [kit + "/opencode.jsonc"] + [f"{d}/{n}" for d, _, names in os.walk(kit + "/scripts") for n in names if n.endswith((".sh", ".sb", ".js"))]:
            s = open(f).read(); open(f, "w").write(s.replace("8080", str(srv.server_port)).replace("--alias qwen4-heretic", f"--alias lokal-tool-{os.getpid()}-"))  # the end of a Tor session stops the model
        os.makedirs(kit + "/home"); os.mkdir(kit + "/projects")
        env = {**{k: v for k, v in os.environ.items() if not k.startswith(("OPENCODE", "LOKAL", "XDG_"))}, "HOME": kit + "/home", "TOR_BROWSER": "/usr/bin/true", "TOR_CHECK": "/usr/bin/true", "EGO_RUNNING": "0"}
        subprocess.run([kit + "/scripts/new-project.sh", kit + "/projects/a"], env=env, check=True, capture_output=True)
        open(kit + "/projects/a/brain/notes.md", "w").write("The echidna lives under the deck.\n")
        for args, index in (([], ".sessions/data/brain-search.db"), (["--tor"], ".sessions/tor/data/brain-search.db")):
            n = len(found)
            with open(kit + "/out", "w+") as o:  # a file: in Tor mode agent.sh's title loop would hold a pipe open
                subprocess.run([kit + "/scripts/agent.sh", *args, "projects/a", "run", "--auto", "find:echidna"], cwd=kit, env=env, stdin=subprocess.DEVNULL, stdout=o, stderr=o, timeout=50)
                o.seek(0); out = o.read()
            r = found[-1] if len(found) > n else "no result: " + out[-300:]
            check("echidna lives under the deck" in r and "could not be" not in r and os.path.isfile(f"{kit}/projects/a/{index}"), f"in agent.sh's sandbox the notes and chats are searched, index at {index}: {r}")
    finally:
        srv.shutdown(); shutil.rmtree(kit, ignore_errors=True)


run(screen, sandboxed)
