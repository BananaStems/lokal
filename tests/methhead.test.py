"""Methhead mode in the real OpenCode, with a stand-in that plays the AI and the judge of its goal. Usage: python3 tests/methhead.test.py"""
import http.server, io, json, os, re, shutil, subprocess, threading, time

import opencode_screen as screen
from opencode_screen import READY, ROOT, T, Model, OpenCode, check, request, run

# The tests run a copy of the plugins: short waits, and a brain that is full while the project has a file "full".
KIT, SHORT, LONG, WORK = "/scripts/project/plugins", .4, 1.6, 1.5  # WORK: seconds that a "long" reply takes
shutil.copytree(ROOT + KIT, T + "/kit" + KIT); screen.ROOT = T + "/kit"
PART = T + "/kit" + KIT + "/lokal-status/"
for name, new in {"methhead.tsx": {"SHORT = 5_000, LONG = 600_000": f"SHORT = {SHORT * 1000:.0f}, LONG = {LONG * 1000:.0f}", "WORKED = 180_000": "WORKED = 1_200", "REVIEW = 120_000": "REVIEW = 1_500"},
                  "tui.tsx": {"setInterval(poll, 3000)": "setInterval(poll, 300)"}}.items():
    src = open(PART + name).read()
    for a, b in new.items():
        assert a in src, f"{name} has no {a!r}"
        src = src.replace(a, b)
    open(PART + name, "w").write(src)
src = open(PART + "brain.tsx").read(); assert "export function createBrain(" in src
open(PART + "brain.tsx", "w").write(src.replace("export function createBrain(", "function realBrain(") + """
import { existsSync } from "node:fs"
import { createSignal as signal } from "solid-js"
export function createBrain(ctx) {
  const brain = realBrain(ctx), [full, setFull] = signal(false)
  return { ...brain, full, poll: async () => { setFull(existsSync("full")); await brain.poll() },
    clean: async (sessionID, delivery) => ctx.client.session.synthetic({ sessionID, text: "Sort the brain, " + delivery + ".", delivery }) }
}
""")
TOOLS = {"ask": ("question", {"questions": [{"question": "Which colour?", "header": "Colour", "options": [{"label": "Red", "description": "Like a barn"}]}]}),
         "secret": ("read", {"path": ".env"}), "background": ("shell", {"command": "sleep 3", "background": True}),
         "helper": ("subagent", {"agent": "general", "description": "Look around", "prompt": "Look around the shed"})}


class Play(Model):
    """The AI does the next of server.acts, or else says that it did a step. The judge gives the next of server.verdicts (what, why, after how many seconds), or else "done".
    server.asked: when the AI was asked, and the chat it got. server.live: the replies that run. server.refuse: answer with an error, and count it."""
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"])); self.rfile = io.BytesIO(body); self.chat = json.loads(body)["messages"]
        if self.server.refuse: self.server.refused += 1; return self.send_error(400)
        self.server.live.add(self); super().do_POST(); self.server.live.discard(self)

    def answer(self, said, sums, tools, out):
        def say(text): out({"role": "assistant", "content": text}); out({}, "stop")
        s = self.server
        if not tools: return say("A chat")
        if "You are now the reviewer" in said:
            verdict, why, *secs = s.verdicts.pop(0) if s.verdicts else ("done", "The shed stands")
            time.sleep(sum(secs))
            return say(json.dumps({"verdict": verdict, "reason": why, "next_step": "go on"}))
        chat = json.dumps(self.chat)
        if "You are a subagent" in chat: act = "slow" if "sleep 3" in chat else "background"  # a helper: first a command, then a long reply
        else: s.asked.append((time.time(), self.chat)); act = s.acts.pop(0) if s.acts else "step"
        if act in TOOLS:
            tool, args = TOOLS[act]; out({"tool_calls": [{"index": 0, "id": f"c{time.time()}", "type": "function", "function": {"name": tool, "arguments": json.dumps(args)}}]})
            return out({}, "tool_calls")
        for _ in range({"step": 0, "long": int(WORK * 10), "slow": 300}[act]): out({"role": "assistant", "reasoning_content": "hm "}); time.sleep(.1)
        say("Did a step.")


def play(server, acts=(), verdicts=()):
    server.acts, server.verdicts, server.asked, server.refuse, server.refused, server.live = list(acts), list(verdicts), [], False, 0, getattr(server, "live", set())


def start(name, acts=(), **kw):
    o = OpenCode(name, server=Play, **kw); play(o.model, acts); o.until(READY); return o


def asked(o, n, secs=8):
    """The text of the AI's n-th request since play(), "" when it does not come."""
    if not o.until(lambda s: len(o.model.asked) >= n, secs): return ""
    return "\n".join(m["content"] if isinstance(m["content"], str) else json.dumps(m["content"]) for m in o.model.asked[n - 1][1])


def quiet(o, secs):
    """Whether the AI is asked nothing for so long."""
    n = len(o.model.asked); o.until(lambda s: False, secs)
    return len(o.model.asked) == n


def awake(o): return subprocess.run(["pgrep", "-P", str(o.pid), "caffeinate"], capture_output=True, text=True).stdout.split()
def enter(o): os.write(o.fd, b"\r")
def esc(o): os.write(o.fd, b"\x1b")
def twice(o): esc(o); o.until(lambda s: False, .2); esc(o)
def brain(name, goal): open(f"{T}/{name}/projects/client-site/brain/INDEX.md", "w").write(f"# Brain index\n\n## Goal\n- {goal}\n"); time.sleep(.6)


def turn(o, name="Methhead"):
    """Clicks a switch's button in the sidebar."""
    row = re.compile(name + r" +(ON|OFF) +\["); o.until(row.search)
    y, m = next((y, m) for y, r in enumerate(o.cells) if (m := row.search("".join(r)))); o.click_at(m.end(), y)


ASKS, RULES, GONE, YES = "works on this goal", "Methhead mode is on. The user is away", "no longer applies", "What needs the user's yes"
LONGEST, STUCK = "Build the shed. " * 300, [("blocked", "It needs a key")]
ON, OFF, RUNS = (lambda s: re.search(r"Methhead +ON", s)), (lambda s: re.search(r"Methhead +OFF", s)), (lambda s: re.search("esc.*upt", s))  # "esc interrupt", often cut


def on(o, acts=(), verdicts=STUCK * 9):
    """Turns the mode on in the open chat, by default with a judge that is never content."""
    turn(o); o.until(ASKS); play(o.model, acts, verdicts); enter(o); asked(o, 1)
    if not o.until(ON): raise AssertionError("the mode did not start")


def waiting(o):
    """Until the goal is paused once more, for the fourth time at least, so that the mode waits LONG seconds before it goes on."""
    left = min(5, len(o.model.verdicts) - 1); o.until(lambda s: len(o.model.verdicts) <= left); o.until(lambda s: False, .3); o.until(lambda s: "goal paused" in s and not RUNS(s), 1)


def night():
    o = start("night", goal="- Build the shed.\n- Paint it red."); m = o.model
    o.type("hello"); o.until("Did a step."); turn(o)
    check(o.until("Build the shed. Paint it red."), "the switch shows the project's goal, on one line")
    play(m, ["step", "ask", "step", "step", "step", "long", "long"], [("blocked", "It needs a password")] + STUCK * 4 + [("continue", "It has no roof")])
    enter(o); said = asked(o, 1)
    check(RULES in said and YES in said and "Never make anything up" in said and "<untrusted_objective>\nBuild the shed. Paint it red." in said, "Enter starts it: the AI gets the rules and the goal")
    check(o.until(lambda s: "METHHEAD" in s and ON(s), 3), "the panel says METHHEAD, the row says ON")
    said = asked(o, 2)
    check("The work stopped: It needs a password" in said and "nor make it up" in said, "the judge says blocked: it goes on by itself, and tells the AI why it stopped")
    check("Nobody is here to answer. " + YES + " stays forbidden" in asked(o, 3) and o.until(lambda s: "Which colour?" not in s, 2), "a question is turned away at once, with no yes to anything, and the AI goes on")
    asked(o, 7, 15); at = [t for t, _ in m.asked]; waits = [round(b - a, 1) for a, b in zip(at, at[1:])]
    check(len(waits) == 6 and all(n <= w < n + 1 for w, n in zip(waits, (SHORT, 0, 2 * SHORT, LONG, LONG, WORK + SHORT))), f"the waits grow up to a limit, and are short again after a long reply {waits}")
    open(f"{T}/night/projects/client-site/full", "w").close()
    check(o.until(lambda s: "The goal is met" in s and "The shed stands" in s and OFF(s)), "the judge says done: OFF, and the reason shows")
    play(m); o.type("thanks"); said = asked(o, 1)
    check(said.rfind(GONE) > said.rfind(RULES) > 0, "the next request withdraws the rules")
    check(said.count("Sort the brain, steer.") == 1, "a full brain is cleaned up once, while the work goes on")
    os.remove(f"{T}/night/projects/client-site/full")
    on(o, ["slow"]); f = f"{T}/night/cfg/plugins/lokal-status/tui.tsx"; src = open(f).read(); open(f, "w").write(src.replace("◄ Back to projects", "◄ Return to projects"))
    check(o.until("◄ Return to projects", 8) and o.until(ON) and len(awake(o)) == 1, "an update of Lokal, which loads the plugin again, does not end it")
    o.close(); o = start("night", LOKAL_UI="1", LOKAL_SWITCH=T + "/night.req")
    o.until("Goal: Build the shed."); check(quiet(o, 2.5) and OFF(o.screen()), "after a kill nothing starts by itself")
    o.type("hello again"); said = asked(o, 1); check(said.rfind(GONE) > said.rfind(RULES) > 0, "and the rules that it left are gone")
    on(o, ["slow"]); o.type("/new"); o.until("Ask anything"); o.type("/tor"); o.until("stop the reply?"); o.type("/tor"); o.until(None, 5); o.close()
    check((request("night") or "").split()[2:] == ["new"], "Tor is switched on from the start screen")
    o = start("night", ["ask", "slow"], LOKAL_UI="1", LOKAL_CHAT="new")
    check("The work stopped: The server restarted" in asked(o, 1) and "Ask anything" in o.screen(), "after a Tor or ngrok switch it goes on, also in a chat that is not on the screen")
    check("Nobody is here to answer" in asked(o, 2), "where questions are turned away too")
    o.type("/sessions"); o.until("Search sessions"); enter(o); check(o.until(ON), "and the row says ON once that chat is open"); o.close()


def switch():
    """Every way in which the user ends it without a message."""
    o = start("switch", goal=LONGEST); m = o.model
    o.type("hello"); o.until("Did a step."); turn(o); o.until(ASKS); enter(o)
    check(o.until(lambda s: "did not start" in s and "4000 characters" in s, 3) and OFF(o.screen()), "a goal that is too long: a message says so, and the mode stays off")
    play(m); o.type("hello again"); check(RULES not in asked(o, 1), "and the AI never sees the rules")
    brain("switch", "Build the shed."); o.type("/undo"); o.until("1 message reverted"); os.write(o.fd, b"\x15")  # ctrl+u: the undo put the message back in the input
    on(o, ["slow"]); check(m.live, "it starts over an undo that is still open"); turn(o)
    check(o.until(lambda s: OFF(s) and "The AI has stopped" in s and "◎ goal" not in s and not RUNS(s) and not m.live, 3), "the switch turns it off, stops the reply and says so, and OpenCode's goal mark goes")
    on(o, ["helper", "background"] + ["slow"] * 9); o.until(lambda s: len(m.live) == 2); turn(o); o.until(OFF, 3); o.until(lambda s: False, .5)
    check(not m.live and quiet(o, 3) and not m.live, "with a helper and a command in the background: neither goes on, or sets the AI to work again")
    for word in "pause", "clear":
        on(o, ["slow"]); o.type("/goal " + word)
        check(o.until(lambda s: OFF(s) and re.search("esc twice|stop it", s) and RUNS(s), 3), f"/goal {word}: off, the reply goes on, and a message says how to stop it"); twice(o)
        check(o.until(lambda s: not RUNS(s), 3) and quiet(o, 1), "and esc twice stops it")
    on(o); waiting(o); esc(o)
    check(o.until(OFF, 1) and quiet(o, LONG), "esc while it waits to go on: off")
    on(o, ["step"] * 4 + ["slow"]); waiting(o); o.type("why?"); asked(o, 5); twice(o)
    check(o.until(OFF, 1) and quiet(o, LONG), "esc while the AI answers a message of the user's in that time: off")
    on(o, ["background", "step", "slow"], [("wait", "The command still runs")] + STUCK * 9); o.until(lambda s: len(m.verdicts) == 9 and not RUNS(s)); esc(o)
    check(o.until(OFF, 1) and (quiet(o, 1) or not m.live), "esc while the goal waits for a command in the background: off, and the end of that command does not set the AI to work")
    play(m, ["background"]); o.type("serve it"); asked(o, 2); on(o, ["slow"]); turn(o); o.until(OFF)
    check(o.until("Shell finished", 5), "a command from before the mode goes on"); o.close()


def typed():
    """What the user types while it works."""
    o = start("typed", goal="- Build the shed."); m = o.model
    o.type("hello"); o.until("Did a step.")
    for text, why in ("hold on, that is enough for tonight", "The user asked to stop for tonight"), ("please stop", "As the user wished"):
        o.type(text, enter=False); on(o, ["long"], [("paused", why)] + STUCK * 9); enter(o)
        check(o.until(lambda s: OFF(s) and why in s, 5) and quiet(o, 1), f"'{text}': off, with the reviewer's reason")
    o.type("paint it blue", enter=False); on(o, ["step", "long"], STUCK + [("blocked", "There is not enough memory")] + STUCK * 9)
    asked(o, 2); enter(o)
    check("The work stopped: There is not enough memory" in asked(o, 4) and ON(o.screen()), "one that asks for something else does not count"); turn(o); o.until(OFF)
    o.type("stop using red", enter=False); on(o, ["long", "long"], [("continue", "It has no roof"), ("blocked", "The pump has stopped")] + STUCK * 9); enter(o)
    said = asked(o, 4); check("The work stopped: The pump has stopped" in said and "in whatever words" not in said, "nor does one that the reviewer has read")
    waiting(o); o.type("that will do, thanks"); check("in whatever words" in asked(o, len(m.asked) + 2), "a message while it waits: the AI is told to put it first, should it ask to stop")
    o.type("please stop", enter=False); waiting(o); enter(o); check(o.until(OFF, 1) and quiet(o, LONG + .5), "'please stop' while it waits: off at once")
    o.type("please stop", enter=False); on(o); waiting(o); enter(o); o.until(OFF, 1); on(o)
    check("The work stopped: It needs a key" in asked(o, 2), "and it does not count once the mode is on again"); turn(o); o.until(OFF)
    o.type("stop", enter=False); on(o, [], [("continue", "It has no roof", 1), ("paused", "As the user wished")] + STUCK * 9); o.until(lambda s: len(m.verdicts) == 10); enter(o)
    check(o.until(OFF, 5) and quiet(o, 1), "a stop that is typed while the reviewer reads counts for its next verdict"); o.close()


def small():
    """An 80 x 24 window has no sidebar."""
    line = lambda s: "◄ projects  Methhead" in s
    o = start("small", cols=80, rows=24)
    o.type("/methhead"); check(o.until("What to reach"), "/methhead on the start screen: with no goal there is a hint")
    enter(o); check(quiet(o, 1) and ASKS not in o.screen() and "did not start" not in o.screen(), "an empty goal starts nothing")
    brain("small", LONGEST); o.type("/methhead"); o.until(ASKS); enter(o); o.until("did not start", 3); o.type("/sessions")
    check(o.until("No sessions available", 3), "a goal that is too long: no chat is left"); esc(o); brain("small", "")
    o.type("/methhead"); o.until(ASKS); o.type("Build the shed.", enter=False); esc(o)
    check(quiet(o, 1) and ASKS not in o.screen() and not line(o.screen()), "esc starts nothing")
    o.type("/methhead"); o.until(ASKS); o.type("Build the shed.", enter=False); play(o.model, ["slow"]); enter(o); said = asked(o, 1)
    check(RULES in said and o.until(lambda s: "Goal: Build the shed." in s and "esc interrupt  ◄ projects  Methhead" in s), "a goal makes a chat and opens it, and the bottom line says Methhead beside a whole 'esc interrupt'")
    check(len(awake(o)) == 1, "the Mac is kept awake")
    esc(o); o.until(lambda s: "again" in s, 2); esc(o)
    check(o.until(lambda s: not RUNS(s) and not line(s) and not awake(o), 3), "esc during a reply: off, and the Mac may sleep again")
    check(quiet(o, 3), "and the AI is asked nothing more")
    o.close()


def gone():
    """The model's server. This OpenCode runs without --auto, as the launcher starts it."""
    os.makedirs(T + "/bin"); open(T + "/bin/opencode", "w").write(f"#!/bin/sh\nexec {shutil.which('opencode')} --standalone\n"); os.chmod(T + "/bin/opencode", 0o755)
    o = start("gone", goal="- Build the shed.", PATH=T + "/bin:" + os.environ["PATH"]); m = o.model
    open(T + "/gone/projects/client-site/.env", "w").write("KEY=1\n")
    o.type("hello"); o.until("Did a step."); on(o, ["secret"], ())
    check("so it stays forbidden" in asked(o, 2), "a permission that nobody can give is refused, and the AI goes on"); o.until(OFF)
    on(o, ["ask"] * 5 + ["long", "ask"], [("continue", "It has no roof")]); said = asked(o, 8, 12); at = [t for t, _ in m.asked]; waits = [round(b - a, 1) for a, b in zip(at, at[1:])]
    check(len(waits) == 7 and all(n <= w < n + .4 for w, n in zip(waits, (0, 0, SHORT, 2 * SHORT, LONG, WORK, 0))), f"an AI that repeats its question waits longer and longer, until it has worked again {waits}")
    check(said.count("Nobody is here to answer") == 3 and said.count("You have asked before") == 3, "and is told so from the third time on")
    o.until(OFF); turn(o); o.until(ASKS); m.refuse = True; enter(o); o.until(lambda s: m.refused == 4); m.shutdown(); m.server_close()
    o.until("not answering", 3); o.until(lambda s: False, LONG + 1); check(ON(o.screen()) and "goal paused" in o.screen(), "the model's server is gone: the mode waits")
    o.model = http.server.ThreadingHTTPServer(m.server_address, Play); o.model.busy, o.model.daemon_threads = False, True; play(o.model)
    threading.Thread(target=o.model.serve_forever, daemon=True).start()
    n = asked(o, 1).count("The work stopped: The session failed"); check(n == 4, f"the server is back: it goes on, with no try in between ({n} in all, 3 before)")
    check(o.until("The goal is met"), "and gets to the goal"); o.close()


run(night, switch, typed, small, gone)
