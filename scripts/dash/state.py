"""Dashboard state and hand-off. Stdlib only, no curses, so it is unit-testable."""
import os, re, shutil, stat, subprocess

KIT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
BACKUP_NOTE = os.path.expanduser("~/Library/Application Support/Lokal/backup-folder")
NGROK_TOKEN = os.path.join(os.path.dirname(BACKUP_NOTE), "ngrok-token")  # agent.sh reads it; the sandbox hides it from the agent
OWN = {"brain", "output", ".sessions"}  # the project's own folders: a source never merges into them


def valid_project_name(name, existing):
    """Error text, or None when the name is fine."""
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name) or len(name) > 40:
        return "Use lower-case letters, digits and single hyphens (max 40), like client-site"
    if name == "kit" or name in [e.lower() for e in existing]:  # APFS ignores case
        return f"{name} is already taken"
    return None


def _same(a, b):
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def _chain(path):
    """path and every ancestor of it."""
    while True:
        yield path
        parent = os.path.dirname(path)
        if parent == path:
            return
        path = parent


def check_source(src, kit=KIT):
    """Resolved source path, or ValueError saying why it cannot be copied in."""
    s = os.path.realpath(src)
    if not os.path.isdir(s):
        raise ValueError(f"{src} is not a folder")
    # samefile, not string compare: APFS ignores case, so .../KIT is the kit too
    if any(_same(x, kit) for x in _chain(s)) or any(_same(x, s) for x in _chain(os.path.realpath(kit))):
        raise ValueError("That folder is, or holds, the Lokal kit. Pick another folder")
    return s


class CopyError(Exception):
    def __init__(self, copied, reason):
        super().__init__(reason)
        self.copied = copied


def copy_into(src, dst, kit=KIT):
    """Copy files from src into dst; returns the file count. Skips symlinks, .git (any case) and top-level brain/output/.sessions.
    ValueError: refused source. CopyError: failed part way, .copied says how many files made it."""
    s, n = check_source(src, kit), [0]
    root = os.path.realpath(os.path.join(kit, "projects"))
    if os.path.islink(dst) or not os.path.realpath(dst).startswith(root + os.sep):
        raise ValueError("The project folder is not inside the kit's projects folder")

    def ignore(d, names):
        return [x for x in names if os.path.islink(os.path.join(d, x)) or x.lower() == ".git"
                or (d == s and x.lower() in OWN)]

    def cp(a, b):
        shutil.copy2(a, b); n[0] += 1

    try:
        shutil.copytree(s, dst, ignore=ignore, copy_function=cp, dirs_exist_ok=True)
    except (shutil.Error, OSError) as e:
        raise CopyError(n[0], str(e))
    return n[0]


def last_backup_folder():
    """The folder chosen last time, or "". Kept outside the kit, where the agent cannot change it."""
    try:
        with open(BACKUP_NOTE, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def save_ngrok_token(typed):
    """Save the token, or delete it for "remove". Takes ngrok's own `ngrok config add-authtoken <token>` line too. The error never repeats what was typed."""
    token = (typed.split() or [""])[-1]
    if token == "remove":
        if os.path.exists(NGROK_TOKEN):
            os.unlink(NGROK_TOKEN)
        return
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,}", token):
        raise ValueError("That is not an ngrok token. Copy it again from dashboard.ngrok.com")
    os.makedirs(os.path.dirname(NGROK_TOKEN), exist_ok=True)
    new = NGROK_TOKEN + ".new"
    if os.path.lexists(new):
        os.unlink(new)  # left by a crash; an existing file would keep its own mode
    try:
        with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(token + "\n")
        os.replace(new, NGROK_TOKEN)
    except OSError:
        if os.path.lexists(new):
            os.unlink(new)
        raise


def back_up(folder, kit=KIT):
    """Copy every project and brain to <folder>/Lokal backup, new and changed files only. Returns that path.
    Files deleted here stay in the backup. Left out: .sessions (chats, browser, Python packages), the model and links.
    ValueError: refused folder. OSError: the copy failed, or part of it."""
    dst = os.path.join(check_source(folder, kit), "Lokal backup")
    if os.path.islink(dst):
        raise ValueError(f"{dst} is a link. Pick another folder")
    os.makedirs(dst, exist_ok=True)

    def rsync(src, to, *flags):  # -rt, not -a: no links, which an agent may have planted, and no owners, which a USB stick cannot keep
        r = subprocess.run(["/usr/bin/rsync", "-rt", *flags, src, to], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace")
        if r.returncode not in (0, 24):  # 24: a file went away while copying
            raise OSError((r.stderr.strip().splitlines() or [f"rsync exit {r.returncode}"])[-1])

    for name in ("projects", "brain"):
        if os.path.isdir(os.path.join(kit, name)):
            rsync(os.path.join(kit, name), dst, "--exclude=/projects/*/.sessions", "--exclude=/projects/*/brain/.git", "--exclude=/brain/.git")
    # A brain's history must match exactly: an old branch file left behind would hide the newer commits.
    for brain in ["brain"] + [f"projects/{p}/brain" for p in list_projects(kit)]:
        if os.path.isfile(os.path.join(kit, brain, ".git", "HEAD")) and not os.path.islink(os.path.join(kit, brain)):
            rsync(os.path.join(kit, brain, ".git"), os.path.join(dst, brain), "--delete")
    os.makedirs(os.path.dirname(BACKUP_NOTE), exist_ok=True)
    with open(BACKUP_NOTE, "w", encoding="utf-8") as f:
        f.write(os.path.dirname(dst))
    return dst


def list_projects(kit):
    """Project folder names only (sorted, no dot-folders). Never looks inside them."""
    try:
        return sorted(e.name for e in os.scandir(os.path.join(kit, "projects"))
                      if e.is_dir(follow_symlinks=False) and not e.name.startswith("."))
    except OSError:
        return []


def versions(text):
    """CHANGELOG.md as [(number, title, notes)], in file order: newest first. The number is a tuple, so 1.10 is newer than 1.9."""
    found = []
    for line in text.splitlines():
        m = re.match(r"## ((\d+(?:\.\d+)*).*)", line)
        if m:
            found.append((tuple(int(n) for n in m[2].split(".")), m[1].strip(), []))
        elif found and line.strip():
            found[-1][2].append(line.strip())
    return found


def history(kit):
    """This copy's versions; the first one is the version it is."""
    try:
        with open(os.path.join(kit, "CHANGELOG.md"), encoding="utf-8") as f:
            return versions(f.read())
    except OSError:
        return []


def take_request(kit, name):
    """What the sidebar asked for as (switch, on, chat), or None. Always deletes the file.
    The AI can write it too, so anything but the one exact form is dropped, and no link is followed or pipe waited for."""
    try:
        folder = os.open(os.path.join(kit, "projects", name, ".sessions"), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        return None
    text = ""
    try:
        try:
            f = os.open("switch", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
            try:
                if stat.S_ISREG(os.fstat(f).st_mode):
                    text = os.read(f, 100).decode("ascii")  # the longest request has 94
            finally:
                os.close(f)
        finally:
            os.unlink("switch", dir_fd=folder)
    except (OSError, UnicodeDecodeError):
        return None
    finally:
        os.close(folder)
    m = re.fullmatch(r"(tor|ngrok) (on|off) (new|ses_[A-Za-z0-9]{1,80})", text)
    return (m[1], m[2] == "on", m[3]) if m else None


class State:
    def __init__(self, projects, tor=False, perf=False):
        self.projects, self.tor, self.perf, self.selected = list(projects), tor, perf, 0
        # For the whole run of Lokal: performance mode is set up; Low Power Mode as it was before that ("<AC> <battery>");
        # Tor has been explained; the window has been asked to grow.
        self.kept, self.lpm, self.explained, self.widened = False, None, False, False
        self.history, self.offered = [], False  # the versions up to this one; the update has been offered
        # Also for the whole run: projects get the ngrok token; the chat list ("open" or "tor") a project keeps after a Tor switch in a chat.
        self.ngrok, self.lists = True, {}

    def handle_key(self, key):
        last = max(len(self.projects) - 1, 0)
        if len(key) == 1:
            key = key.lower()  # Shift or Caps Lock must not disable a letter key
        if key in ("KEY_RIGHT", "KEY_DOWN"):
            self.selected = min(self.selected + 1, last)
        elif key in ("KEY_LEFT", "KEY_UP"):
            self.selected = max(self.selected - 1, 0)
        elif key == "t":
            self.tor = not self.tor
            self.lists.clear()  # back to the list of the mode chosen
        elif key == "p":
            self.perf = not self.perf
        elif key in ("\n", "\r", "KEY_ENTER"):
            return "start" if self.projects else "new"  # nothing to start on a fresh install
        elif key == "q":
            return "quit"
        elif key == "n":
            return "new"
        elif key == "m":
            return "stop-model"
        elif key == "b":
            return "back-up"
        elif key == "u":
            return "update"
        elif key == "k":
            return "ngrok"
        elif key == "v":
            return "history"
        elif key == "o" and self.projects:
            return "output"
        return None


def start_command(s, kit, chat=""):
    """argv and env overrides for scripts/start.sh. chat: "" for the last one, "new" for the start screen, or a chat's id."""
    if not s.projects:
        raise ValueError("no project to start")
    name = s.projects[s.selected]
    argv = [os.path.join(kit, "scripts", "start.sh"), "projects/" + name]
    perf = ("kept" if s.kept else "y") if s.perf else "n"
    return argv, {"START_TOR": "y" if s.tor else "n", "START_PERF": perf, "LOKAL_UI": "1",
                  "LOKAL_SWITCH": os.path.join(kit, "projects", name, ".sessions", "switch"), "LOKAL_CHAT": chat,
                  "LOKAL_LIST": s.lists.get(name, ""), "LOKAL_NGROK": "on" if s.ngrok else "off"}


def fits(cols, rows):
    return cols >= 80 and rows >= 24
