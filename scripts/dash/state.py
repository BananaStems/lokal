"""Dashboard state and hand-off. Stdlib only, no curses, so it is unit-testable."""
import os, re, shutil

KIT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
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


def list_projects(kit):
    """Project folder names only (sorted, no dot-folders). Never looks inside them."""
    try:
        return sorted(e.name for e in os.scandir(os.path.join(kit, "projects"))
                      if e.is_dir(follow_symlinks=False) and not e.name.startswith("."))
    except OSError:
        return []


class State:
    def __init__(self, projects, tor=False, perf=False):
        self.projects, self.tor, self.perf, self.selected = list(projects), tor, perf, 0

    def handle_key(self, key):
        last = max(len(self.projects) - 1, 0)
        if len(key) == 1:
            key = key.lower()  # Shift or Caps Lock must not disable T, N, P, Q, M
        if key in ("KEY_RIGHT", "KEY_DOWN"):
            self.selected = min(self.selected + 1, last)
        elif key in ("KEY_LEFT", "KEY_UP"):
            self.selected = max(self.selected - 1, 0)
        elif key == "t":
            self.tor = not self.tor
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
        return None


def start_command(s, kit):
    """argv and env overrides for scripts/start.sh."""
    if not s.projects:
        raise ValueError("no project to start")
    argv = [os.path.join(kit, "scripts", "start.sh"), "projects/" + s.projects[s.selected]]
    return argv, {"START_TOR": "y" if s.tor else "n", "START_PERF": "y" if s.perf else "n"}


def fits(cols, rows):
    return cols >= 80 and rows >= 24
