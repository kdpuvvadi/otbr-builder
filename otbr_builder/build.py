"""Build bookkeeping: one directory per build holding meta.json, logs and the firmware images.

Every function takes ``root``, the directory that holds one device's builds (``<root>/<build id>/...``), so the
dashboard and the command line can keep their builds in different places. Nothing here knows about the dashboard's
threads or locks.
"""

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

from . import config, paths
from .ota import key_sha256
from .paths import PACKAGE, SOURCES, VERSION

FIRMWARE_SCRIPT = PACKAGE / "firmware.py"
BUILD_ID_RE = re.compile(r"^\d{8}-\d{6}$")
OTA_IMAGE = "ota_with_rcp_image"
FLASH_PARTS_FILE = "flash_parts.json"
BUILD_LOG_FILE = "build.log"
PUSH_LOG_FILE = "push.log"
BUILD_KEY_FILE = "ota_token"
BUILD_INPUTS_FILE = "inputs.json"  # holds the Wi-Fi password; only present while the build runs


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


# ---------- build directories ----------

def valid_id(build_id):
    return bool(BUILD_ID_RE.match(build_id or ""))


def build_path(root, build_id):
    """Directory of one build, or None when the id is not a build id."""
    return Path(root) / build_id if valid_id(build_id) else None


def load_meta(root, build_id):
    """meta.json of a build, or None when there is no such build."""
    path = build_path(root, build_id)
    if path is None or not (path / "meta.json").exists():
        return None
    return json.loads((path / "meta.json").read_text())


def save_meta(root, meta):
    path = Path(root) / meta["id"] / "meta.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(meta, indent=2))
    tmp.replace(path)


def all_builds(root):
    """All builds, newest first."""
    metas = [json.loads(p.read_text()) for p in Path(root).glob("*/meta.json")]
    return sorted(metas, key=lambda m: m["id"], reverse=True)


def flash_parts(root, build_id):
    path = build_path(root, build_id)
    parts = path / FLASH_PARTS_FILE if path else None
    return json.loads(parts.read_text()) if parts and parts.exists() else []


def mark_deployed(root, build_id):
    """Remember that a build was installed on the router."""
    try:
        meta = load_meta(root, build_id)
        meta["deployed"] = now_iso()
        save_meta(root, meta)
    except Exception:  # noqa: BLE001 - bookkeeping only
        pass


def latest_deployed(builds):
    """The build most recently installed on the router (mark_deployed time), or None."""
    return max((b for b in builds if b.get("deployed")), key=lambda b: b["deployed"], default=None)


def prune_builds(root, protected=()):
    """Keep the newest build, the newest successful one, the one last installed and any being built.

    ``protected`` lists further build ids to keep (the ones being installed right now).
    """
    builds = all_builds(root)
    keep = {b["id"] for b in builds[:1]}
    keep |= {next((b["id"] for b in builds if b["status"] == "success"), None)}
    keep |= {(latest_deployed(builds) or {}).get("id")}
    keep |= {b["id"] for b in builds if b["status"] == "running"}
    keep |= set(protected)
    for meta in builds:
        if meta["id"] not in keep:
            shutil.rmtree(Path(root) / meta["id"], ignore_errors=True)


# ---------- what goes into a build ----------

def sources_digest():
    """Digest of everything in the package that goes into the firmware besides the device config."""
    h = hashlib.sha256(VERSION.encode())
    files = [FIRMWARE_SCRIPT, *sorted(p for p in SOURCES.rglob("*") if p.is_file() and p.name != "idf.yaml")]
    for path in files:
        h.update(str(path.relative_to(PACKAGE)).encode())
        h.update(path.read_bytes())
    return h.hexdigest()


def device_inputs(device, version=""):
    etbr_ref = (SOURCES / "esp-thread-br.ref").read_text().strip()
    return config.build_inputs(device, version, etbr_ref, sources_digest())


def reusable_build(root, device):
    """Latest successful build made from exactly this config and these sources, if its image is still there."""
    fingerprint = device_inputs(device)["fingerprint"]
    for meta in all_builds(root):
        if meta["status"] == "success":
            if meta.get("fingerprint") == fingerprint and (Path(root) / meta["id"] / OTA_IMAGE).exists():
                return meta
            return None
    return None


# ---------- building ----------

def prepare_build(root, device, mode, rebuild_rcp=False, clean=False):
    """Create the directory of a new build, with its inputs and a 'running' meta.json. Returns the meta."""
    stamp = datetime.now()
    while (Path(root) / stamp.strftime("%Y%m%d-%H%M%S")).exists():  # two builds within a second
        stamp += timedelta(seconds=1)
    build_id = stamp.strftime("%Y%m%d-%H%M%S")
    out = Path(root) / build_id
    out.mkdir(parents=True)
    version = f"{VERSION}-{device.idf_version}"
    inputs = device_inputs(device, version)
    for name, content in ((BUILD_INPUTS_FILE, json.dumps(inputs)), (BUILD_KEY_FILE, device.ota_key)):
        path = out / name
        path.touch(mode=0o600)
        path.write_text(content)
    (out / "build_inputs.json").write_text(json.dumps(config.redacted_inputs(inputs), indent=2))
    meta = {
        "id": build_id, "device": device.name, "version": version, "idf_version": device.idf_version,
        "board": device.board.id, "board_title": device.board.title, "host_chip": device.board.host_chip,
        "rcp_chip": device.board.rcp_chip, "wifi": device.wifi_ssid or "SoftAP setup",
        "key_sha256": key_sha256(device.ota_key), "fingerprint": inputs["fingerprint"],
        "rebuild_rcp": rebuild_rcp, "clean": clean,
        "mode": mode, "status": "running", "started": now_iso(),
    }
    save_meta(root, meta)
    return meta


def build_command(out, meta):
    """The command that builds the firmware (firmware.py), run as a child process."""
    command = [sys.executable, "-m", f"{__package__}.firmware", str(out / BUILD_INPUTS_FILE), str(out),
               "--sources", str(SOURCES), "--data", str(paths.DATA), "--idf-root", str(paths.IDF_ROOT)]
    if meta["rebuild_rcp"]:
        command.append("--rebuild-rcp")
    if meta["clean"]:
        command.append("--clean")
    return command


def build_env():
    """The child process finds this package even when it is not installed (running from a checkout)."""
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(p for p in (str(PACKAGE.parent), env.get("PYTHONPATH")) if p)
    env["PYTHONUNBUFFERED"] = "1"
    return env


def run_build(root, meta, command=None, on_line=None):
    """Run the build of a prepared meta to the end: output goes to build.log (and ``on_line``, one line at a time).

    Updates and saves the meta (success or failed, finished) and removes the files holding the OTA key and the
    Wi-Fi password. Returns the meta. ``command`` replaces the build script (for tests).
    """
    out = Path(root) / meta["id"]
    try:
        with open(out / BUILD_LOG_FILE, "wb") as log:
            header = f"== OTBR Builder {VERSION} (Python {platform.python_version()}, {platform.system()} " \
                     f"{platform.machine()})"
            log.write(header.encode() + b"\n")
            if on_line:
                on_line(header)
            proc = subprocess.Popen(command or build_command(out, meta), stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, env=build_env())
            for line in proc.stdout:
                log.write(line)
                log.flush()
                if on_line:
                    on_line(line.decode(errors="replace").rstrip("\r\n"))
            returncode = proc.wait()
        image = out / OTA_IMAGE
        if returncode == 0 and image.exists():
            meta.update(status="success", size=image.stat().st_size)
        else:
            meta.update(status="failed", error=f"build exited with {returncode}")
    except Exception as exc:  # noqa: BLE001 - surfaced in the UI
        meta.update(status="failed", error=str(exc))
    finally:
        (out / BUILD_KEY_FILE).unlink(missing_ok=True)
        (out / BUILD_INPUTS_FILE).unlink(missing_ok=True)
        meta["finished"] = now_iso()
        save_meta(root, meta)
    return meta
