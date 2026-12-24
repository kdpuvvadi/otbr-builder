"""One-time import from the single-router builder: /data/config.json and flat /data/builds/<id>."""

import json
import os
import re
import shutil
from urllib.parse import urlparse

from . import store
from . import paths

OLD_CONFIG = paths.DATA / "config.json"
OLD_ACTIVE_PUSH = paths.DATA / "active_push.json"
BUILDS = paths.DATA / "builds"
DEVICE = "otbr"
BUILD_ID_RE = re.compile(r"^\d{8}-\d{6}$")
KEY_PLACEHOLDER = "paste the OTA key the router runs with here"


@paths.on_configure
def _paths_changed():
    global OLD_CONFIG, OLD_ACTIVE_PUSH, BUILDS
    OLD_CONFIG = paths.DATA / "config.json"
    OLD_ACTIVE_PUSH = paths.DATA / "active_push.json"
    BUILDS = paths.DATA / "builds"


def run():
    """Returns log lines describing what was migrated (empty when nothing to do)."""
    out = []
    old_builds = [p for p in BUILDS.glob("*") if BUILD_ID_RE.match(p.name) and (p / "meta.json").exists()]
    if old_builds:
        dest = BUILDS / DEVICE
        dest.mkdir(parents=True, exist_ok=True)
        for path in old_builds:
            meta = json.loads((path / "meta.json").read_text())
            meta.update(device=DEVICE, board=meta.get("board", "esp-thread-br-v1.2"),
                        board_title=meta.get("board_title", "ESP Thread Border Router v1.2"),
                        host_chip=meta.get("host_chip", "esp32s3"), rcp_chip=meta.get("rcp_chip", "esp32h2"))
            (path / "meta.json").write_text(json.dumps(meta, indent=2))
            shutil.move(str(path), dest / path.name)
        out.append(f"moved {len(old_builds)} builds under device '{DEVICE}'")
    OLD_ACTIVE_PUSH.unlink(missing_ok=True)

    if store.device_names() or not OLD_CONFIG.exists():
        return out
    old = json.loads(OLD_CONFIG.read_text())
    address = ""
    if old.get("otbr_url"):
        parsed = urlparse(old["otbr_url"])
        address = parsed.hostname + (f":{parsed.port}" if parsed.port and parsed.port != 8081 else "")
    wifi = old.get("wifi") or {"ssid": os.environ.get("WIFI_SSID", ""), "password": os.environ.get("WIFI_PASSWORD", "")}
    secrets = store.secrets()
    updates = {}
    lines = ["# Imported from the previous builder's settings.", "otbr:", f"  name: {DEVICE}"]
    if address:
        lines.append(f"  address: {address}")
    lines += ["board: esp-thread-br-v1.2", "esp_idf:", "  version: recommended", "  sdkconfig: {}",
              "  rcp_sdkconfig: {}"]
    if wifi.get("ssid"):
        updates["otbr_wifi_ssid"] = wifi["ssid"]
        lines += ["wifi:", "  ssid: !secret otbr_wifi_ssid"]
        if wifi.get("password"):
            updates["otbr_wifi_password"] = wifi["password"]
            lines.append("  password: !secret otbr_wifi_password")
    if "otbr_ota_key" not in secrets:
        updates["otbr_ota_key"] = KEY_PLACEHOLDER
    lines += ["ota:", "  key: !secret otbr_ota_key", "  mark_valid_after: 60s", "thread:", "  auto_start: true"]
    store.update_secrets(updates)
    store.write_device(DEVICE, "\n".join(lines) + "\n")
    OLD_CONFIG.rename(OLD_CONFIG.with_suffix(".json.migrated"))
    out.append(f"created /config/{DEVICE}.yaml from config.json; set otbr_ota_key in secrets.yaml")
    return out
