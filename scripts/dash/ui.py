"""Curses dashboard front end for scripts/start.sh. Usage: ui.py [kit-folder]. Stdlib only."""
import curses, locale, os, shlex, subprocess, sys, threading, time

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
SHOWN = 4  # project rows on screen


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
    """Daemon thread: machine/model every 2 s, Tor every 30 s, version warning once. Never raises."""
    def __init__(self):
        super().__init__(daemon=True)
        self.snap = {"tor": None, "model": None, "machine": None, "warn": None}

    def run(self):
        last_tor, first = 0.0, True
        while True:
            for key, fn in (("machine", status.machine), ("model", status.model)) + (
                    (("tor", status.tor),) if time.time() - last_tor >= 30 else ()) + (
                    (("warn", status.version_warning),) if first else ()):
                try:
                    self.snap[key] = fn()
                except Exception:
                    pass
                if key == "tor":
                    last_tor = time.time()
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
    """Draw pixel art, two pixel rows to a line of text. The lower half block: Terminal's own font leaves a gap above the upper one."""
    if not curses.has_colors():
        return
    for j in range(0, len(rows), 2):
        low = rows[j + 1] if j + 1 < len(rows) else " " * len(rows[j])
        for i, (a, b) in enumerate(zip(rows[j], low)):
            if a + b != "  ":
                put(win, y + j // 2, x + i, "▄", C(PIXEL[b], PIXEL[a]))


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
        return f"Websites see {tor['exit']} instead."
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
    first = max(0, min(st.selected - 1, len(st.projects) - SHOWN))  # scroll so the selected name is always drawn
    for i, name in enumerate(st.projects[first:first + SHOWN], first):
        sel = i == st.selected
        put(w, 9 + i - first, 2, f" {'►' if sel else ' '} {name:<40}", block(MID) if sel else C(HI))

    box(w, 14, 1, 30, 4, "COMMANDS")
    ms, enter = mod.get("state"), "Start " + st.projects[st.selected] if have else "Create a project"
    put(w, 15, 2, f" ENTER   {enter if len(enter) < 19 else enter[:17] + '…':<19}", block(HI))
    for y, k, text, on in ((16, "N", "New project", True), (17, "M", "Stop AI model", ms in ("ready", "loading")), (18, "Q", "Quit", True)):
        cap(w, y, 5, k, text, on, 3)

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
    if snap["warn"]:
        put(w, 23, 2, snap["warn"][:77], C(AMBER))
    win.refresh()


def reveal(path):
    """Open a folder in Finder (stubbed in tests)."""
    subprocess.run(["open", path], check=False, timeout=10)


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
        put(w, 4, 3, text[:76], C(MID))
        if typed:
            put(w, 6, 3, "> " + buf[-70:], C(WHITE))
        put(w, 8, 3, err[:76], C(AMBER))
        x = 3
        for k, what in keys:
            cap(w, 10 if typed else 6, x, k, what)
            x += len(k) + len(what) + 6
        y0, x0 = w.getbegyx()
        win.move(y0 + 6, x0 + min(5 + len(buf), 77))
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


def new_project(win, kit, existing):
    """Ask for a name and an optional folder, create the project. Returns its name, or None if cancelled."""
    err = ""
    while True:  # name
        name = ask(win, "New project name", "Lower-case letters, digits and hyphens, like client-site", err)
        if not name:
            return None
        err = state.valid_project_name(name.strip(), existing) or ""
        if not err:
            name = name.strip()
            break
    err = ""
    while True:  # source folder, then create
        raw = ask(win, "Folder with the project's files", "Drag a folder here from Finder, or press Enter for none", err)
        if raw is None:
            return None
        try:
            parts = shlex.split(raw.strip())  # Terminal quotes or backslash-escapes a dragged path
            if len(parts) > 1:
                raise ValueError("Drop one folder only")
            src = state.check_source(os.path.expanduser(parts[0])) if parts else None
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


def explainer(win):
    """Show the Tor explainer; True on Enter, False on q."""
    text = open(os.path.join(HERE, "tor_explainer.txt"), encoding="utf-8").read().splitlines()
    win.erase()
    w = centred(win)
    for i, line in enumerate(text):
        put(w, i + 2, 2, line, C(HI) | curses.A_BOLD if i in (0, 5) else C(MID))
    cap(w, len(text) + 4, 2, "ENTER", "Continue"); cap(w, len(text) + 4, 22, "Q", "Go back")
    win.refresh()
    while True:
        k = win.getch()
        if k in (10, 13, curses.KEY_ENTER):
            return True
        if k in (ord("q"), ord("Q")):
            return False


def run(win, kit):
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    win.bkgd(" ", C(MID))  # our own black behind everything, so a light Terminal theme reads the same
    st, poller = state.State(state.list_projects(kit)), Poller()
    poller.start()
    win.timeout(250)
    while True:
        draw(win, st, poller.snap)
        k = win.getch()
        if k == -1:
            continue
        action = st.handle_key(KEYS.get(k) or (chr(k) if 0 <= k < 256 else ""))
        if action == "quit":
            return None
        if action == "new":  # also Enter on an empty list
            name = new_project(win, kit, st.projects)
            st.projects = state.list_projects(kit)
            st.selected = min(st.selected, max(len(st.projects) - 1, 0))
            if name in st.projects:
                st.selected = st.projects.index(name)
        if action == "stop-model" and (poller.snap["model"] or {}).get("state") in ("ready", "loading"):
            if ask(win, "Stop the AI model?", "This frees its memory. Any open session stops answering.", typed=False,
                   keys=(("ENTER", "Stop it"), ("ESC", "Keep it running"))) is not None:
                wait(win, "Stopping the AI model...")
                subprocess.run([os.path.join(kit, "scripts", "start.sh"), "--stop-model"], stdin=subprocess.DEVNULL, capture_output=True)
        if action == "start":
            if st.tor:
                win.timeout(-1)
                ok = explainer(win)
                win.timeout(250)
                if not ok:
                    continue
            return st


def main():
    kit = os.path.realpath(sys.argv[1]) if len(sys.argv) > 1 else os.path.realpath(os.path.join(HERE, "..", ".."))
    locale.setlocale(locale.LC_ALL, "")
    st = curses.wrapper(run, kit)  # endwin runs on return
    if st is None:
        return 0
    argv, env = state.start_command(st, kit)
    os.execve(argv[0], argv, {**os.environ, **env})


if __name__ == "__main__":
    sys.exit(main())
