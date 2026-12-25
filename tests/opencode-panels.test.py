"""Lokal's panels and the way back to the launcher, in the real OpenCode. Usage: python3 tests/opencode-panels.test.py"""
import html, http.server, io, json, os, re, subprocess, threading

from opencode_screen import DIM, MID, READY, ROOT, T, Model, OpenCode, check, request, run


AMBER, GOAL = (255, 175, 0), "- Launch the new client site by February, with a booking form and one page for each service."  # three lines in the sidebar


class Connector(Model):
    """An MCP server without tools. /login wants a sign-in, the rest answers once `go` is set."""
    go = threading.Event()

    def do_GET(self): self.send_error(405)

    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/login": return self.send_error(401)
        self.go.wait(20)
        got = {"initialize": {"protocolVersion": "2025-11-25", "capabilities": {"tools": {}}, "serverInfo": {"name": "stand-in", "version": "1"}}, "tools/list": {"tools": []}}.get(b["method"])
        if got: self.reply(json.dumps({"jsonrpc": "2.0", "id": b["id"], "result": got}), "application/json")
        else: self.send_response(202); self.end_headers()


class Asks(Model):
    """The AI asks a question."""
    def answer(self, said, sums, tools, out):
        if not tools: return super().answer(said, sums, tools, out)
        ask = {"questions": [{"question": "Which colour?", "header": "Colour", "options": [{"label": "Red", "description": "Like a barn"}]}]}
        out({"tool_calls": [{"index": 0, "id": "c1", "type": "function", "function": {"name": "question", "arguments": json.dumps(ask)}}]}); out({}, "tool_calls")


class Counts(Model):
    """Counts how often the sidebar asks whether the model is there."""
    def do_GET(self):
        self.server.asked = getattr(self.server, "asked", 0) + (self.path == "/health"); super().do_GET()


class Keeps(Model):
    """Keeps the text of what the AI is sent; a request for a name is left out."""
    def answer(self, said, sums, tools, out):
        if tools: self.server.got.append("\n".join(m["content"] if isinstance(m["content"], str) else json.dumps(m["content"], ensure_ascii=False) for m in self.chat if m.get("content")))
        super().answer(said, sums, tools, out)

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"])); self.rfile = io.BytesIO(body); self.chat = json.loads(body)["messages"]; super().do_POST()


def side(o): return [r[o.cols - 52:] for r in o.screen().split("\n")]


def sidebar():
    web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Connector); web.daemon_threads = True; threading.Thread(target=web.serve_forever, daemon=True).start()
    at = lambda url, **more: {"type": "remote", "protocol": "legacy", "url": url, **more}; here = f"http://127.0.0.1:{web.server_port}"
    o = OpenCode("sidebar", goal=GOAL, mcp={"docs": at(here), "gone": at("http://127.0.0.1:9"), "mail-and-calendar": at(here + "/login"), "switched-off": at(here, disabled=True)})
    has = lambda name, state: lambda s: re.search(rf"║ {name} +{state} +║", s)
    o.until(READY); o.type("hello"); o.until("52,430 of")
    check(all(o.until(has(*r)) for r in (("docs", "○ connecting"), ("gone", "○ error"), ("mail-and-calend…", "○ sign in"))), "the status has a row for each connector, a long name cut")
    check("switched-off" not in o.screen() and "Connected" not in o.screen() and "Disabled" not in o.screen(), "none for a disabled one, and OpenCode's own block does not repeat them")
    ink = {w: o.pens[y][r.index(w)][2] for y, r in enumerate(o.screen().split("\n")) for w in ("○ error", "○ sign in", "○ connecting") if w in r}
    check([ink.get(w) == AMBER for w in ("○ error", "○ sign in", "○ connecting")] == [True, True, False], "error and sign in are amber")
    Connector.go.set(); check(o.until(has("docs", "● connected")), "a row follows its connector live")
    o.until(lambda s: "Open MCP servers" not in s); s = side(o)  # OpenCode's own pop-ups about them cover the top
    check("┌───" in s[1] and s[2].strip(" │") == "◄ Back to projects" and "└───" in s[3] and not "".join(s[4:6]).strip(), "Back to projects is at the top of the sidebar, with two empty rows below it")
    check(o.pens[2][96] == ((0, 0, 0), False, MID), "it is outlined, with no fill")
    jar = [re.search(r"║ (▄{15}) ║", r) for r in s[7:14]]
    check(all(jar) and {p[0] for p in o.pens[7][88 + jar[0].start(1):88 + jar[0].end(1)]} == {(0, 0, 0)}, "the brain's tank touches no edge of its box")
    check(re.findall(r"╔═ (\w+) ═", "\n".join(s)) == ["IDLE", "GOAL", "STATUS", "CONTEXT"] and "\n".join(s).count("╚═") == 4 and "═╦═ BRAIN ═" in s[6] and "═╩═" in s[15], "a goal of three lines and three connectors fit a 140x40 window")
    check("service." in s[19] and "client-site" not in "\n".join(s) and "═ CONTEXT ═" in s[35] and "═══╝" in s[38], "the context is flush with the bottom, with no project path above it")
    own, end = o.pens[1][88][0], max([y for y, r in enumerate(s[:34]) if "═╝" in r], default=0)
    bad = [y for y in range(1, 40) if [p[0] == own for p in o.pens[y][88:]] != ([True] * 2 + [False] * 47 + [True] * 3 if y <= end or 35 <= y <= 38 else [True] * 52)]
    check(own and end and not bad, f"the panels are one black block at the top and one at the bottom, as wide, with no stripes {bad or ''}")
    o.click("○ error"); check(o.until("Search MCP servers", 3), "a click on a connector opens OpenCode's list"); o.close()


def brain():
    """The brain in its tank shows what it holds."""
    b = f"{T}/brain/projects/client-site/brain"
    def write(name, n): f = f"{b}/notes/{name}.md"; os.makedirs(os.path.dirname(f), exist_ok=True); open(f, "w").write("x" * n)
    write("a", 3050); open(b + "/INDEX.md", "w").write("".join(f"## {part}\n\n" for part in "Goal Doing Next Done Decisions Notes".split()))
    o = OpenCode("brain"); o.until(READY); o.type("hello"); o.until("52,430 of")
    y = next(y for y, r in enumerate(o.screen().split("\n")) if " BRAIN " in r); row = "".join(o.cells[y]); x = row.index(" BRAIN ")
    left, right = max(row.rfind(c, 0, x) for c in "╔╦") + 1, row.index("╗", x)
    end = next(n for n in range(y + 1, o.rows) if o.cells[n][left] == "═") - 1  # the line under the tank
    def label():
        t = "".join(o.cells[end][left:right]); return t.strip(), o.pens[end][left + len(t) - len(t.lstrip())][2]
    def covers():  # pixels of the brain: nothing else in the tank is as bright with so little blue
        return sum(max(p) > 150 and p[2] < 140 and p[1] > p[0] for r in o.pens[y + 1:end] for c in r[left:right] for p in (c[0] or (0, 0, 0), c[2] or (0, 0, 0)))
    def shows(text): return o.until(lambda s: label()[0] == text, 8) and label()[1] == (135, 255, 135)
    o.until(lambda s: covers() > 5, 6); small = covers()
    check(shows("3.1K chars") and small > 5, f"the line under the tank says how much the brain holds, in green {label()} {small}")
    write("old/b", 41000); os.symlink(f"{b}/notes/old/b.md", b + "/notes/link.md")
    check(shows("44K chars"), f"files in folders of notes/ count, links do not {label()}")
    write("c", 1_150_000)
    check(shows("1.2M chars") and o.until(lambda s: covers() > 1.5 * small, 8), f"a bigger brain covers more of the tank, and stays green {label()} {small} {covers()}")
    o.close()


def low():
    o = OpenCode("low", rows=30, goal=GOAL); o.until(READY); o.type("hello"); o.until("52,430 of")
    held = lambda: "═ CONTEXT ═" in side(o)[25] and "═══╝" in side(o)[28]
    check(held() and "◄ Back to projects" in side(o)[2] and "AI model" not in o.screen(), "in a 140x30 window the context stays at the bottom, and the rest is cut above it")
    os.write(o.fd, b"\x1b[<65;115;10M" * 9); check(o.until("AI model", 3) and held() and "◄ Back to projects" not in o.screen(), "the wheel scrolls the rest"); o.close()


def name():
    """The chat's name is in its tab only. Every drawing counts, as it may not flash up either."""
    above = set()  # what the sidebar had above the button, which starts one row higher until OpenCode draws its tabs
    each = lambda s: above.add("".join(r[o.cols - 52:] for r in s.split("\n")[1:6]).split("◄ Back to projects")[0].strip(" ┌─┐│"))
    tab = lambda name, n=1: lambda s: s.split("\n")[0].count(name) == n
    def after(what, *signs):
        there = all([o.until(w) for w in signs]) and "◄ Back to projects" in side(o)[2]
        check(there and above == {""}, f"no name in the sidebar, not even for a moment: {what} {above - {''} or ''}"); above.clear()
    o = OpenCode("name"); o.each = each
    o.until(READY); o.type("hello"); after("a new chat", "Reply number one.", tab("A chat"))
    o.ctrl_x("n"); o.until("Ask anything"); o.type("second"); after("a second one", "Reply number one.", tab("A chat", 2))
    o.ctrl_x("1"); after("the first tab", "┃  hello"); o.ctrl_x("2"); after("the second tab", "┃  second")
    gone = lambda s: "◄ projects" in s and "STATUS" not in s
    o.resize(100, 40); o.until(gone); o.resize(140, 40); after("a narrow window and a wide one again", "STATUS")
    o.ctrl_x("b"); o.until(gone); o.ctrl_x("b"); after("the sidebar hidden and shown", "STATUS")
    o.type("/rename Garden shed"); after("a new name", tab("Garden shed"))
    o.resize(100, 40); after("the sidebar over the chat in a narrow window", "STATUS"); o.close()
    o = OpenCode("name", LOKAL_UI="1"); o.each = each; after("the next start", "Reply number one.", tab("Garden shed"), "STATUS"); o.close()


def worm():
    o = OpenCode("worm", goal="- Launch the site by February.", LOKAL_START="project-tor.bin", AGENT_PERF="1")
    o.until(READY); o.type("work"); seen = []
    def note(s):
        now = next((w for w in ("THINKING", "DOING", "IDLE") if f" {w} " in s), None)
        if now and seen[-1:] != [now]: seen.append(now)
        return "DOING" in seen and seen[-1] == "IDLE"  # it may think again after the command
    check(o.until(note, 15) and seen.index("THINKING") < seen.index("DOING"), f"the worm goes from thinking to doing to idle {seen}")
    check(o.until("Launch the site by February.") and "not the goal" not in o.screen(), "the goal comes from the project's brain, that section only")
    art = [pen[1] for r, p in zip(o.cells, o.pens) for ch, pen in zip(r[90:], p[90:]) if ch == "▄"]
    check(len(art) > 10 and all(art), "the worm's half blocks are underlined, so no thin lines show through")
    check(re.search(r"Tor +ON", o.screen()) and re.search(r"Performance +ON", o.screen()), "Tor and performance show as on")
    check(re.search(r"Memory +\d+ of \d+ GB", o.screen()) and "48 tok/s" in o.screen(), "memory and model speed show")
    check(o.until(lambda s: re.search(r"◄ projects +Tor +Perf +\d+/\d+ GB", s)), "the bottom line shows the same, short")
    o.click("◄ Back to projects"); check(o.until(None, 5) and o.code == 0, "the sidebar button leaves"); o.close()


def context():
    o = OpenCode("context", goal="- Launch the site by February. Then show it to the neighbours, e.g. at a party.")
    o.until(READY); o.type("hello")
    check(o.until("52,430 of 200,000 tokens (26%)"), "the context shows as tokens and percent of where the chat is summarised")
    y = next((y for y, r in enumerate(o.screen().split("\n")) if "52,430 of" in r), 1); bar = [p[0] for p in o.pens[y - 1]]
    full, empty = bar.count(MID), bar.count(DIM)
    check(full + empty > 25 and abs(full - .26 * (full + empty)) <= 1, f"the bar above it is filled to match ({full} of {full + empty})")
    check("% used" not in o.screen(), "OpenCode's own context block does not repeat it")
    check(o.until("Launch the site by February.") and "neighbours" not in o.screen(), "the sidebar has the goal's first sentence only")
    o.click("GOAL"); check(o.until("when the chat reaches its limit, or with /compact.") and "neighbours, e.g. at a party." in o.screen(), "a click on the goal shows all of it, and that there is no summary yet")
    os.write(o.fd, b"\x1b"); check(o.until(lambda s: "Latest summary" not in s, 3), "esc closes the pop-up")
    o.type("/compact"); check(o.until("Counted after the next reply"), "after a summary the size is unknown until the next reply")
    popup = lambda text: lambda s: any(text in r[26:114] for r in s.split("\n"))  # the chat behind it shows the summary too
    o.click("GOAL"); check(o.until(popup("Build the shed")) and not popup("Step 60 is done")(o.screen()), "the click now shows the chat's latest summary")
    os.write(o.fd, b"\x1b[F"); check(o.until(popup("Step 60 is done"), 3), "which scrolls to its end")
    o.close()


def context_small():
    o = OpenCode("context-small", context=65536)
    o.until(READY); o.type("hello")
    check(o.until("52,430 of 39,536 tokens"), "a smaller context is counted to 26,000 short of it"); o.close()


def goal():
    """The AI has the project's goal word for word, also after a summary."""
    def held(text): return f"The primary goal of this project, word for word:\n{text}\nKeep every step in line with it."
    def write(text): open(f"{T}/goal/projects/client-site/brain/INDEX.md", "w").write(f"# Brain index\n\n## Goal\n{text}\n\n## Doing\n- not the goal\n")
    def ask(o, text):
        """What the AI is sent with this message."""
        n = len(o.model.got); o.until(lambda s: False, 1); o.type(text); o.until(lambda s: len(o.model.got) > n and "interrupt" not in s); return o.model.got[-1]
    def begin(**env): o = OpenCode("goal", server=Keeps, goal="- Launch the site.\n- Then <b>rest</b> & see.", **env); o.model.got = []; o.until(READY); return o
    first, new, CHANGED = held("Launch the site.\nThen <b>rest</b> & see."), held("Paint the shed."), "The project's goal has changed"
    o = begin(); o.type("work"); o.until(lambda s: len(o.model.got) > 1, 15); one, two = (o.model.got + ["", ""])[:2]
    check(one and "primary goal" not in one and "Launch the site" not in one, "a chat's first request is without the goal")
    check(two.count(html.escape(first, False)) == 1 and "┃  second" not in o.screen(), "the next one has it word for word, after a tool call in the first turn")  # OpenCode writes & < > so in a message, and plain after a summary
    said = ask(o, "second"); check(said.count("primary goal") == 1, "the next turn too")
    o.until(lambda s: False, 3.5); said = ask(o, "third"); check(said.count("primary goal") == 1 and CHANGED not in o.screen(), "and it is given once only")
    n = len(o.model.got); o.type("/compact"); o.until(lambda s: len(o.model.got) > n); o.until("Counted after the next reply"); said = ask(o, "fourth")
    check(said.count(first) == 1 and "conversation-checkpoint" in said, "after a summary it is still there, once")
    write("- Paint the shed."); check(o.until(CHANGED, 8), "a changed goal is said on the screen")
    said = ask(o, "fifth"); check(said.count(new) == 1 and said.rfind(new) > said.rfind(first) > 0, "and is in the next request")
    o.until(lambda s: CHANGED not in s, 10); write(""); check(o.until(CHANGED, 8), "so is one that is gone")
    said = ask(o, "sixth"); check(said.rfind('"lokal.goal" no longer applies') > said.rfind(new) > 0, "and it is taken out"); o.close()
    write("- Paint the shed."); o = begin(LOKAL_UI="1"); o.until("┃  sixth"); said = ask(o, "seventh")
    check(said.rfind(new) > said.rfind("no longer applies") and CHANGED not in o.screen(), "a chat that is opened again has the goal of the day"); o.close()


def small():
    o = OpenCode("small", cols=80, rows=24, ALL_PROXY="socks5h://127.0.0.1:9", LOKAL_START="project.bin")  # a proxy of the user's own is no Tor
    o.until(READY); o.type("hello"); o.until("Reply number one.")
    check(o.until(lambda s: re.search(r"◄ projects +\d+/\d+ GB", s)) and "STATUS" not in o.screen(), "an 80x24 window has the bottom line, without Tor and Perf when off")
    o.click("◄ projects"); check(o.until(None, 5) and o.code == 0, "the bottom button leaves"); o.close()
    o = OpenCode("small", cols=80, rows=24, LOKAL_UI="1")
    check(o.until("Reply number one."), "a project opens at its last chat")
    o.until("◄"); o.ctrl_x("p")
    check(o.until(None, 5) and o.code == 0, "ctrl+x p leaves"); o.close()


def fresh():
    o = OpenCode("fresh", cols=80, rows=24, LOKAL_UI="1")
    o.until(READY); o.until(lambda s: False, 1.5)
    check("Ask anything" in o.screen() and "Expected" not in o.screen(), "a project with no chats opens on the start screen, with no error")
    o.type("/projects"); check(o.until(None, 5) and o.code == 0, "/projects leaves"); o.close()


def running():
    o = OpenCode("running", busy=True)
    o.until(READY); o.type("slow"); o.until(" THINKING ")
    o.click("◄ Back to projects"); check(o.until(lambda s: "Stop the reply?" in s and "◄ stop the reply?" in s, 5) and o.code is None, "a running reply gives a warning first")
    check(o.until("◄ Back to projects", 7) and o.code is None, "the warning goes away by itself")
    check("● ready" in o.screen(), "a model too busy to give its speed still shows as ready")
    check("None yet." in o.screen(), "no goal gives a hint")
    o.click("◄ Back to projects"); o.until("Stop the reply?", 3); o.click("Stop the reply?")
    check(o.until(None, 5) and o.code == 0, "the second press leaves"); o.close()


def running_small():
    o = OpenCode("running-small", cols=80, rows=24)
    o.until(READY); o.type("slow"); o.until("interrupt")
    for want in ("stop the reply?", None):
        o.ctrl_x("p"); ok = o.until(want, 5)
        if want: check(ok and "again to leave" in o.screen(), "the warning fits an 80x24 window")
    check(ok and o.code == 0, "by key, too, the second press leaves"); o.close()
    o = OpenCode("running-twice", cols=80, rows=24); o.until(READY); o.type("slow"); o.until("interrupt")
    x, y = o.at("◄ projects"); o.click_at(x, y); o.click_at(x, y); check(o.until(None, 5) and o.code == 0, "two quick presses leave, though a double click selects a word elsewhere"); o.close()


def dead():
    o = OpenCode("dead", model=False, goal="1. Ask Dr. Huber. Then paint it.")
    o.until(READY); o.type("hello"); check(o.until("not answering", 8), "a dead model shows as not answering")
    check("1. Ask Dr. Huber." in o.screen() and "paint" not in o.screen(), "a number or a short form does not end the goal's first sentence"); o.close()


def switches():
    tor, ids = {"LOKAL_START": "project-tor.bin"}, []
    assert 'CFGDIR_TOR="$ROOT/scripts/project-tor"' in (sh := open(ROOT + "/scripts/agent.sh").read()) and 'LOKAL_START="$(basename "$OPENCODE_CONFIG_DIR")' in sh
    ui = {"LOKAL_UI": "1", "LOKAL_SWITCH": f"{T}/switches.req"}
    for env, button, want in (({}, "[turn on]", "tor on"), (tor, "[turn off]", "tor off")):
        o = OpenCode("switches", **ui, **env, LOKAL_CHAT=ids[0] if ids else "")
        o.until(READY)
        if not ids: o.type("hello")
        o.until("Reply number one."); s = o.screen()
        state = re.search(rf"║ Tor +{'ON  .turn off' if env else 'OFF .turn on'}. +║", s)
        o.click(button); ended = o.until(None, 5) and o.code == 0; got = request("switches") or ""
        check(state and "ngrok" not in s and ended and re.fullmatch(want + r" ses_\w+", got), f"the sidebar shows the Tor switch and no ngrok, and a click asks for: {want}, and closes OpenCode")
        ids.append(got.split(" ")[-1]); o.close()


def switches_small():
    o = OpenCode("small-tor", cols=80, rows=24, LOKAL_SWITCH=f"{T}/small-tor.req")
    o.until(READY); o.type("hello"); o.until("Reply number one."); o.type("/tor")
    check(o.until(None, 5) and o.code == 0 and re.fullmatch(r"tor on ses_\w+", request("small-tor") or ""), "/tor works in an 80x24 window"); o.close()
    o = OpenCode("small-palette", cols=80, rows=24, LOKAL_SWITCH=f"{T}/small-palette.req")
    o.until(READY); os.write(o.fd, b"\x10"); o.until(lambda s: False, .5); o.type("turn", enter=False)
    check(o.until(lambda s: re.search("Turn Tor on +Reopen the chat with Tor on +Lokal", s), 3) and "ngrok" not in o.screen(), "the Tor switch is in the palette too, and fits, with no ngrok one"); o.close()
    o = OpenCode("small-ngrok", cols=80, rows=24, LOKAL_SWITCH=f"{T}/small-ngrok.req")
    o.until(READY); o.type("/ngrok", enter=False); o.until(lambda s: False, 1.5)
    check("with ngrok" not in o.screen(), "/ngrok is no command"); o.close()


def chats():
    ui = {"LOKAL_UI": "1", "LOKAL_SWITCH": f"{T}/chats.req"}
    o = OpenCode("chats", **ui)
    o.until(READY); o.type("/tor"); check(o.until(None, 5) and request("chats") == "tor on new", "from the start screen the request ends in new"); o.close()
    o = OpenCode("chats", **ui)
    o.until(READY); o.type("older"); o.until("Reply number one."); o.type("/tor"); o.until(None, 5); old = (request("chats") or "").split(" ")[-1]; o.close()
    o = OpenCode("chats", **ui, LOKAL_CHAT="new")
    o.until(READY); o.until(lambda s: False, 1.5); check("Ask anything" in o.screen(), "LOKAL_CHAT=new stays on the start screen")
    o.type("newest"); o.until("Reply number one."); o.close()
    for chat, want in ((old, "older"), ("", "newest")):
        o = OpenCode("chats", **ui, LOKAL_CHAT=chat)
        check(o.until(f"┃  {want}"), f"{'the chat asked for' if chat else 'with none asked for the last chat'} opens")
        if chat: o.type("/tor"); check(o.until(None, 5) and request("chats") == f"tor on {old}", "a request names the chat that is open, though there is a newer one")
        o.close()


def half_typed():
    ui, f = {"LOKAL_UI": "1", "LOKAL_SWITCH": f"{T}/half.req"}, f"{T}/half/s/opencode/prompt-stash.jsonl"
    o = OpenCode("half", **ui)
    o.until(READY); o.type("hello"); o.until("Reply number one."); o.type("only half typed", enter=False); o.until("half typed", 3)
    o.click("[turn on]"); o.until(None, 5); o.close(); chat = (request("half") or "").split(" ")[-1]
    o = OpenCode("half", **ui, LOKAL_CHAT=chat)
    check(o.until("Reply number one.") and o.until(lambda s: "only half typed" in s and not open(f).read().strip(), 5), "a half-typed message is back in the box after a switch"); o.close()
    by_hand = {"text": "stashed by hand", "files": [], "agents": [], "skills": [], "pasted": [], "mode": "normal"}
    open(f, "w").write(json.dumps({"prompt": by_hand, "timestamp": 1}) + "\n"); o = OpenCode("half", **ui, LOKAL_CHAT=chat)
    o.until("Reply number one."); check(not o.until("stashed by hand", 2) and "stashed by hand" in open(f).read(), "one stashed by hand earlier stays in the stash")
    o.type("again half typed", enter=False); o.until("again half typed", 3); o.click("◄ Back to projects"); o.until(None, 5); o.close()
    o = OpenCode("half", **ui); check(o.until("again half typed", 8), "it is back after a visit to the projects, too"); o.close()


def running_switch():
    o = OpenCode("running-switch", LOKAL_SWITCH=f"{T}/running-switch.req")
    o.until(READY); o.type("slow"); o.until(" THINKING "); o.click("[turn on]")
    check(o.until(lambda s: re.search(r"Tor +OFF .stop the reply\?. *║", s) and "again for Tor" in s, 3) and o.code is None and request("running-switch") is None, "during a reply a switch gives a warning first, and asks for nothing")
    o.click("◄ Back to projects"); check(o.until("Press again", 3) and "[stop the reply?]" not in o.screen() and o.code is None, "Projects after that warns again")
    o.click("[turn on]"); o.until("[stop the reply?]", 3); o.click("[stop the reply?]")
    check(o.until(None, 5) and o.code == 0 and (request("running-switch") or "").startswith("tor on ses_"), "the second press on the switch goes ahead"); o.close()
    o = OpenCode("running-command", cols=80, rows=24, LOKAL_SWITCH=f"{T}/running-command.req")
    o.until(READY); o.type("slow"); o.until("interrupt"); o.type("/tor")
    check(o.until("again for Tor", 3) and request("running-command") is None, "a switch's warning fits an 80x24 window")
    o.type("/tor"); check(o.until(None, 5) and (request("running-command") or "").startswith("tor on ses_"), "the command given again goes ahead"); o.close()


def dragged():
    o = OpenCode("dragged"); o.until(READY); o.type("hello"); o.until("Reply number one."); o.drag("Reply number one.", "◄ Back to projects")
    check(not o.until(None, 1.5) and "Copied to clipboard" in o.screen(), "a text selection that ends on a button is no click")
    o.click("◄ Back to projects"); check(o.until(None, 5) and o.code == 0, "the click after it is one"); o.close()


def question():
    o = OpenCode("question", server=Asks, LOKAL_SWITCH=f"{T}/question.req")
    o.until(READY); o.type("hello"); o.until("Which colour?"); o.click("[turn on]"); o.click("[stop the reply?]")
    check(o.until(None, 5) and o.code == 0 and (request("question") or "").startswith("tor on ses_"), "a switch closes OpenCode while the AI asks a question, too"); o.close()


def again():
    """An update of Lokal changes the plugin's files while a chat is open, and OpenCode loads them again."""
    o = OpenCode("again", server=Counts, LOKAL_UI="1"); f = f"{T}/again/cfg/plugins/lokal-status/tui.tsx"; src = open(f).read()
    o.until(READY); o.type("first"); o.until("Reply number one."); o.ctrl_x("n"); o.until("Ask anything"); o.type("second"); o.until("┃  second"); o.until("Reply number one."); o.ctrl_x("1"); o.until("┃  first")
    came = []
    for word in ("Return", "Walk"): open(f, "w").write(src.replace("◄ Back to projects", f"◄ {word} to projects")); came.append(o.until(f"◄ {word} to projects", 8))
    o.until(lambda s: False, 1); n = o.model.asked; o.until(lambda s: False, 9.2); n = o.model.asked - n
    check(came == [True, True] and "┃  first" in o.screen() and 2 <= n <= 4, f"changed files are loaded again: the chat stays, and the old ones no longer run {came} {n}"); o.close()


def unsandboxed():
    """The project was opened once without the sandbox, and the sidebar says so."""
    o = OpenCode("unsandboxed", rows=30, goal=GOAL, LOKAL_SANDBOX="off"); o.until(READY); o.type("hello"); o.until("52,430 of")
    def says():
        y = next((y for y, r in enumerate(side(o)) if re.search("║ Sandbox +SANDBOX OFF +║", r)), None)
        return y is not None and o.pens[y][o.screen().split("\n")[y].index("SANDBOX OFF")][2] == AMBER
    check(says(), "without the sandbox the status says SANDBOX OFF, in amber")
    os.write(o.fd, b"\x1b[<65;115;10M" * 9); o.until("AI model", 3); check(says(), "after a scroll too")
    o.ctrl_x("n"); o.until("Ask anything"); o.type("second"); o.until("┃  second"); o.until("52,430 of"); check(says(), "and in a new chat"); o.close()
    for env in {}, {"LOKAL_SANDBOX": "on"}:
        o = OpenCode("sandboxed", **env); o.until(READY); o.type("hello"); o.until("AI model")
        check("STATUS" in o.screen() and not re.search("Sandbox|SANDBOX", o.screen()), f"with the sandbox there is no such row {env}"); o.close()


def unsandboxed_small():
    """An 80 x 24 window has no sidebar, so the bottom line says it."""
    line = lambda o: next((y for y, r in enumerate(o.screen().split("\n")) if "◄ " in r), None)
    def says(o):
        y = line(o); r = "" if y is None else o.screen().split("\n")[y]
        return "SANDBOX OFF" in r and o.pens[y][r.index("SANDBOX OFF")][2] == AMBER
    o = OpenCode("unsandboxed-small", cols=80, rows=24, LOKAL_SANDBOX="off"); o.until(READY)
    check(o.until(lambda s: says(o)), "at 80x24 the bottom line says SANDBOX OFF in amber, on the start screen")
    o.type("hello"); o.until("Reply number one.")
    check(o.until(lambda s: says(o) and re.search(r"◄ projects +SANDBOX OFF +\d+/\d+ GB", s)) and "ctrl+p" in o.screen(), "first after the button, and the shortcuts stay")
    o.ctrl_x("n"); o.until("Ask anything"); check(o.until(lambda s: says(o)), "and in a new chat")
    o.type("slow"); o.until("interrupt"); o.until(lambda s: False, 1)
    check(o.until(lambda s: says(o) and re.search(r"esc interrupt +◄ +SANDBOX OFF .*ctrl\+p commands", s)), "while it replies the button is only its arrow, so SANDBOX OFF and the shortcuts stay whole")
    o.resize(100, 24); check(o.until(lambda s: says(o) and re.search(r"esc interrupt +◄ projects +SANDBOX OFF", s)), "with room for both it keeps its word")
    o.resize(80, 24); o.until(lambda s: re.search(r"◄ +SANDBOX OFF", s))
    def arrow(): y = line(o); o.click_at(o.screen().split("\n")[y].index("◄"), y)
    arrow(); check(o.until("stop the reply?", 3) and says(o) and "again to leave" in o.screen() and o.code is None, "a click on the arrow warns, beside SANDBOX OFF")
    arrow(); check(o.until(None, 5) and o.code == 0, "and the second one leaves"); o.close()
    o = OpenCode("unsandboxed-done", cols=80, rows=24, LOKAL_SANDBOX="off"); o.until(READY); o.type("slow"); o.until(lambda s: re.search(r"◄ +SANDBOX OFF", s))
    os.write(o.fd, b"\x1b"); o.until(lambda s: "again" in s, 2); os.write(o.fd, b"\x1b")
    check(o.until(lambda s: re.search(r"◄ projects +SANDBOX OFF", s) and "interrupt" not in s, 5), "once the reply ends the button has its word again"); o.close()
    for env in {}, {"LOKAL_SANDBOX": "on"}:
        o = OpenCode("sandboxed-small", cols=80, rows=24, **env); o.until(READY); o.type("hello"); o.until("Reply number one.")
        check(o.until(lambda s: re.search(r"◄ projects +\d+/\d+ GB", s)) and "SANDBOX" not in o.screen(), f"with the sandbox the bottom line does not {env}")
        o.type("slow"); o.until("interrupt"); o.until(lambda s: False, 1); check(re.search(r"esc interrupt +◄ projects", o.screen()), f"nor does its button change during a reply {env}"); o.close()


def no_switches():
    o = OpenCode("no-switches")
    o.until(READY); o.type("hello"); o.until("Reply number one.")
    check(o.until(lambda s: re.search(r"Tor +OFF +║", s)) and o.screen().count("[turn") == 1 and "ngrok" not in o.screen(), "without LOKAL_SWITCH Tor shows its state only")
    o.type("/tor", enter=False); check(o.until("/editor", 3) and "with Tor" not in o.screen(), "and /tor is no command"); o.close()
    o = OpenCode("no-switches", LOKAL_UI="1", LOKAL_SWITCH=f"{T}/missing/req")
    o.until("Reply number one."); o.click("[turn on]")
    check(o.until("Tor was not switched", 3) and not o.until(None, 1), "a request that cannot be written is said, and OpenCode stays open"); o.close()


run(sidebar, brain, low, name, worm, context, context_small, goal, small, fresh, running, running_small, dead, switches, switches_small, chats, half_typed, running_switch, dragged, question, again, no_switches, unsandboxed, unsandboxed_small)
