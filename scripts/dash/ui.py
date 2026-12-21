"""Curses dashboard front end for scripts/start.sh. Usage: ui.py [kit-folder]. Stdlib only."""
import curses, locale, os, shlex, subprocess, sys, threading, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from dash import state, status

HERE = os.path.dirname(os.path.abspath(__file__))
BANNER = [
    " ██╗      ██████╗ ██╗  ██╗ █████╗ ██╗     ",
    " ██║     ██╔═══██╗██║ ██╔╝██╔══██╗██║     ",
    " ██║     ██║   ██║█████╔╝ ███████║██║     ",
    " ██║     ██║   ██║██╔═██╗ ██╔══██║██║     ",
    " ███████╗╚██████╔╝██║  ██╗██║  ██║███████╗",
    " ╚══════╝ ╚═════╝ ╚═╝  ╚═╝╚═╝  ╚═╝╚══════╝",
]
KEYS = {curses.KEY_LEFT: "KEY_LEFT", curses.KEY_RIGHT: "KEY_RIGHT", curses.KEY_UP: "KEY_UP",
        curses.KEY_DOWN: "KEY_DOWN", curses.KEY_ENTER: "KEY_ENTER"}
G, M, Y, DIM, SEL, BOX, W = 1, 3, 4, 5, 6, 7, 8  # colour pair ids


def P(n):
    return curses.color_pair(n) if curses.has_colors() else 0  # a terminal without colour (vt100) has no pairs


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


def key_panel(st):
    """(column, row, key, plain-words action, dim) for the key panel under the Mode row."""
    have = bool(st.projects)
    return (
        (1, 0, "←→", "choose project", False),
        (1, 1, "N", "new project" if have else "create your first project", False),
        (33, 0, "T", "Tor: on  (turn off)" if st.tor else "Tor: off  (turn on)", False),
        (33, 1, "⏎", "start session", not have),
        (58, 0, "P", "Performance: " + ("on" if st.perf else "off"), False),
        (58, 1, "Q", "quit", False),
    )


def tor_rows(st, tor):
    """The Tor and Exit rows of the Status box: (label, text, colour) with colour one of G, Y, DIM, W."""
    if not st.tor:  # Open mode: Tor is not in use, so its state and exit IP would mislead (shortened to fit the 19-cell box)
        return [("Tor", "○ not used (Open)", DIM), ("Exit", "-", W)]
    ts = tor.get("state")
    if ts == "starting":
        t = ("● starting", Y)
    else:
        t = (("● " if ts == "connected" else "○ ") + (ts or "checking"), G if ts == "connected" else DIM)
    return [("Tor", *t), ("Exit", (tor.get("exit") or "-") if ts == "connected" else "-", W)]


def draw(win, st, snap, msg=""):
    win.erase()
    rows, cols = win.getmaxyx()
    if not state.fits(cols, rows):
        put(win, 0, 0, "Make the window bigger (80×24)")
        return win.refresh()
    for i, line in enumerate(BANNER):
        put(win, i, 0, line, P(M) | curses.A_BOLD)
    tor, mod, mach = snap["tor"] or {}, snap["model"] or {}, snap["machine"] or {}
    dot = lambda on, word: ("● " + word, P(G)) if on else ("○ " + word, P(DIM))
    tor_part = [(a, b, P(c)) for a, b, c in tor_rows(st, tor)]
    ms = mod.get("state")
    m_txt = dot(ms == "ready", ms or "checking") if ms != "loading" else ("● loading", P(Y))
    tps = mod.get("tps")
    gpu = mach.get("gpu_limit_mb")
    left = [*tor_part,
            ("Model", *m_txt), ("Speed", "-" if tps is None else f"{tps:.0f} tok/s", P(W))]
    ego = mach.get("ego")
    right = [("RAM", f"{mach['ram_used_gb']:.0f} / {mach['ram_total_gb']:.0f} GB" if mach else "-", P(W)),
             ("GPU", "-" if not mach else "default" if not gpu else f"{gpu / 1000:.1f} GB limit", P(W)),
             ("Disk", f"{mach['disk_free_gb']:.0f} GB free" if mach else "-", P(W))]
    if ego is not None:
        right.append(("ego", "● running" if ego else "○ not running", P(G) if ego else P(DIM)))
    box = P(BOX)
    top = 7
    put(win, top, 0, "┌ Status ───────────────────┬ Machine ───────────────────┐", box)
    for i in range(4):
        put(win, top + 1 + i, 0, "│", box); put(win, top + 1 + i, 28, "│", box); put(win, top + 1 + i, 57, "│", box)
        for x, rowset in ((2, left), (30, right)):
            if i < len(rowset):
                label, val, attr = rowset[i]
                put(win, top + 1 + i, x, f"{label:<7}", 0); put(win, top + 1 + i, x + 7, val, attr)
    put(win, top + 5, 0, "└───────────────────────────┴────────────────────────────┘", box)
    y = top + 7
    put(win, y, 0, "Projects", P(W) | curses.A_BOLD)
    x = 11
    if not st.projects:
        put(win, y, x, "No projects yet: press n to create one", P(Y))
    first = 0  # scroll so the selected name is always drawn
    while first < st.selected and x + sum(len(n) + 3 for n in st.projects[first:st.selected + 1]) + 1 > cols:
        first += 1
    for i, name in enumerate(st.projects[first:], first):
        if x + len(name) + 4 > cols:
            break
        sel = i == st.selected
        put(win, y, x, f" › {name} " if sel else f" {name} ", P(SEL) if sel else 0)
        x += len(name) + (5 if sel else 3)
    put(win, y + 1, 0, "Mode", P(W) | curses.A_BOLD)
    put(win, y + 1, 11, " Tor ", P(SEL) if st.tor else 0); put(win, y + 1, 16, "Open ", 0 if st.tor else P(SEL))
    put(win, y + 1, 24, "Perf", P(W) | curses.A_BOLD); put(win, y + 1, 30, "On" if st.perf else "Off", P(Y) if st.perf else P(DIM))
    key = P(SEL) | curses.A_BOLD if curses.has_colors() else curses.A_REVERSE | curses.A_BOLD
    if st.perf:  # P is one keypress; say what it does before Enter
        put(win, y + 4, 0, "Performance mode quits your other apps and stops background services.", P(Y))
    panel = key_panel(st)
    for px, py, k, text, dim in panel:
        put(win, y + 2 + py, px, f"{k:^3}", key | curses.A_DIM if dim else key)
        put(win, y + 2 + py, px + 4, text, P(DIM) if dim else 0)
    if snap["warn"]:
        put(win, y + 5, 0, snap["warn"][: cols - 1], P(Y))
    if msg:
        put(win, y + 6, 0, msg, P(DIM))
    win.refresh()


def reveal(path):
    """Open a folder in Finder (stubbed in tests)."""
    subprocess.run(["open", path], check=False, timeout=10)


def ask(win, prompt, hint="", err=""):
    """One-line input. Returns the text, or None on Esc."""
    win.timeout(-1)
    try:
        curses.curs_set(1)
    except curses.error:
        pass
    buf = ""
    while True:
        win.erase()
        put(win, 1, 1, prompt, P(W) | curses.A_BOLD)
        put(win, 2, 1, hint, P(DIM))
        put(win, 4, 1, "> " + buf[-70:])
        if err:
            put(win, 6, 1, err[:78], P(Y))
        put(win, 8, 1, "Enter to confirm · Esc to cancel", P(DIM))
        win.move(4, min(3 + len(buf), 77))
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
        elif isinstance(k, str) and k.isprintable():
            buf += k
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    win.timeout(250)
    return buf


def new_project(win, kit, existing):
    """Ask for a name and an optional folder, create the project. Returns its name, or None if cancelled."""
    err = ""
    while True:  # name
        name = ask(win, "New project name", "lower-case letters, digits and hyphens, like client-site", err)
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
        ask(win, "Could not create the project", problem[:78], "Press Esc")
        return None
    if problem:
        ask(win, "Project created, with a warning", problem[:78], "Press Esc to continue")
    copied, failed = 0, False
    if src:
        win.erase(); put(win, 1, 1, "Copying files, please wait..."); win.refresh()  # a big folder takes minutes
        try:
            copied = state.copy_into(src, proj, kit)
        except (ValueError, state.CopyError) as e:
            failed = True
            copied = getattr(e, "copied", 0)
            ask(win, f"Copied {copied} files, then failed" if copied else "Copying failed", str(e)[:78], "Press Esc")
    if not copied and not failed:
        reveal(proj)
    return name


def explainer(win):
    """Show the Tor explainer; True on Enter, False on q."""
    text = open(os.path.join(HERE, "tor_explainer.txt"), encoding="utf-8").read().splitlines()
    win.erase()
    for i, line in enumerate(text):
        put(win, i, 1, line, P(Y) | curses.A_BOLD if i in (0, 4) else 0)
    put(win, len(text) + 1, 1, "Enter to continue · q to go back", P(DIM))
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
    if curses.has_colors():
        curses.use_default_colors()
        grey = 8 if curses.COLORS >= 16 else 7
        for pid, fg, bg in ((G, 2, -1), (M, 5, -1), (Y, 3, -1), (DIM, grey, -1), (SEL, 15 if curses.COLORS >= 16 else 7, 4),
                            (BOX, grey, -1), (W, 15 if curses.COLORS >= 16 else 7, -1)):
            curses.init_pair(pid, fg, bg)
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
