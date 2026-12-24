"""Builder update check against the latest GitHub release, cached on disk."""

import json
import os
import re
import threading
import time
import urllib.request

from . import paths
from .paths import VERSION

REPO = os.environ.get("OTBR_UPDATE_REPO", "kdpuvvadi/otbr-builder")
ENABLED = os.environ.get("OTBR_UPDATE_CHECK", "1").lower() not in ("0", "false", "no", "off")
CACHE = paths.DATA / "builder_release.json"
TTL_S = 6 * 3600
VERSION_RE = re.compile(r"^v?(\d{4})\.(\d{2})\.(\d+)$")
_lock = threading.Lock()


@paths.on_configure
def _paths_changed():
    global CACHE
    CACHE = paths.DATA / "builder_release.json"


def parse(version):
    """'2026.12.1' or 'v2026.12.1' -> (2026, 12, 1); None for anything else (e.g. 'dev')."""
    m = VERSION_RE.match(version or "")
    return tuple(int(p) for p in m.groups()) if m else None


def _fetch():
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases/latest",
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "otbr-builder"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        r = json.loads(resp.read())
    return {"tag": r["tag_name"], "url": r["html_url"], "published": r.get("published_at"),
            "notes": (r.get("body") or "")[:4000]}


def status(force=False):
    if not ENABLED:
        return {"enabled": False, "current": VERSION, "update_available": False}
    with _lock:
        cached = json.loads(CACHE.read_text()) if CACHE.exists() else None
        error = None
        if force or not cached or time.time() - cached["checked"] >= TTL_S:
            try:
                cached = {"checked": time.time(), "release": _fetch()}
                CACHE.parent.mkdir(parents=True, exist_ok=True)
                CACHE.write_text(json.dumps(cached))
            except Exception as e:  # noqa: BLE001 - offline or rate limited: keep the last answer
                error = str(e)
    release = (cached or {}).get("release")
    latest = release["tag"].removeprefix("v") if release else None
    current, newest = parse(VERSION), parse(latest)
    return {
        "enabled": True,
        "current": VERSION,
        "latest": latest,
        "update_available": bool(current and newest and newest > current),
        "url": release and release["url"],
        "published": release and release["published"],
        "notes": release and release["notes"],
        "checked": cached and time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(cached["checked"])),
        "error": error,
    }
