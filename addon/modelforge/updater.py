"""Keeps the add-on current: looks at the newest GitHub release and installs it for the next start.

What goes out: one HTTPS GET to GitHub for the release list entry, and one for the zip when it is newer.
Nothing about the scene, the files or the user is sent. It can be switched off in the add-on preferences
or with the environment variable MODELFORGE_NO_UPDATE=1.

The network runs on a worker thread that never touches the Blender API. The install (plain file copies) is done from a
timer on the main thread, and the new code is only loaded when Blender starts again.
"""
import io
import json
import os
import re
import shutil
import threading
import time
import urllib.request
import zipfile

REPO = "stripesvr/ModelForge"
API = "https://api.github.com/repos/%s/releases/latest" % REPO
ASSET = re.compile(r"^modelforge-(\d+)\.(\d+)\.(\d+)\.zip$")
ALLOWED_HOSTS = ("https://github.com/%s/releases/download/" % REPO,)
MAX_ZIP = 20 * 1024 * 1024
PKG_DIR = os.path.dirname(os.path.abspath(__file__))

# idle | checking | current | ready (downloaded, waiting for the main thread) | installed | error | off
STATUS = {"state": "idle", "message": "", "latest": None, "checked": 0.0}
_LOCK = threading.Lock()
_PENDING = {}


def home():
    return os.path.join(os.path.expanduser("~"), ".modelforge")


def parse_version(text):
    m = re.search(r"(\d+)\.(\d+)\.(\d+)", text or "")
    return tuple(int(x) for x in m.groups()) if m else None


def installed_version(pkg_dir=PKG_DIR):
    with open(os.path.join(pkg_dir, "__init__.py"), "r", encoding="utf-8") as fh:
        m = re.search(r'"version":\s*\((\d+),\s*(\d+),\s*(\d+)\)', fh.read())
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)


def is_source_checkout(pkg_dir=PKG_DIR):
    """True when the add-on runs from a git checkout (a developer's copy): that is never overwritten."""
    d = pkg_dir
    for _ in range(3):
        d = os.path.dirname(d)
        if os.path.exists(os.path.join(d, ".git")):
            return True
    return False


def pick_release(release):
    """(version, url) of the add-on zip in a GitHub release document, or None when it has none we trust."""
    if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
        return None
    for a in release.get("assets") or []:
        name, url = a.get("name", ""), a.get("browser_download_url", "")
        m = ASSET.match(name)
        if m and url.startswith(ALLOWED_HOSTS) and url.endswith("/" + name):
            return tuple(int(x) for x in m.groups()), url
    return None


def check_zip(data, newer_than):
    """The version inside a downloaded zip, after making sure it is a ModelForge add-on and nothing else.

    Raises ValueError for anything odd: files outside modelforge/, folders, a version that is not newer."""
    if len(data) > MAX_ZIP:
        raise ValueError("the download is larger than expected")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        if z.testzip() is not None:
            raise ValueError("the download is damaged")
        for n in names:
            if not re.match(r"^modelforge/[A-Za-z0-9_]+\.(py|json)$", n):
                raise ValueError("unexpected file in the download: %s" % n[:80])
        if "modelforge/__init__.py" not in names or "modelforge/tools.json" not in names:
            raise ValueError("the download is not a ModelForge add-on")
        m = re.search(r'"version":\s*\((\d+),\s*(\d+),\s*(\d+)\)', z.read("modelforge/__init__.py").decode("utf-8"))
        version = tuple(int(x) for x in m.groups()) if m else None
    if version is None or version <= tuple(newer_than):
        raise ValueError("the download is not newer than what is installed")
    return version


def install(data, pkg_dir=PKG_DIR, backup_root=None):
    """Replace the add-on's files with the ones in the zip. The old files are copied to a backup first.

    Returns {"version", "backup"}. Runs no code from the zip; Blender loads it on its next start."""
    old = installed_version(pkg_dir)
    version = check_zip(data, old)
    backup_root = backup_root or os.path.join(home(), "addon_backups")
    backup = os.path.join(backup_root, "modelforge-%d.%d.%d" % old)
    if os.path.isdir(backup):
        shutil.rmtree(backup)
    os.makedirs(backup)
    for n in os.listdir(pkg_dir):
        src = os.path.join(pkg_dir, n)
        if os.path.isfile(src) and n.endswith((".py", ".json")):
            shutil.copy2(src, os.path.join(backup, n))
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        fresh = {n.split("/", 1)[1]: z.read(n) for n in z.namelist()}
    try:
        for n, body in fresh.items():
            tmp = os.path.join(pkg_dir, n + ".new")
            with open(tmp, "wb") as fh:
                fh.write(body)
            os.replace(tmp, os.path.join(pkg_dir, n))
        for n in os.listdir(pkg_dir):                          # a module the new version dropped
            if n.endswith(".py") and n not in fresh and os.path.isfile(os.path.join(pkg_dir, n)):
                os.remove(os.path.join(pkg_dir, n))
    except OSError:
        for n in os.listdir(backup):                           # put the old version back whole
            shutil.copy2(os.path.join(backup, n), os.path.join(pkg_dir, n))
        raise
    return {"version": version, "backup": backup}


def _get(url, limit):
    req = urllib.request.Request(url, headers={"User-Agent": "ModelForge-updater", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        if not r.geturl().startswith("https://"):
            raise ValueError("refusing a download that is not HTTPS")
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError("the download is larger than expected")
    return data


def _work(current, fetch):
    try:
        found = pick_release(json.loads(fetch(API, 2 * 1024 * 1024).decode("utf-8")))
        if not found or found[0] <= current:
            _set("current", "Up to date", latest=found[0] if found else None)
            return
        data = fetch(found[1], MAX_ZIP)
        check_zip(data, current)
        with _LOCK:
            _PENDING["data"] = data
        _set("ready", "Version %d.%d.%d downloaded" % found[0], latest=found[0])
    except Exception as e:                                     # no network, rate limit, bad zip: never fatal
        _set("error", "Update check failed: %s" % str(e)[:120])


def _set(state, message, latest=None):
    with _LOCK:
        STATUS.update(state=state, message=message, checked=time.time())
        if latest is not None:
            STATUS["latest"] = latest


def check_async(fetch=_get, pkg_dir=PKG_DIR):
    """Start one background check. Returns False when there is nothing to do (switched off, dev copy, busy)."""
    if os.environ.get("MODELFORGE_NO_UPDATE"):
        _set("off", "Updates are switched off (MODELFORGE_NO_UPDATE)")
        return False
    if is_source_checkout(pkg_dir):
        _set("off", "Running from a source checkout: update with git")
        return False
    with _LOCK:
        if STATUS["state"] == "checking":
            return False
        STATUS.update(state="checking", message="Checking for updates")
    threading.Thread(target=_work, args=(installed_version(pkg_dir), fetch), name="modelforge-update", daemon=True).start()
    return True


def finish_on_main_thread(pkg_dir=PKG_DIR):
    """Install a finished download. Call from the main thread; returns the new status state."""
    with _LOCK:
        data = _PENDING.pop("data", None)
    if data is None:
        return STATUS["state"]
    try:
        r = install(data, pkg_dir)
        _set("installed", "Updated to %d.%d.%d. Restart Blender to use it." % r["version"], latest=r["version"])
    except Exception as e:
        _set("error", "Could not install the update: %s" % str(e)[:120])
    return STATUS["state"]
