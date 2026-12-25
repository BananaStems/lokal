"""Curses dashboard front end for scripts/start.sh. Usage: ui.py [kit-folder]. Stdlib only."""
import curses, json, locale, os, re, shlex, signal, subprocess, sys, termios, textwrap, threading, time

sys.dont_write_bytecode = True  # a cache file new in the kit would count as a change after a session without the sandbox
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from dash import art, state, status

HERE = os.path.dirname(os.path.abspath(__file__))
KEYS = {curses.KEY_LEFT: "KEY_LEFT", curses.KEY_RIGHT: "KEY_RIGHT", curses.KEY_UP: "KEY_UP",
        curses.KEY_DOWN: "KEY_DOWN", curses.KEY_ENTER: "KEY_ENTER"}
# DOS green, dark to light, as xterm-256 colours; amber is for warnings only. LOW: the same in a terminal with 8 colours.
BK, DIM, FRAME, LO, MID, HI, WHITE, AMBER = 16, 22, 28, 35, 41, 120, 194, 214
LOW = {BK: 0, DIM: 2, FRAME: 2, LO: 2, MID: 2, HI: 2, WHITE: 7, AMBER: 3}
PIXEL = {"r": DIM, "k": BK, "d": FRAME, "m": MID, "l": HI, "w": WHITE, " ": BK}
PAIRS = {}
LPM_NOTE = os.path.join(os.path.dirname(state.BACKUP_NOTE), "low-power-mode")  # "<pid> <AC> <battery>" as it was, for the next start: a closed window cannot ask for the password
SHOWN = 4  # project rows on screen
PAGE = 17  # lines of a page on screen
ROWS, COLS = 40, 140  # OpenCode hides its sidebar in a smaller window
# Mouse reports, pasting, keyboard mode, colours, other screen, hidden cursor: what a killed OpenCode leaves on.
# 1047, as 1049 would also move the cursor up over the message.
RESET = "\x1b[?1000l\x1b[?1002l\x1b[?1003l\x1b[?1006l\x1b[?2004l\x1b[<u\x1b[0m\x1b[?1047l\x1b[?25h"


def C(fg, bg=BK):
    """Attribute for a text and background colour; the pair is made on first use."""
    if not curses.has_colors():  # a terminal without colour (vt100) has no pairs
        return 0
    if curses.COLORS < 256:
        fg, bg = LOW[fg], LOW[bg]
    if (fg, bg) not in PAIRS:
        PAIRS[fg, bg] = len(PAIRS) + 1
        curses.init_pair(PAIRS[fg, bg], fg, bg)
    return curses.color_pair(PAIRS[fg, bg])


class Poller(threading.Thread):
    """Daemon thread: machine/model every 2 s, Tor every 30 s, version warning and new versions of Lokal once. Never raises."""
    def __init__(self, history):
        super().__init__(daemon=True)
        self.history = history
        self.snap = {"tor": None, "model": None, "machine": None, "warn": None, "updates": None}
        self.paused = False

    def run(self):
        last_tor, first = -30.0, True
        while True:
            if self.paused:
                time.sleep(.25)
                continue
            for key, fn in (("machine", status.machine), ("model", status.model)) + (
                    (("tor", status.tor),) if time.monotonic() - last_tor >= 30 else ()) + (
                    (("warn", status.version_warning), ("updates", lambda: status.updates(self.history))) if first else ()):
                try:
                    self.snap[key] = fn()
                except Exception:
                    pass
                if key == "tor":
                    last_tor = time.monotonic()
            first = False
            time.sleep(2)


def put(win, y, x, text, attr=0):
    try:
        win.addstr(y, x, text, attr)
    except (curses.error, UnicodeError):
        pass  # drawing at the last cell raises; harmless


def centred(win):
    """The 80x24 area in the middle of the window, so a bigger window keeps the layout."""
    rows, cols = win.getmaxyx()
    return win.derwin(24, 80, (rows - 24) // 2, (cols - 80) // 2) if state.fits(cols, rows) else win


def pixels(win, y, x, rows):
    """Draw pixel art, two pixel rows to a line of text. The lower half block: Terminal's own font leaves a gap above the upper one.
    Under the lower one it leaves a thin line, which the underline fills."""
    if not curses.has_colors():
        return
    for j in range(0, len(rows), 2):
        low = rows[j + 1] if j + 1 < len(rows) else " " * len(rows[j])
        for i, (a, b) in enumerate(zip(rows[j], low)):
            if a + b != "  ":
                put(win, y + j // 2, x + i, "▄", C(PIXEL[b], PIXEL[a]) | curses.A_UNDERLINE)


def block(bg):
    """Black text on a solid colour: the selected project and the one thing Enter does."""
    return (C(BK, bg) if curses.has_colors() else curses.A_REVERSE) | curses.A_BOLD


def cap(win, y, x, key, text, on=True, gap=1):
    """A key and what it does. Dim when the key has nothing to do right now."""
    put(win, y, x, f"[{key}]", C(LO if on else FRAME))
    if on:
        put(win, y, x + 1, key, C(WHITE) | curses.A_BOLD)
    put(win, y, x + len(key) + 2 + gap, text, C(HI if on else FRAME))


def box(win, y, x, width, rows, title):
    put(win, y, x, "╔" + "═" * (width - 2) + "╗", C(FRAME))
    for i in range(y + 1, y + rows + 1):
        put(win, i, x, "║", C(FRAME)); put(win, i, x + width - 1, "║", C(FRAME))
    put(win, y + rows + 1, x, "╚" + "═" * (width - 2) + "╝", C(FRAME))
    put(win, y, x + 2, f" {title} ", C(HI) | curses.A_BOLD)


def switch(win, y, key, name, on, text, warn=False):
    """A key that turns something on or off. Below it: what it would give you (off) or will do (on)."""
    cap(win, y, 33, key, name)
    put(win, y, 52, "     ", C(BK, MID if on else DIM))
    put(win, y, 55 if on else 52, "  ", C(BK, WHITE if on else LO))
    put(win, y, 58, "ON" if on else "OFF", C(WHITE if on else LO) | curses.A_BOLD)
    put(win, y + 1, 37, text, C(AMBER if warn else MID))


def tor_text(on, tor, ego):
    """The line under the Tor switch, in at most 40 characters."""
    if not on:
        return "Turn on to hide your IP address."
    if ego:  # start.sh closes it: it is not routed through Tor
        return "Hides your IP. ego lite will close."
    if tor.get("state") == "connected":
        return "Each session gets its own address."  # the next one's is not known yet
    return "Connecting to Tor..." if tor.get("state") == "starting" else "Hides your IP address. Loads slower."


def draw(win, st, snap):
    win.erase()
    rows, cols = win.getmaxyx()
    if not state.fits(cols, rows):
        put(win, 0, 0, "Make the window bigger (80×24)")
        return win.refresh()
    w, have = centred(win), bool(st.projects)
    tor, mod, mach = snap["tor"] or {}, snap["model"] or {}, snap["machine"] or {}
    pixels(w, 1, 2, art.LOGO)
    pixels(w, 5, 54, art.WORM)

    put(w, 8, 2, "PROJECTS", C(HI) | curses.A_BOLD)
    if have:
        put(w, 8, 12, f"{st.selected + 1} of {len(st.projects)}", C(LO))
        cap(w, 8, 34, "↑↓", "choose")
    else:
        put(w, 9, 2, "None yet. Press ENTER to create one.", C(AMBER))
    cap(w, 13, 3, "S", "Open without the sandbox", have and not st.tor)
    first = max(0, min(st.selected - 1, len(st.projects) - SHOWN))  # scroll so the selected name is always drawn
    for i, name in enumerate(st.projects[first:first + SHOWN], first):
        sel = i == st.selected
        put(w, 9 + i - first, 2, f" {'►' if sel else ' '} {name:<40}", block(MID) if sel else C(HI))

    box(w, 14, 1, 30, 4, "COMMANDS")
    ms, enter = mod.get("state"), "Start " + st.projects[st.selected] if have else "Create a project"
    put(w, 15, 2, f" ENTER   {enter if len(enter) < 19 else enter[:17] + '…':<19}", block(HI))
    for y, x, k, text, on in ((16, 3, "N", "New project", True), (16, 19, "O", "Output", have), (17, 3, "B", "Back up", True), (17, 19, "Q", "Quit", True),
                              (18, 3, "M", "Stop model", ms in ("ready", "loading"))):
        cap(w, y, x, k, text, on)

    box(w, 14, 31, 48, 4, "SWITCHES")
    switch(w, 15, "T", "Tor", st.tor, tor_text(st.tor, tor, mach.get("ego")))
    switch(w, 17, "P", "Performance", st.perf,  # one keypress; say what it does before Enter
           "Quits your apps and background services." if st.perf else "Turn on to give the AI more memory.", st.perf)

    box(w, 20, 1, 78, 1, "STATUS")
    model, colour = {"ready": ("● ready", HI), "loading": ("● loading", AMBER), "off": ("○ off", LO)}.get(ms, ("○ checking", LO))
    tps, gpu = mod.get("tps"), mach.get("gpu_limit_mb")
    for x, label, value, c in ((3, "AI model", model, colour), (20, "", "" if tps is None else f"{tps:.0f} tok/s", MID),
                               (31, "Memory", f"{mach['ram_used_gb']:.0f} of {mach['ram_total_gb']:.0f} GB" if mach else "-", HI),
                               (51, "Disk", f"{mach['disk_free_gb']:.0f} GB free" if mach else "-", HI),
                               (69, "GPU" if gpu else "", f"{gpu / 1024:.0f} GB" if gpu else "", HI)):
        put(w, 21, x, label, C(LO)); put(w, 21, x + len(label) + 1, value, C(c))
    if st.history:
        text = f" Lokal {number(st.history)} "
        put(w, 22, 60 - len(text), text, C(MID)); put(w, 22, 60, " " * 17); cap(w, 22, 61, "V", "What's new")
    if snap["updates"]:
        text = " Update waits: files changed " if os.path.exists(state.BEFORE) else f" [U] Update to {number(snap['updates'])} "
        put(w, 22, 3, text, C(AMBER) | curses.A_BOLD)
    if snap["warn"]:
        put(w, 23, 2, snap["warn"][:77], C(AMBER))
    win.refresh()


def reveal(path, *flags):
    """Open a folder in Finder, or with -R show where it is (stubbed in tests)."""
    subprocess.run(["open", *flags, path], check=False, timeout=10)


def show_output(kit, name):
    """Finder with the project's output folder selected. -R never opens it: an agent could have put a link to a program there."""
    proj = os.path.join(kit, "projects", name)
    out = os.path.join(proj, "output")
    reveal(out if os.path.isdir(out) else proj, "-R")


def ask(win, title, text="", err="", typed=True, keys=(("ENTER", "Confirm"), ("ESC", "Cancel"))):
    """A question or notice (typed=False). Returns the text, or None on Esc."""
    win.timeout(-1)
    try:
        curses.curs_set(int(typed))
    except curses.error:
        pass
    buf = ""
    while True:
        win.erase()
        w = centred(win)
        put(w, 2, 3, title, C(HI) | curses.A_BOLD)
        for i, line in enumerate(text.split("\n")[:2]):
            put(w, 4 + i, 3, line[:76], C(MID))
        if typed:
            put(w, 6, 3, "> " + buf[-70:], C(WHITE))
        put(w, 8, 3, err[:76], C(AMBER))
        x = 3
        for k, what in keys:
            cap(w, 10 if typed else 6, x, k, what)
            x += len(k) + len(what) + 6
        y0, x0 = w.getbegyx()
        try:
            win.move(y0 + 6, x0 + min(5 + len(buf), 77))
        except curses.error:
            pass  # the window was made smaller
        win.refresh()
        try:
            k = win.get_wch()
        except curses.error:
            continue
        if k in ("\n", "\r", curses.KEY_ENTER):
            break
        if k == "\x1b":
            buf = None
            break
        if k in ("\x7f", "\b", curses.KEY_BACKSPACE):
            buf = buf[:-1]
        elif typed and isinstance(k, str) and k.isprintable():
            buf += k
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    win.timeout(250)
    return buf


def notice(win, title, text):
    ask(win, title, text, typed=False, keys=(("ENTER", "Continue"),))


def wait(win, text):
    win.erase(); put(centred(win), 2, 3, text, C(HI)); win.refresh()


def one_folder(raw):
    """The path in what was typed or dragged in, or None for nothing."""
    parts = shlex.split(raw.strip())  # Terminal quotes or backslash-escapes a dragged path
    if len(parts) > 1:
        raise ValueError("Drop one folder only")
    return os.path.expanduser(parts[0]) if parts else None


def new_project(win, kit):
    """Ask for a name and an optional folder, create the project. Returns its name, or None if cancelled."""
    err = ""
    while True:  # name
        name = ask(win, "New project name", "Lower-case letters, digits and hyphens, like client-site", err)
        if not name:
            return None
        err = state.valid_project_name(name.strip(), state.list_projects(kit)) or ""
        if not err:
            name = name.strip()
            break
    err = ""
    while True:  # source folder, then create
        raw = ask(win, "Folder with the project's files", "Drag a folder here from Finder, or press Enter for none", err)
        if raw is None:
            return None
        try:
            src = one_folder(raw)
            src = state.check_source(src) if src else None
        except ValueError as e:
            err = str(e)
            continue
        break
    proj = os.path.join(kit, "projects", name)
    problem, code = "", 0
    os.makedirs(os.path.join(kit, "projects"), exist_ok=True)  # a fresh install has none
    try:  # exit 1 = folders and brain exist but the first commit was blocked; anything else is fatal
        r = subprocess.run([os.path.join(kit, "scripts", "new-project.sh"), "projects/" + name], cwd=kit,
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        code = r.returncode
        if code:
            problem = (r.stderr.strip().splitlines() or ["exit %d" % code])[-1]
    except (OSError, subprocess.TimeoutExpired) as e:
        problem, code = str(e), -1
    if problem and not (code == 1 and os.path.isdir(proj) and not os.path.islink(proj)):
        notice(win, "Could not create the project", problem)
        return None
    if problem:
        notice(win, "Project created, with a warning", problem)
    copied, failed = 0, False
    if src:
        wait(win, "Copying files, please wait...")  # a big folder takes minutes
        try:
            copied = state.copy_into(src, proj, kit)
        except (ValueError, state.CopyError) as e:
            failed = True
            copied = getattr(e, "copied", 0)
            notice(win, f"Copied {copied} files, then failed" if copied else "Copying failed", str(e))
    if not copied and not failed:
        reveal(proj)
    return name


def back_up(win, kit):
    """Ask where to, then copy the projects and brains there."""
    last, err = state.last_backup_folder(), ""
    hint = f"Press Enter for {last}, or drag another folder here" if last else "Drag a folder here from Finder, best on another drive"
    while True:
        raw = ask(win, "Back up projects and brains to", hint, err or "Beware: a folder that syncs (iCloud, OneDrive, Dropbox) uploads them.")
        if raw is None:
            return
        try:
            folder = one_folder(raw) or last
            if not folder:
                raise ValueError("Drag a folder here, or press ESC to cancel")
            wait(win, "Backing up, please wait. The first time can take minutes...")
            dst = state.back_up(folder, kit)
            same = os.stat(dst).st_dev == os.stat(kit).st_dev
        except ValueError as e:
            err = str(e)
            continue
        except OSError as e:
            return notice(win, "The backup is not complete", str(e))
        return notice(win, "Backed up to " + dst, "This is the same disk as Lokal: it does not help if the disk fails." if same
                      else "Chats and the AI model are not in it.")


def page(win, lines, heads=(0,), yes=("ENTER", "Continue"), no=("Q", "Go back"), any_no=False, tall=False):
    """A page to read, with the arrow keys when it is long; True on the yes key, False on Q or Esc (any_no: on any other key).
    tall: one that is longer than PAGE starts at the top of the window, and uses 22 lines."""
    row, height, gap = (0, 22, 1) if tall and len(lines) > PAGE else (2, PAGE, 2)  # above the text, of it, below it
    top, end = 0, max(0, len(lines) - height)
    accept = (10, 13, curses.KEY_ENTER) if yes[0] == "ENTER" else (ord(yes[0]), ord(yes[0].lower()))
    curses.flushinp()  # a key pressed before the page was up is not an answer to it
    win.timeout(-1)
    try:
        while True:
            win.erase()
            size = win.getmaxyx()
            fits = state.fits(size[1], size[0])
            if fits:
                w = centred(win)
                for i, line in enumerate(lines[top:top + height]):
                    put(w, i + row, 2, line, C(HI) | curses.A_BOLD if i + top in heads else C(MID))
                y = min(len(lines), height) + row + gap
                x = max(22, 2 + len(yes[0]) + 3 + len(yes[1]) + 5)  # 5 columns after the first button, so a long one is not cut off
                cap(w, y, 2, *yes); cap(w, y, x, *no)
                if end:
                    cap(w, y, max(42, x + len(no[0]) + 3 + len(no[1]) + 5), "↑↓", "read more")
            else:  # no yes to a page that is cut off
                put(win, 0, 0, "Make the window bigger (80×24)")
            win.refresh()
            k = win.getch()
            if k in accept:
                if fits:
                    return True
            elif k in (ord("q"), ord("Q"), 27) or any_no and k not in (-1, curses.KEY_RESIZE):
                return False
            top = min(max(top + {curses.KEY_UP: -1, curses.KEY_DOWN: 1}.get(k, 0), 0), end)
    finally:
        win.timeout(250)


def shown(text):
    """Text from a file or a file's name: nothing in it may move the cursor or run past the window."""
    return "".join(c if c.isprintable() else "?" for c in text)


def check_proxy(win, st):
    """A proxy on this Mac that stays on cuts apps off, long after what set it has gone."""
    found = [p for p in status.local_proxies() if p not in st.proxy_left]
    if not found:
        return
    lines = ["A proxy on this Mac is on", "", "Every app here sends its internet traffic to an address on this Mac:", "",
             *dict.fromkeys(shown(f"- {service}: {address}")[:76] for service, _, address in found), "",
             "If nothing answers there, apps such as Claude cannot connect. Turn it off,", "unless you run a proxy of your own."]
    if not page(win, lines, yes=("Y", "Turn it off"), no=("ESC", "Leave it on")):
        st.proxy_left += found
    elif not status.proxies_off(found):
        for service in dict.fromkeys(p[0] for p in status.local_proxies() if p in found):
            notice(win, "The proxy is still on", textwrap.fill(f"Turn it off in System Settings > Network > {shown(service)[:40]} > Details > Proxies.", 76))


def no_sandbox_warning(win, name):
    return page(win, [f"Open {shown(name)[:40]} without the sandbox?", "",
                      "This is a local AI model that rarely refuses, and it makes mistakes.",
                      "Without the sandbox it can do anything you can do on this Mac:", "",
                      "- read, change and delete your files, in every project and on other drives",
                      "- read passwords and keys saved in files, and send them over the internet",
                      "- open apps, change settings, and change Lokal itself", "",
                      "Only the folders with your Claude skills stay closed to it.", "",
                      "A bad web page could trick it into any of this. Back up first.",
                      "This counts for this opening only."], yes=("Y", "Open without the sandbox"), no=("ESC", "Go back"))


def read_note():
    """What state.BEFORE holds: None when there is none, {} when it cannot be read."""
    try:
        with open(state.BEFORE, encoding="utf-8") as f:
            note = json.load(f)
        if (isinstance(note["kit"], str) and isinstance(note["pid"], int) and isinstance(note["files"], dict)
                and all(isinstance(f, str) for f in note.setdefault("tracked", [])) and isinstance(note.setdefault("commit", ""), str)):
            return note
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        pass
    return {}


def save_note(kit, note, pid):
    """pid: the window whose session is open, or 0 when the files still wait for an answer."""
    os.makedirs(os.path.dirname(state.BEFORE), exist_ok=True)
    with open(state.BEFORE + ".new", "w", encoding="utf-8") as f:
        json.dump({**note, "kit": kit, "pid": pid}, f)
    os.replace(state.BEFORE + ".new", state.BEFORE)


def git_out(kit, *args):
    """What git prints, "" on a failure. Asked before the session only: git runs what .git/config names."""
    try:
        r = subprocess.run(["git", "-C", kit, *args], stdin=subprocess.DEVNULL, capture_output=True)
    except OSError:
        return ""
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""


def drop_note():
    try:
        os.unlink(state.BEFORE)
    except OSError:
        pass  # it is then looked at again next time


def held(note):
    """Is another window's session without the sandbox open? The command too: after a restart of the Mac the number may be another program's."""
    return bool(note) and note["pid"] not in (0, os.getpid()) and "dash/ui.py" in subprocess.run(
        ["/bin/ps", "-o", "command=", "-p", str(note["pid"])], capture_output=True, text=True, errors="replace").stdout


OTHER_WINDOW = ("Another window has a project open without the sandbox", "Close that session first, so that Lokal can check its files after it.")


def note_files(win, kit):
    """Before a session without the sandbox: the note that Lokal's files are compared with afterwards, also saved for when this window is closed.
    Files that still wait for an answer keep their earlier note. None, after saying why, when the session must not open."""
    wait(win, "Noting Lokal's files...")
    note = read_note()  # again: the warning may have stood there while another window opened one
    if held(note):
        return notice(win, *OTHER_WINDOW)
    if note is not None and (not note or note["kit"] != kit and os.path.isdir(note["kit"])):
        return notice(win, "Not opened: an earlier session is not settled", "Start Lokal again: press Y on its page, or put the files back.")
    if os.path.exists(os.path.join(kit, ".git", "lokal-update")):  # its new files would count as changes
        return notice(win, "Not opened: Lokal is updating in another window", "Wait until it has finished.")
    note = note or {"files": state.fingerprint(kit), "commit": git_out(kit, "rev-parse", "HEAD").strip(),
                    "tracked": git_out(kit, "ls-tree", "-r", "-z", "--name-only", "HEAD").split("\0")[:-1]}  # the files git can put back
    try:
        save_note(kit, note, os.getpid())
    except OSError as e:
        return notice(win, "Not opened: Lokal could not note its files", shown(str(e)))
    return note


def restore_lines(kit, names, intro, commit=""):
    """The command that puts these files back, or with names=None all of them. A long path to Lokal is left to the reader.
    commit: the one from before the session, as the AI may have committed its changes. Shortened, so that the names fit beside it."""
    commit = commit[:12] if re.fullmatch(r"[0-9a-f]{40,64}", commit) else "HEAD"
    prefix, where = f"  git -C {shlex.quote(kit)} checkout {commit} -- ", " in Terminal:"
    if len(prefix) + 1 > 76 or not kit.isprintable():
        prefix, where = f"  git checkout {commit} -- ", " in Lokal's folder:"
    command = prefix + " ".join(map(shlex.quote, names or []))
    if names and len(command) <= 76 and command.isprintable():
        return [intro + where, command]
    return [intro + where, prefix + ".", "This also undoes your own edits to Lokal's files."]


def change_lines(names, kit, tracked, commit="", back=False):
    """The page about changed files, in at most 22 lines: what runs first is named first. back: a key leads to the main screen."""
    names = sorted(names, key=lambda n: 0 if n.startswith(".git/") else 1 if n.startswith("scripts/") else 2)
    in_git = bool(names) and names[0].startswith(".git/")
    new = any(n.endswith(" (new)") for n in names)
    old = [n.removesuffix(" (gone)") for n in names if not n.endswith(" (new)") and not n.startswith(".git/")]
    tracked = set(tracked)
    ours = [n for n in old if n in tracked]
    advice = ["First put right what is under .git/, as git itself runs it: delete new",
              "files in .git/hooks, and look through .git/config."] if in_git else []
    advice += restore_lines(kit, ours, "Put files back", commit) if ours else []
    if len(ours) < len(old):
        advice.append("Files that git does not track cannot be put back this way.")
    if new:
        advice.append("Then delete those marked (new)." if ours else "Delete those marked (new).")
    # ascii: a wide character takes two columns
    names = [shown(n.encode("ascii", "replace").decode()) for n in names]
    names = [n if len(n) <= 76 else "..." + n[-73:] for n in names]
    if len(names) > 12:
        names = names[:11] + [f"and {len(names) - 11} more."]
    last = f"Any other key goes {'back to Lokal' if back else 'on'}. This page then comes back when Lokal starts."
    lines = ["Files of Lokal changed while the sandbox was off", "", *names, "", *advice, "", last]
    if len(lines) > 22:
        del lines[-2], lines[1]
    return lines


def check_files(win, kit, note, back=False):
    """After such a session: names what changed. True when nothing did, or the user says the changes are theirs.
    Otherwise the note stays, and the page comes back."""
    wait(win, "Checking Lokal's files...")
    names = state.changed(note["files"], state.fingerprint(kit))
    go = not names or page(win, change_lines(names, kit, note["tracked"], note["commit"], back), yes=("Y", "These changes are mine"),
                           no=("ESC", "Back to Lokal" if back else "Go on"), any_no=True, tall=True)
    if not held(read_note()):  # another window's session may have begun while the page stood here
        if go:
            drop_note()
        else:
            try:
                save_note(kit, note, 0)  # from memory: the session may have changed or removed the file
            except OSError:
                pass
    return go


def check_left(win, kit):
    """The check that an earlier session left open. False while another window's session without the sandbox is open."""
    note = read_note()
    if note is None:
        return True
    if held(note):
        return False
    if not note:
        if page(win, ["Lokal cannot check its files", "", "Its note from before a session without the sandbox is damaged.", "",
                      *restore_lines(kit, None, "If in doubt, put files back"), "", "Any other key goes on. This page then comes back when Lokal starts."],
                yes=("Y", "Forget the note"), no=("ESC", "Go on"), any_no=True) and not held(read_note()):
            drop_note()
        return True
    check_files(win, note["kit"] if os.path.isdir(note["kit"]) else kit, note)  # its own kit, or this one when that was moved
    return True


def number(versions):
    return versions[0][1].split()[0]


def notes(versions):
    """Versions as lines for a page, and which of them are headings."""
    lines, heads = [], []
    for _, title, items in versions:
        heads.append(len(lines))
        lines.append("Version " + title)
        for item in items:
            lines += textwrap.wrap(item, 74, initial_indent="  ", subsequent_indent="    ")
        lines.append("")
    return lines[:-1], heads


def offer_update(win, st, new):
    """True for yes. U and not Enter: this page comes up by itself, maybe just as Enter is pressed to open a project."""
    lines, heads = notes(new)
    intro = [f"Lokal {number(new)} is ready. You have {number(st.history)}.", "",
             "It takes a few minutes and stops the AI model, so finish open chats first.", ""]
    return page(win, intro + lines, [0] + [h + len(intro) for h in heads], ("U", "Update now"), ("ESC", "Later"))


def explainer(win):
    return page(win, open(os.path.join(HERE, "tor_explainer.txt"), encoding="utf-8").read().splitlines(), (0, 5))


def apply_request(win, st, on):
    """Do what the sidebar asked for. The AI can ask too, so what exposes something needs Y here: a stray Enter does nothing."""
    if on == st.tor:
        return
    if on:
        st.explained = st.explained or explainer(win)
        yes = st.explained and (not status.machine()["ego"] or page(
            win, ["Turning Tor on closes ego lite", "", "ego lite does not go through Tor, so Lokal quits it first.",
                  "Finish what you are doing there before you go on."], yes=("ENTER", "Turn Tor on"), no=("ESC", "Keep Tor off")))
    else:
        yes = page(win, ["Turn Tor off?", "", "Websites will see this Mac's own IP address.",
                         "The AI can still see what was said and found in this chat."], yes=("Y", "Turn Tor off"), no=("ESC", "Keep Tor on"))
    if yes:
        st.lists.setdefault(st.projects[st.selected], "tor" if st.tor else "open")  # the chat stays in the list it began in
        st.tor = on


def performance_page(win, kit, st):
    """What performance mode is about to stop, from start.sh's dry run, which stops nothing."""
    wait(win, "Checking which apps are open...")
    argv, env = state.start_command(st, kit)
    found = {}
    try:
        r = subprocess.run(argv, env={**os.environ, **env, "START_DRYRUN": "1"}, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
        found = dict(l.split(": ", 1) for l in r.stdout.splitlines() if ": " in l)
    except (OSError, subprocess.TimeoutExpired):
        pass
    apps = found.get("would quit", "Could not list them: every open app that is not on the keep list.") or "None are open."
    lines, heads = ["Performance mode quits these apps", *textwrap.wrap(apps, 76, max_lines=6)], [0]
    background = found.get("would stop services", "").split() + found.get("would stop agents", "").split()
    if background:
        heads.append(len(lines) + 1)
        lines += ["", "and stops these background programs", *textwrap.wrap(", ".join(background), 76, max_lines=5)]
    return page(win, lines + ["", "Save your work first. Terminal, Finder, and VPN, password, security and",
                              "sync apps stay open. It may ask for your Mac password."], heads)


def low_power(kit):
    """Low Power Mode as "<AC> <battery>", 1 for on."""
    out = subprocess.run(["pmset", "-g", "custom"], capture_output=True).stdout
    return subprocess.run([os.path.join(kit, "scripts", "start.sh"), "--lpm-parse"], input=out, capture_output=True).stdout.decode().strip()


def restore_low_power(kit, st):
    """Undo what performance mode did to it. Outside curses: this may ask for the Mac password."""
    if st.lpm and "1" in st.lpm:
        ac, batt = ("1" if was + now == "10" else "0" for was, now in zip(st.lpm.split(), low_power(kit).split()))
        subprocess.run([os.path.join(kit, "scripts", "start.sh"), "--lpm-restore"],
                       env={**os.environ, "PERF_RESTORE_LPM_AC": ac, "PERF_RESTORE_LPM_BATT": batt})
        if os.path.exists(LPM_NOTE):
            os.unlink(LPM_NOTE)
    st.lpm, st.kept = None, False


def session(win, kit, st, chat, sandbox=True):
    """Lend the terminal to start.sh and OpenCode until the project is left. Returns the switch the sidebar asked for, or None."""
    name = st.projects[st.selected]
    state.take_request(kit, name)  # drops one left from before
    rows, cols = win.getmaxyx()
    curses.endwin()
    # Ctrl-C stops what runs in front, not Lokal. A function, since an ignored signal would be ignored by start.sh too.
    before = signal.signal(signal.SIGINT, lambda *a: None)
    try:
        if not st.widened and (rows < ROWS or cols < COLS):
            print(f"\x1b[8;{max(rows, ROWS)};{max(cols, COLS)}t", end="", flush=True)
        st.widened = True
        if not st.perf:
            restore_low_power(kit, st)
        elif st.lpm is None:
            st.lpm = low_power(kit)
            if "1" in st.lpm:
                os.makedirs(os.path.dirname(LPM_NOTE), exist_ok=True)
                with open(LPM_NOTE, "w") as f:
                    f.write(f"{os.getpid()} {st.lpm}")
        tty = termios.tcgetattr(0)
        argv, env = state.start_command(st, kit, chat, sandbox)
        code = subprocess.run(argv, env={**os.environ, **env}).returncode
        stopped = code in (130, -signal.SIGINT)  # Ctrl-C while starting: performance mode may be half set up
        st.kept = st.perf and (st.kept or not stopped)
        termios.tcsetattr(0, termios.TCSAFLUSH, tty)
        print("\x1b]0;Lokal\x07", end="", flush=True)  # agent.sh puts Tor in the title
        if code and not stopped:
            print(RESET + "\nPress Enter to go back to Lokal. ", end="", flush=True)
            sys.stdin.readline()
    finally:
        signal.signal(signal.SIGINT, before)
    win.clearok(True)  # draw everything again
    return None if code else state.take_request(kit, name)


def run(win, kit, st):
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    win.bkgd(" ", C(MID))  # our own black behind everything, so a light Terminal theme reads the same
    check_left(win, kit)  # before the poller runs any of Lokal's scripts
    poller = Poller(st.history)
    poller.start()
    win.timeout(250)
    check_proxy(win, st)
    while True:
        draw(win, st, poller.snap)
        k, new = win.getch(), poller.snap["updates"]
        if new and not st.offered and not os.path.exists(state.BEFORE):
            action = "update"  # once by itself; a key pressed just now is dropped
        elif k == -1:
            continue
        else:
            action = st.handle_key(KEYS.get(k) or (chr(k) if 0 <= k < 256 else ""))
        if action == "quit":
            check_proxy(win, st)
            return
        if action == "update" and new:
            st.offered = True
            check_left(win, kit)  # shows what waits, or drops a note that no longer differs
            # An update's new files would count as changes, and "delete those marked (new)" would break it.
            yes = not os.path.exists(state.BEFORE) and offer_update(win, st, new)
            if os.path.exists(state.BEFORE):  # also one that another window wrote while the offer stood here
                notice(win, "The update waits", "Files of Lokal changed while the sandbox was off, or may be changing now.\nAnswer the page about them first: S or the next start shows it.")
            elif yes:
                return "update"
        if action == "history" and st.history:
            page(win, *notes(st.history))
        if action == "new":  # also Enter on an empty list
            name = new_project(win, kit)
            st.projects = state.list_projects(kit)
            st.selected = min(st.selected, max(len(st.projects) - 1, 0))
            if name in st.projects:
                st.selected = st.projects.index(name)
        if action == "back-up":
            back_up(win, kit)
        if action == "output":
            show_output(kit, st.projects[st.selected])
        if action == "stop-model" and (poller.snap["model"] or {}).get("state") in ("ready", "loading"):
            if ask(win, "Stop the AI model?", "This frees its memory. Any open session stops answering.", typed=False,
                   keys=(("ENTER", "Stop it"), ("ESC", "Keep it running"))) is not None:
                wait(win, "Stopping the AI model...")
                subprocess.run([os.path.join(kit, "scripts", "start.sh"), "--stop-model"], stdin=subprocess.DEVNULL, capture_output=True)
        sandbox = True
        if action == "no-sandbox":
            if st.tor:
                notice(win, "Turn Tor off first", "Tor mode needs the sandbox: it is what blocks direct connections.")
            elif not check_left(win, kit):
                notice(win, *OTHER_WINDOW)
            elif no_sandbox_warning(win, st.projects[st.selected]):
                action, sandbox = "start", False
        if action == "start":
            if st.tor and not st.explained:
                st.explained = explainer(win)
                if not st.explained:
                    continue
            if st.perf and not st.kept and not performance_page(win, kit, st):
                continue
            poller.paused = True
            before = None if sandbox else note_files(win, kit)  # says itself why not
            if not sandbox and before is None:
                poller.paused = False
                continue
            chat = ""
            while True:
                asked = session(win, kit, st, chat, sandbox)
                if not sandbox and not check_files(win, kit, before, back=bool(asked)):  # before anything of Lokal runs again
                    asked = None
                if not asked:
                    break
                if not sandbox:
                    st.lists.pop(st.projects[st.selected], None)  # that chat is in the ordinary list (agent.sh)
                sandbox, (on, chat) = True, asked  # only the first opening is without the sandbox
                apply_request(win, st, on)  # a no opens the chat again as it was
            check_proxy(win, st)
            poller.paused = False


def main():
    kit = os.path.realpath(sys.argv[1]) if len(sys.argv) > 1 else os.path.realpath(os.path.join(HERE, "..", ".."))
    try:
        locale.setlocale(locale.LC_ALL, "")
    except locale.Error:  # the shell names one macOS lacks, such as en_US.utf8 from a Linux profile
        locale.setlocale(locale.LC_ALL, "en_US.UTF-8")
    st = state.State(state.list_projects(kit))
    st.history = state.history(kit)
    try:
        with open(LPM_NOTE) as f:
            pid, was = f.read().split(" ", 1)
        os.kill(int(pid), 0)  # that window is still open and puts it back itself
    except ProcessLookupError:
        st.lpm = was
    except (OSError, ValueError):
        pass
    try:
        action = curses.wrapper(run, kit, st)  # endwin runs on return
    finally:
        restore_low_power(kit, st)
    if action == "update":
        script = os.path.join(kit, "scripts", "update.sh")
        os.execv(script, [script])
    return 0


if __name__ == "__main__":
    sys.exit(main())
