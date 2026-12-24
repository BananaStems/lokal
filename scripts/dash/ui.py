"""Curses dashboard front end for scripts/start.sh. Usage: ui.py [kit-folder]. Stdlib only."""
import curses, locale, os, shlex, shutil, signal, subprocess, sys, termios, textwrap, threading, time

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
    for y, x, k, text, on in ((16, 3, "N", "New project", True), (16, 19, "O", "Output", have), (17, 3, "B", "Back up", True), (17, 19, "K", "ngrok", True),
                              (18, 3, "M", "Stop model", ms in ("ready", "loading")), (18, 19, "Q", "Quit", True)):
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
        put(w, 22, 3, f" [U] Update to {number(snap['updates'])} ", C(AMBER) | curses.A_BOLD)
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


def ask(win, title, text="", err="", typed=True, keys=(("ENTER", "Confirm"), ("ESC", "Cancel")), mask=False):
    """A question or notice (typed=False). mask: show * for what is typed. Returns the text, or None on Esc."""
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
            put(w, 6, 3, "> " + ("*" * len(buf) if mask else buf)[-70:], C(WHITE))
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


def ngrok_token(win, keys=(("ENTER", "Confirm"), ("ESC", "Cancel")), switching=False):
    """Ask for the ngrok token that projects get. True once one is saved; switching: the chat comes back then, without a notice."""
    err = "" if shutil.which("ngrok") else "ngrok is not on this Mac, so it stays off. In Terminal: brew install ngrok"
    text = ("A token is saved. Paste another to replace it, or type remove to delete it." if os.path.exists(state.NGROK_TOKEN)
            else "Use a token made only for Lokal (dashboard.ngrok.com):\nthe AI can read it. It is saved for every project.")
    while True:
        typed = ask(win, "ngrok token", text, err, keys=keys, mask=True)
        if not typed:
            return False
        try:
            state.save_ngrok_token(typed)
        except ValueError as e:
            err = str(e)
            continue
        except OSError as e:
            notice(win, "The ngrok token was not changed", str(e))
            return False
        saved = os.path.exists(state.NGROK_TOKEN)
        if not saved:
            notice(win, "ngrok token removed", "A project that is open now keeps it until you leave it.")
        elif not switching:
            notice(win, "ngrok token saved", "Projects get it the next time they open.")
        return saved


def page(win, lines, heads=(0,), yes=("ENTER", "Continue"), no=("Q", "Go back")):
    """A page to read, with the arrow keys when it is long; True on the yes key, False on Q or Esc."""
    top, end = 0, max(0, len(lines) - PAGE)
    curses.flushinp()  # a key pressed before the page was up is not an answer to it
    win.timeout(-1)
    try:
        while True:
            win.erase()
            w = centred(win)
            for i, line in enumerate(lines[top:top + PAGE]):
                put(w, i + 2, 2, line, C(HI) | curses.A_BOLD if i + top in heads else C(MID))
            y = min(len(lines), PAGE) + 4
            cap(w, y, 2, *yes); cap(w, y, 22, *no)
            if end:
                cap(w, y, 42, "↑↓", "read more")
            win.refresh()
            k = win.getch()
            if k in ((10, 13, curses.KEY_ENTER) if yes[0] == "ENTER" else (ord(yes[0]), ord(yes[0].lower()))):
                return True
            if k in (ord("q"), ord("Q"), 27):
                return False
            top = min(max(top + {curses.KEY_UP: -1, curses.KEY_DOWN: 1}.get(k, 0), 0), end)
    finally:
        win.timeout(250)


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


def apply_request(win, st, name, on):
    """Do what the sidebar asked for. The AI can ask too, so what exposes something needs Y here: a stray Enter does nothing."""
    if name == "ngrok":
        leave_off = ("ESC", "Leave ngrok off")
        if not on:
            st.ngrok = False
        elif os.path.exists(state.NGROK_TOKEN) and shutil.which("ngrok"):
            st.ngrok = page(win, ["Turn ngrok on?", "", "The AI gets your ngrok token. With it, it can put a program on this Mac on a",
                                  "public internet address, which anyone can open."], yes=("Y", "Turn ngrok on"), no=leave_off)
        else:
            saved = ngrok_token(win, (("ENTER", "Save and turn on"), leave_off), switching=True)
            st.ngrok = saved and bool(shutil.which("ngrok"))
        return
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


def session(win, kit, st, chat):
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
        argv, env = state.start_command(st, kit, chat)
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
    poller = Poller(st.history)
    poller.start()
    win.timeout(250)
    while True:
        draw(win, st, poller.snap)
        k, new = win.getch(), poller.snap["updates"]
        if new and not st.offered:
            action = "update"  # once by itself; a key pressed just now is dropped
        elif k == -1:
            continue
        else:
            action = st.handle_key(KEYS.get(k) or (chr(k) if 0 <= k < 256 else ""))
        if action == "quit":
            return
        if action == "update" and new:
            st.offered = True
            if offer_update(win, st, new):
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
        if action == "ngrok" and ngrok_token(win):
            st.ngrok = True
        if action == "output":
            show_output(kit, st.projects[st.selected])
        if action == "stop-model" and (poller.snap["model"] or {}).get("state") in ("ready", "loading"):
            if ask(win, "Stop the AI model?", "This frees its memory. Any open session stops answering.", typed=False,
                   keys=(("ENTER", "Stop it"), ("ESC", "Keep it running"))) is not None:
                wait(win, "Stopping the AI model...")
                subprocess.run([os.path.join(kit, "scripts", "start.sh"), "--stop-model"], stdin=subprocess.DEVNULL, capture_output=True)
        if action == "start":
            if st.tor and not st.explained:
                st.explained = explainer(win)
                if not st.explained:
                    continue
            if st.perf and not st.kept and not performance_page(win, kit, st):
                continue
            poller.paused = True
            chat = ""
            while asked := session(win, kit, st, chat):
                *wish, chat = asked
                apply_request(win, st, *wish)  # a no opens the chat again as it was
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
