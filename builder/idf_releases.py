"""Known ESP-IDF release tags: GitHub releases cached on disk, installed trees as offline fallback."""

import json
import re
import threading
import time
import urllib.request

from . import chips as chip_db
from . import paths

CACHE = paths.DATA / "idf_releases.json"
IDF_ROOT = paths.IDF_ROOT
TTL_S = 6 * 3600
API = "https://api.github.com/repos/espressif/esp-idf/releases?per_page=100"
TAG_RE = re.compile(r"^v\d+\.\d+(\.\d+)?$")
_lock = threading.Lock()


@paths.on_configure
def _paths_changed():
    global CACHE, IDF_ROOT
    CACHE = paths.DATA / "idf_releases.json"
    IDF_ROOT = paths.IDF_ROOT


def installed():
    tags = (p.name.removeprefix("esp-idf-") for p in IDF_ROOT.glob("esp-idf-v*") if (p / ".otbr-installed").exists())
    return sorted((t for t in tags if TAG_RE.match(t)), key=chip_db.parse_version, reverse=True)


def _fetch():
    req = urllib.request.Request(API, headers={"Accept": "application/vnd.github+json", "User-Agent": "otbr-builder"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        data = json.loads(resp.read())
    return [r["tag_name"] for r in data if not r.get("draft") and not r.get("prerelease")
            and TAG_RE.match(r["tag_name"])]


def releases():
    """Sorted newest first; None when nothing is known (offline and no cache)."""
    with _lock:
        cached = json.loads(CACHE.read_text()) if CACHE.exists() else None
        if cached and time.time() - cached["fetched"] < TTL_S:
            tags = cached["tags"]
        else:
            try:
                tags = _fetch()
                CACHE.parent.mkdir(parents=True, exist_ok=True)
                CACHE.write_text(json.dumps({"fetched": time.time(), "tags": tags}))
            except Exception:  # noqa: BLE001 - offline: fall back to stale cache / installed trees
                tags = cached["tags"] if cached else None
    known = set(tags or []) | set(installed())
    if not known:
        return None
    return sorted(known, key=chip_db.parse_version, reverse=True)


def supported(chip_ids=()):
    """Release choices for configs: at least the firmware minimum and every chip's minimum."""
    info = chip_db.idf_info()
    floor = chip_db.parse_version(info["minimum"])
    for chip_id in chip_ids:
        need = info["chips"].get(chip_id)
        if need:
            floor = max(floor, chip_db.parse_version(need))
    tags = releases() or [info["recommended"]]
    return [t for t in tags if chip_db.parse_version(t) >= floor]
