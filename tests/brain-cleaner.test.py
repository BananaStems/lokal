"""The brain in its box and the clean-up behind it, in the real OpenCode with a made-up brain. Usage: python3 tests/brain-cleaner.test.py"""
import json, os, re, shutil, subprocess

import opencode_screen
from opencode_screen import READY, ROOT, T, Model, OpenCode, check, run

# The screen does not show full(), so these tests use a copy of the plugin that notes each new value of it in a file.
kit = f"{T}/kit"; shutil.copytree(ROOT + "/scripts/project/plugins", kit + "/scripts/project/plugins"); opencode_screen.ROOT = kit
plugin = kit + "/scripts/project/plugins/lokal-status/brain.tsx"; src = open(plugin).read(); at = "  return {\n    /** Its size"
assert at in src; open(plugin, "w").write(src.replace(at, '  createEffect(() => require("node:fs").appendFileSync("../../full", `${full()} `))\n' + at))
JOB = re.search(r"const JOB = `(.+?)(?<!\\)`", src, re.S)[1].replace("\\`", "`")
# What the stand-in AI does first and last: note what the brain's newest commit holds, and commit its own work.
FIRST, LAST = "mkdir -p ../../saved; git -C brain archive HEAD | tar -xC ../../saved; sleep 1.5; ", "; git -C brain add -A; git -C brain commit -qm 'Brain cleaned up'"
INDEX = "".join(f"## {part}\n\n" for part in "Goal Doing Next Done Decisions Notes".split())


class Cleaner(Model):
    """Does server.job when it is told to clean up, and notes what it was told in server.got. In goal mode it is never done."""
    def answer(self, said, sums, tools, out):
        cleans = "Clean up this project's brain" in said
        if cleans: self.server.got.append(json.loads(said))
        if "You are now the reviewer" in said:
            out({"role": "assistant", "content": '{"verdict": "continue", "reason": "not yet", "next_step": "go on"}'}); return out({}, "stop")
        if not cleans and "active goal" not in said and "goal is now active" not in said: return super().answer(said, sums, tools, out)
        args = {**{k: "wait" for k in tools["shell"].get("required", [])}, "command": self.server.job if cleans else "sleep 1"}
        out({"tool_calls": [{"index": 0, "id": "c1", "type": "function", "function": {"name": "shell", "arguments": json.dumps(args)}}]}); out({}, "tool_calls")


def git(folder, *args): return subprocess.run(["git", "-C", folder, *args], capture_output=True, text=True).stdout


def write(brain, /, **notes):
    """Notes of that many characters; old__x is x.md in the folder old."""
    for name, n in notes.items():
        f = f"{brain}/notes/{name.replace('__', '/')}.md"; os.makedirs(os.path.dirname(f), exist_ok=True); open(f, "w").write((f"{name} is a fact. " * n)[:n])


def opened(name):
    """OpenCode in that project, for the first time or again."""
    o = OpenCode(name, server=Cleaner); o.name, o.model.got, o.model.job = name, [], ""; o.until(READY, 20); return o


def runs(o):
    """Whether a reply runs: the chat's tab has a turning mark then. The boxes' titles can be covered by a message."""
    return bool(re.search("[\u2801-\u28ff]", "".join(o.cells[0])))


def hello(o):
    """Begins a chat, as only a chat has the sidebar, and finds the brain's box in it: its first and last line, and its columns. side: where the sidebar begins."""
    n = o.screen().count("Reply number one."); o.type("hello"); o.until(lambda s: s.count("Reply number one.") > n and "/40K" in s); o.until(lambda s: False, .6)
    close = re.search("x +┃$", "".join(o.cells[2]).rstrip())
    if close: o.click_at(close.start(), 2); o.until(" BRAIN ", 3)
    rows = ["".join(r) for r in o.cells]; y = next(y for y, r in enumerate(rows) if " BRAIN " in r); x = rows[y].index(" BRAIN ")
    left, right = max(rows[y].rfind(c, 0, x) for c in "╔╦") + 1, rows[y].index("╗", x)
    o.box = y + 1, next(n for n in range(y + 1, len(rows)) if rows[n][left] == "═") - 1, left, right; o.side = rows[y].index("╔")


def start(name, repo=True, **notes):
    """OpenCode with a chat open in a project with such a brain, and the brain's folder."""
    b = f"{T}/{name}/projects/client-site/brain"; write(b, **notes); open(b + "/INDEX.md", "w").write(INDEX)
    if repo: subprocess.run([ROOT + "/scripts/init-brain.sh", b], check=True, capture_output=True)
    o = opened(name); hello(o); return o, b


def covers(o):
    """How many pixels the brain covers in its tank, in green and in amber. Nothing else there is as bright without blue in it."""
    top, last, left, right = o.box; px = [p[k] or (0, 0, 0) for r in o.pens[top:last] for p in r[left:right] for k in (0, 2)]
    lit = [p for p in px if max(p) > 150 and p[2] < 110]; amber = sum(p[0] > p[1] for p in lit); return len(lit) - amber, amber


def label(o):
    """The line under the tank, and its colour."""
    _, y, left, right = o.box; t = "".join(o.cells[y][left:right]); return t.strip(), o.pens[y][left + len(t) - len(t.lstrip())][2]


def text(o, left, right, top=0): return re.sub(r"[\s┃]+", " ", " ".join("".join(r[left:right]) for r in o.cells[top:]))
def popup(o): return text(o, 40, 100)
def toast(o): return text(o, 77, 138)
def chat(o): return text(o, 0, o.side - 1, 9)  # below the messages
def full(o): return open(f"{T}/{o.name}/full").read().split()


def click(o, line=False, brings="Optimise the brain?"):
    """A click on the tank, or on the line under it, and whether it brings that pop-up or message."""
    top, last, left, right = o.box; o.click_at((left + right) // 2, last if line else last - 1)
    return o.until(lambda s: brings in popup(o) or brings in toast(o), 4)


def yes(o):
    click(o); os.write(o.fd, b"\r"); return o.until(lambda s: "Optimise the brain?" not in s, 3)


def esc(o):
    """Stops the reply."""
    for _ in range(2): os.write(o.fd, b"\x1b"); o.until(lambda s: False, .4)


def grows():
    o, b = start("grows", a=3000); o.until(lambda s: covers(o)[0] > 5, 6); was = covers(o)
    check(was[0] > 5 > was[1] and label(o) == ("3.1K/40K 8%", (135, 255, 135)), f"a small brain is green, and so is the line with the characters out of the limit and the share {was} {label(o)}")
    check(click(o) and "It is still small enough: about 3,100 characters in 2 files, and it is full at 40,000." in popup(o), "a click on the tank asks at any size, and says when it is still small enough")
    o.click("Not Now"); write(b, b=41000); log = git(b, "log")
    check(o.until(lambda s: covers(o)[1] > 1.5 * was[0], 10) and label(o) == ("44K/40K 110%", (255, 175, 0)), f"over its limit it covers more of the tank, and it is amber, as is the line {covers(o)} {label(o)}")
    check(click(o, line=True) and "It is full: about 44,000 characters in 3 files. The AI sorts them into one file per topic and drops repeats. The brain as it is now is saved first." in popup(o),
          "a click on the line asks too, and the pop-up says how much it holds and what will happen")
    o.click("Not Now"); o.until(lambda s: False, 1)
    check("Optimise the brain?" not in o.screen() and not o.model.got and git(b, "log") == log and "?? notes/b.md" in git(b, "status", "--short"), "not now: nothing is sent and nothing is committed")
    before = full(o)[-1]; o.model.job = "rm brain/notes/a.md" + LAST; yes(o)
    check(o.until(lambda s: "Brain clean-up: 44,000 characters, now 41,000." in toast(o), 12), "a clean-up that leaves much says so")
    check(before == "true" and full(o)[-1] == "false", "after it the brain is not full again, though it is over the limit")
    n = len(full(o)); write(b, c=8500); o.until(lambda s: len(full(o)) > n, 5); check(full(o)[n:] == ["false"], "nor when it has grown by less than a quarter")
    o.close(); n = len(full(o)); o = opened("grows"); o.until(lambda s: len(full(o)) > n + 1, 6); o.until(lambda s: False, 1)
    check(len(full(o)) > n + 1 and "true" not in full(o)[n:], f"nor after the next start {full(o)[n:]}")
    write(b, d=2500); check(o.until(lambda s: full(o)[-1] == "true", 5), "but from a quarter on"); o.close()


def cleans():
    o, b = start("cleans", a=20000)
    write(b, new=9000, old__ignored=9000); open(b + "/.gitignore", "w").write("old/\n"); os.symlink(f"{T}/cleans/projects/client-site/brain/notes/a.md", b + "/notes/link.md")
    open(b + "/INDEX.md", "a").write("- more than the commit check lets through\n" * 200)
    had = {f: open(f"{b}/{f}").read() for f in ("INDEX.md", "notes/a.md", "notes/new.md", "notes/old/ignored.md")}
    o.until(lambda s: full(o)[-1] == "true", 5); before = full(o)[-1]
    o.model.job = FIRST + "rm -r brain/notes/*; git -C brain checkout -q HEAD~1 INDEX.md; head -c 6000 ../../saved/notes/a.md >brain/notes/shed.md" + LAST
    click(o); check("about 46,000 characters in 4 files" in popup(o), "subfolders count, links do not")
    lock = b + "/.git/index.lock"; open(lock, "w").close(); os.write(o.fd, b"\r"); o.until(lambda s: False, .6); os.remove(lock)  # as while the AI commits
    check(o.until("Clean-up of the brain, about 46,000 characters", 6) and "Change nothing before" not in o.screen(), "yes: it waits for a commit that is under way, and the chat shows one line, without the whole instruction")
    during = full(o)[-1]
    check(click(o, brings="A clean-up of the brain is already under way.") and "Optimise the brain?" not in o.screen(), "a second click only says that it is under way")
    check(o.until(lambda s: "Brain clean-up: 46,000 characters, now 6,100." in toast(o), 12), "at the end the size before and after shows")
    check(o.model.got == [JOB] and len(JOB) <= 2000, f"the AI got the instruction, once ({len(JOB)} characters)")
    kept = {f: open(p).read() if os.path.exists(p := f"{T}/cleans/saved/{f}") else None for f in had}
    check(kept == had, f"all of the old brain was in a commit before the AI's first command: new and ignored notes, and an INDEX.md over its budget {[f for f in had if kept[f] != had[f]]}")
    check(o.until(lambda s: covers(o)[0] > 5 > covers(o)[1], 6), f"and the brain is green again {covers(o)}")
    check((before, during, full(o)[-1]) == ("true", "false", "false"), "full() is true before, false during and after")
    o.model.job = "true"; yes(o); check(o.until(lambda s: "Brain clean-up: 6,100 characters, now 6,100." in toast(o), 12), "one that finds nothing to do is over, too"); o.close()


def lost():
    o, b = start("lost", repo=False, a=42000); project = os.path.dirname(b); git(project, "init", "-q"); yes(o)
    check(o.until(lambda s: "No clean-up" in s and "not a git repository" in toast(o), 6), "a brain that cannot be saved: a message says why")
    o.until(lambda s: False, 1); check(not o.model.got and git(project, "status", "--short") == "?? brain/\n", "nothing is sent, and the project's own repo is left alone")
    subprocess.run([ROOT + "/scripts/init-brain.sh", b], check=True, capture_output=True); had = open(b + "/notes/a.md").read()
    o.model.job = "rm brain/notes/a.md; head -c 4900 /dev/zero | tr '\\0' x >brain/INDEX.md" + LAST; o.type("/undo"); yes(o)
    check(o.until(lambda s: o.model.got, 5), "after /undo, too, the AI starts on it")
    said = "4,900 of 42,000 characters. To go back, ask the AI: Restore the brain from its commit "
    check(o.until(lambda s: "Little is left of the brain" in s and said in toast(o), 12), "a clean-up that leaves INDEX.md alone gives a warning")
    at = re.search(said + r"(\w+)", toast(o)); at = at[1] if at else "none"; n = len(full(o)); git(b, "checkout", at, "--", ".")
    check(os.path.exists(b + "/notes/a.md") and open(b + "/notes/a.md").read() == had, "the commit it names has the old brain")
    o.until(lambda s: len(full(o)) > n, 5); check(full(o)[n:] == ["false"], f"the restored brain is not full again at once {full(o)[n:]}")
    check(said + at in chat(o), "the commit is in the chat too, where no other message replaces it")
    o.model.job = "rm brain/INDEX.md" + LAST; yes(o); check(o.until(lambda s: "The clean-up lost brain/INDEX.md" in toast(o), 12), "a clean-up that loses INDEX.md gives a warning too"); o.close()


def waits():
    o, b = start("waits", a=20000); o.model.job = "sleep .5; " + FIRST + "rm brain/notes/a.md" + LAST  # a real model takes longer than that to begin
    o.type("work"); o.until(lambda s: runs(o)); yes(o); o.until("Clean-up of the brain", 4); write(b, late=9000)
    o.until(lambda s: o.model.got, 10); o.until(lambda s: False, .3); check(o.screen().count("Reply number one.") == 2, "while a reply runs the clean-up waits for its end")
    check(o.until(lambda s: "Brain clean-up: 29,000 characters, now 9,100." in toast(o), 12), "then it runs")
    check(os.path.exists(f"{T}/waits/saved/notes/late.md"), "and what that reply still wrote is saved too")
    o.type("slow"); o.until(lambda s: runs(o)); yes(o); o.until("Clean-up of the brain, about 9,100", 4); esc(o)
    o.until(lambda s: not runs(o), 5); check(o.until(lambda s: "about 9,100" not in s, 4), "esc takes it back with the reply that it waited for")
    o.type("hello"); o.until(lambda s: s.count("Reply number one.") > 3, 5); check(len(o.model.got) == 1 and click(o), "so it does not run later, and a click asks again")
    os.write(o.fd, b"\x1b"); o.until(lambda s: "Optimise the brain?" not in s, 3)
    o.model.job = "echo more >>brain/notes/late.md" + LAST; o.type("/goal build the shed"); o.until(lambda s: runs(o)); o.until(lambda s: False, 1); yes(o)
    check(o.until(lambda s: "Brain clean-up: 9,100 characters, now 9,100." in toast(o), 12) and runs(o), "in goal mode it is over after its own round, while the goal goes on"); o.close()


def stops():
    o, b = start("stops", a=20000); o.model.job = "sleep 5; rm brain/notes/late.md" + LAST
    o.type("work"); o.until(lambda s: runs(o)); yes(o); o.until("Clean-up of the brain", 4); write(b, late=9000); open(b + "/.git/index.lock", "w").close()
    check(o.until(lambda s: "The clean-up was stopped" in s and "The brain could not be saved first. fatal: Unable to create" in toast(o), 15) and o.until(lambda s: not runs(o), 4), "when that cannot be saved the clean-up is stopped, and a message says why")
    o.until(lambda s: False, 5); check(os.path.exists(b + "/notes/late.md"), "and nothing is removed"); os.remove(b + "/.git/index.lock")
    o.model.job = "cp brain/notes/a.md brain/notes/b.md; sleep 9"; yes(o); o.until(lambda s: os.path.exists(b + "/notes/b.md"), 8); esc(o)
    said = "A click on the brain starts it again. The brain as it was is in its commit " + git(b, "rev-parse", "--short=10", "HEAD").strip()
    check(o.until(lambda s: "The clean-up did not finish" in s and said in toast(o), 6), "one that esc stops is not finished, and a message says so")
    o.close(); o = opened("stops"); check(o.until(lambda s: "The clean-up did not finish" in s and said in toast(o), 5), "nor is one during which Lokal was closed: the next start says so")
    hello(o); o.type("slow"); o.until(lambda s: runs(o)); o.ctrl_x("n"); o.until(lambda s: "/40K" not in s, 4); hello(o); log = git(b, "log")
    check(click(o, brings="Another chat is working and may write to the brain.") and "Optimise the brain?" not in o.screen() and git(b, "log") == log,
          "while another chat works none starts, and a message says why"); o.close()


run(waits, grows, lost, cleans, stops)
