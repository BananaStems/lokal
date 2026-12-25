"""Status probes for the dashboard. Stdlib only. Every probe returns within about 2 s (updates: 5 s) and never raises."""
import ipaddress, os, plistlib, re, shutil, subprocess, urllib.error, urllib.parse, urllib.request
from dash import state

KIT = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", ".."))
EGO_APP = "/Applications/ego lite.app"
PROXY_SETTINGS = "/Library/Preferences/SystemConfiguration/preferences.plist"  # every user may read it
BASE = "http://127.0.0.1:8080"
CHANGELOG = "https://raw.githubusercontent.com/BananaStems/lokal/stable/CHANGELOG.md"  # the repo and branch install.sh uses
# Per-call timeouts; each probe's calls sum to at most 1.8 s so the 2 s budget holds.
T_TOR, T_LOCAL, T_VER, T_FETCH = 0.9, 0.35, 0.9, 0.9


def _out(cmd, timeout, merge=False):
    """Return (returncode, stdout[+stderr]), or (None, "") on timeout or missing binary."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or "") + ((r.stderr or "") if merge else "")
    except Exception:
        return None, ""


def fetch(url):
    """Body of url (also for HTTP errors such as 503), or None when unreachable."""
    try:
        with urllib.request.urlopen(url, timeout=T_FETCH) as r:
            return r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        try:
            return e.read().decode("utf-8", "replace")
        except Exception:
            return ""
    except Exception:
        return None


def tor():
    tc = os.path.join(KIT, "scripts", "tor-check")
    code, text = _out([tc, "status"], T_TOR, merge=True)
    if code is None or (code != 0 and "unreachable" in text):
        return {"state": "off"}
    if code != 0:
        return {"state": "starting"}
    # Bootstrapped with no usable circuit is still "starting" (seen live).
    return {"state": "connected" if _out([tc, "exit"], T_TOR)[0] == 0 else "starting"}


def model():
    # Ours only, as in start.sh: another program may hold the port. One that hangs shows as loading, so M can stop it.
    if _out(["pgrep", "-f", "^([^ ]*/)?llama-server .*--alias qwen4-heretic"], T_LOCAL)[0] != 0:
        return {"state": "off", "tps": None}
    health = fetch(BASE + "/health") or ""
    if '"ok"' not in health.replace(" ", ""):
        return {"state": "loading", "tps": None}
    m = re.search(r"^llamacpp:predicted_tokens_seconds\s+([0-9.eE+-]+)", fetch(BASE + "/metrics") or "", re.M)
    try:
        tps = float(m.group(1)) if m else None
    except ValueError:
        tps = None
    return {"state": "ready", "tps": tps}


def machine():
    _, vm = _out(["vm_stat"], T_LOCAL)
    size = re.search(r"page size of (\d+)", vm)
    page = int(size.group(1)) if size else 16384
    pages = lambda k: int((re.search(k + r":\s+(\d+)", vm) or [0, 0])[1])
    used = (pages("Pages active") + pages("Pages wired down") + pages("Pages occupied by compressor")) * page
    _, mem = _out(["sysctl", "-n", "hw.memsize"], T_LOCAL)
    _, gpu = _out(["sysctl", "-n", "iogpu.wired_limit_mb"], T_LOCAL)
    try:
        disk = shutil.disk_usage(KIT).free / 1e9
    except OSError:
        disk = 0.0
    ego = None
    if os.path.isdir(EGO_APP):
        code, _ = _out(["pgrep", "-f", "^" + EGO_APP + "/Contents/MacOS/ego lite"], T_LOCAL)
        ego = code == 0
    gb = lambda n: round(n / 2**30, 1)  # memory the way macOS counts it: a 36 GB Mac says 36
    return {"ram_used_gb": gb(used), "ram_total_gb": gb(int(mem) if mem.strip().isdigit() else 0),
            "gpu_limit_mb": int(gpu.strip() or 0) if gpu.strip().isdigit() else 0,
            "disk_free_gb": round(disk, 1), "ego": ego}


def updates(mine):
    """The public versions newer than mine[0], newest first; [] also when GitHub cannot be reached.
    curl, since a python.org Python has no certificates and would fail here in silence."""
    if not mine:
        return []
    code, text = _out(["curl", "-fsS", "--max-time", "5", CHANGELOG], 6)
    return [v for v in state.versions(text) if v[0] > mine[0][0]] if code == 0 else []


def _here(host):
    """Is this address this Mac itself?"""
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return host.lower().rstrip(".") == "localhost"
    return ip.is_loopback or ip.is_unspecified  # a connection to 0.0.0.0 ends here too


def local_proxies():
    """The proxies of the location in use that point at this Mac, as (network service, kind, address).
    kind is what goes into networksetup -set<kind>proxystate."""
    found = []
    try:
        with open(PROXY_SETTINGS, "rb") as f:
            prefs = plistlib.load(f)
        for sid in prefs["Sets"][prefs["CurrentSet"].rsplit("/", 1)[-1]]["Network"]["Service"]:
            service = prefs["NetworkServices"][sid]
            p = service.get("Proxies", {})
            for kind, key in (("web", "HTTP"), ("secureweb", "HTTPS"), ("socksfirewall", "SOCKS")):
                host = str(p.get(key + "Proxy", ""))
                if p.get(key + "Enable") and _here(host):
                    found.append((service["UserDefinedName"], kind, f"{host}:{p.get(key + 'Port', 0)}"))
            if p.get("ProxyAutoConfigEnable"):
                url = str(p.get("ProxyAutoConfigURLString", ""))
                try:
                    at = urllib.parse.urlsplit(url)
                    if at.scheme != "file" and _here(at.hostname or ""):
                        found.append((service["UserDefinedName"], "auto", url))
                except ValueError:  # a malformed address: skip it alone
                    pass
    except Exception:  # no file, or not laid out as macOS does it
        return []
    return found


def proxies_off(found):
    """Turn these off; False when one is still on, as for an account without admin rights."""
    for service, kind, _ in found:
        _out(["networksetup", f"-set{kind}proxystate", service, "off"], 5)
    return not set(found) & set(local_proxies())


def version_warning():
    try:
        with open(os.path.join(KIT, "scripts", "tested-versions")) as f:
            tested = {l.split()[0]: l.split()[1:] for l in f if l.split()}
    except (OSError, ValueError):
        return None
    # opencode prints "opencode v2.5.1"; llama.cpp comes from Homebrew ("llama.cpp 1.1.1", or only the build number as in "llama.cpp 13710").
    ver = lambda t: (re.search(r"\d+(?:\.\d+)+|\d{4,}", t) or [""])[0]
    _, oc = _out(["opencode", "--version"], T_VER)
    _, ll = _out(["brew", "list", "--versions", "llama.cpp"], T_VER)
    got = {"opencode": ver(oc), "llama.cpp": ver(ll)}
    for tool, name in (("opencode", "OpenCode"), ("llama.cpp", "llama.cpp")):
        if got[tool] and tested.get(tool) and got[tool] not in tested[tool]:
            return f"{name} {got[tool]} was not tested with Lokal. Run: bash tests/sandbox.test.sh"
    return None
