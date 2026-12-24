"""ESPHome-style dashboard: devices are YAML files in /config; build, install (OTA / USB / download) and monitor them."""

import hashlib
import http.client
import json
import os
import re
import secrets as pysecrets
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from flask import Flask, Response, abort, jsonify, request, send_from_directory
from waitress import serve

from . import boards as board_presets
from . import chips as chip_db
from . import config, idf_releases, migrate, store, updates, wizard
from .paths import DATA, PACKAGE, REPO, VERSION

BUILDS = DATA / "builds"
ACTIVE_PUSH_FILE = DATA / "active_pushes.json"
DEFAULT_OTA_PORT = 8081
MESHCOP_SERVICE = "_meshcop._udp.local."
MDNS_HOSTNAME = "esp-ot-br.local."
PUBLIC_URL = os.environ.get("PUBLIC_URL", "").rstrip("/")
BUILD_SH = os.environ.get("OTBR_BUILD_SH", str(PACKAGE / "build.sh"))
POLL_INTERVAL_S = 3
MAX_EVENTS = 50
PUSH_TIMEOUT_S = 15 * 60
UPLOAD_TIMEOUT_S = 90
BUILD_ID_RE = re.compile(r"^\d{8}-\d{6}$")
KEY_RE = re.compile(r"^[A-Za-z0-9_-]{32,128}$")
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
OTA_IMAGE = "ota_with_rcp_image"
STATIC_FILES = {OTA_IMAGE, "sdkconfig", "build.log", "build_inputs.json"}
FLASH_PARTS_FILE = "flash_parts.json"
BUILD_KEY_FILE = "ota_token"
BUILD_INPUTS_FILE = "inputs.json"  # holds the Wi-Fi password; only present while the build runs
PUSH_LOG_FILE = "push.log"
CHIP_FAMILY = {"esp32s3": "ESP32-S3"}

app = Flask(__name__, static_folder="static", static_url_path="/static")
build_lock = threading.Lock()
state_lock = threading.Lock()
# Per device: {"url", "status", "error", "checked", "events"}; guarded by state_lock.
routers = {}
# Per device: the push being followed in its push.log; guarded by state_lock.
active_pushes = {}
router_log_requests = []  # (device, build_id)
current_build = {}  # {"device", "id"} while a build runs


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def key_sha256(key):
    return hashlib.sha256(key.encode()).hexdigest()


def normalize_url(address):
    """'10.20.30.170', 'host:port' or 'http://host:port' -> 'http://host:port' ('' if blank)."""
    value = (address or "").strip().rstrip("/")
    if not value:
        return ""
    parsed = urlparse(value if "://" in value else f"http://{value}")
    if parsed.scheme != "http" or not parsed.hostname or parsed.path:
        raise ValueError("expected an IP address or hostname, optionally with :port")
    host = f"[{parsed.hostname}]" if ":" in parsed.hostname else parsed.hostname
    return f"http://{host}:{parsed.port or DEFAULT_OTA_PORT}"


# ---------- devices ----------

_device_cache = {}


def load_device(name, text=None, releases=None):
    """(text, device or None, issues) for the saved config (or the given text)."""
    if text is None:
        text = store.read_device(name)
        if text is None:
            abort(404)
    try:
        secret_values = store.secrets()
    except config.ConfigError as exc:
        return text, None, exc.issues
    device, issues = config.validate(text, secret_values, releases)
    if device and device.name != name:
        issues.append({"level": "error", "path": "otbr.name", "line": 2, "col": 1,
                       "message": f"otbr.name '{device.name}' must match the file name '{name}'"})
        device = None
    return text, device, issues


def cached_device(name):
    """Device for the poller, re-validated only when the config or secrets change."""
    path = store.device_path(name)
    try:
        stamp = (path.stat().st_mtime, store.secrets_path().stat().st_mtime if store.secrets_path().exists() else 0)
    except FileNotFoundError:
        return None
    hit = _device_cache.get(name)
    if hit and hit[0] == stamp:
        return hit[1]
    try:
        _, device, _ = load_device(name)
    except Exception:  # noqa: BLE001 - a broken config just means no polling
        device = None
    _device_cache[name] = (stamp, device)
    return device


def router(name):
    """Router state for a device (caller holds state_lock)."""
    return routers.setdefault(name, {"url": "", "status": None, "error": None, "checked": None, "last_ok": None, "events": []})


def add_event(name, text):
    events = router(name)["events"]
    events.insert(0, {"time": now_iso(), "text": text})
    del events[MAX_EVENTS:]


# ---------- builds ----------

def device_builds_dir(name):
    store.device_path(name)  # validates the name
    return BUILDS / name


def build_dir(name, build_id):
    if not BUILD_ID_RE.match(build_id or ""):
        abort(404)
    return device_builds_dir(name) / build_id


def load_meta(name, build_id):
    path = build_dir(name, build_id) / "meta.json"
    if not path.exists():
        abort(404)
    return json.loads(path.read_text())


def save_meta(meta):
    path = BUILDS / meta["device"] / meta["id"] / "meta.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(meta, indent=2))
    tmp.replace(path)


def all_builds(name):
    metas = [json.loads(p.read_text()) for p in device_builds_dir(name).glob("*/meta.json")]
    return sorted(metas, key=lambda m: m["id"], reverse=True)


def flash_parts(name, build_id):
    path = build_dir(name, build_id) / FLASH_PARTS_FILE
    return json.loads(path.read_text()) if path.exists() else []


def build_json(meta):
    out = build_dir(meta["device"], meta["id"])
    return {**meta, "has_flash_parts": (out / FLASH_PARTS_FILE).exists(),
            "has_push_log": (out / PUSH_LOG_FILE).exists()}


def sources_digest():
    """Digest of everything in the repo that goes into the firmware besides the device config."""
    h = hashlib.sha256(VERSION.encode())
    paths = [REPO / "firmware" / "esp-thread-br.ref", REPO / "firmware" / "esp-thread-br.patch", Path(BUILD_SH)]
    paths += sorted(p for p in (REPO / "components").rglob("*") if p.is_file())
    for path in paths:
        h.update(str(path.relative_to(REPO) if path.is_relative_to(REPO) else path.name).encode())
        h.update(path.read_bytes())
    return h.hexdigest()


def device_inputs(device, version=""):
    etbr_ref = (REPO / "firmware" / "esp-thread-br.ref").read_text().strip()
    return config.build_inputs(device, version, etbr_ref, sources_digest())


def reusable_build(device):
    """Latest successful build made from exactly this config and these sources, if its image is still there."""
    fingerprint = device_inputs(device)["fingerprint"]
    for meta in all_builds(device.name):
        if meta["status"] == "success":
            if meta.get("fingerprint") == fingerprint and (build_dir(device.name, meta["id"]) / OTA_IMAGE).exists():
                return meta
            return None
    return None


def latest_deployed(builds):
    """The build most recently installed on the router (mark_deployed time), or None."""
    return max((b for b in builds if b.get("deployed")), key=lambda b: b["deployed"], default=None)


def prune_builds(name):
    """Keep the newest build, the newest successful one and the one last installed (plus any being built or pushed)."""
    builds = all_builds(name)
    keep = {b["id"] for b in builds[:1]}
    keep |= {next((b["id"] for b in builds if b["status"] == "success"), None)}
    keep |= {(latest_deployed(builds) or {}).get("id")}
    keep |= {b["id"] for b in builds if b["status"] == "running"}
    with state_lock:
        keep |= {p["build_id"] for p in active_pushes.values() if p.get("device") == name}
    for meta in builds:
        if meta["id"] not in keep:
            shutil.rmtree(build_dir(name, meta["id"]), ignore_errors=True)


def start_build(device, mode, rebuild_rcp=False, clean=False, push_key=None):
    """Start a build thread for the device; mode 'ota' pushes the image when the build succeeds."""
    if not build_lock.acquire(blocking=False):
        raise RuntimeError("a build is already running")
    try:
        build_id = datetime.now().strftime("%Y%m%d-%H%M%S")
        out = device_builds_dir(device.name) / build_id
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
        save_meta(meta)
        current_build.update(device=device.name, id=build_id)
    except Exception:
        build_lock.release()
        raise
    threading.Thread(target=run_build, args=(meta, mode, push_key), daemon=True).start()
    return meta


def run_build(meta, mode, push_key):
    out = BUILDS / meta["device"] / meta["id"]
    try:
        with open(out / "build.log", "wb") as log:
            proc = subprocess.run(
                [BUILD_SH, str(out / BUILD_INPUTS_FILE), str(out), "1" if meta["rebuild_rcp"] else "0",
                 "1" if meta["clean"] else "0"], stdout=log, stderr=subprocess.STDOUT, check=False)
        image = out / OTA_IMAGE
        if proc.returncode == 0 and image.exists():
            meta.update(status="success", size=image.stat().st_size)
        else:
            meta.update(status="failed", error=f"build.sh exited with {proc.returncode}")
    except Exception as exc:  # noqa: BLE001 - surfaced in the UI
        meta.update(status="failed", error=str(exc))
    finally:
        (out / BUILD_KEY_FILE).unlink(missing_ok=True)
        (out / BUILD_INPUTS_FILE).unlink(missing_ok=True)
        meta["finished"] = now_iso()
        save_meta(meta)
        current_build.clear()
        build_lock.release()
    try:
        prune_builds(meta["device"])
    except Exception as exc:  # noqa: BLE001 - housekeeping only
        print(f"prune {meta['device']}: {exc}", flush=True)
    if meta["status"] == "success" and mode == "ota":
        try:
            _, device, _ = load_device(meta["device"])
            if device is None:
                raise ValueError("config no longer valid")
            start_push(device, meta, push_key)
        except Exception as exc:  # noqa: BLE001 - reported in the push log
            push_log(meta, f"== Not installed: {exc}")


# ---------- pushes ----------

def push_log(meta, text):
    with open(BUILDS / meta["device"] / meta["id"] / PUSH_LOG_FILE, "a") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {text}\n")


def save_active_pushes():
    """Caller holds state_lock."""
    keep = {d: {k: p.get(k) for k in ("device", "build_id", "version", "partition")} for d, p in active_pushes.items()}
    if keep:
        ACTIVE_PUSH_FILE.write_text(json.dumps(keep))
    else:
        ACTIVE_PUSH_FILE.unlink(missing_ok=True)


def resume_active_pushes():
    if not ACTIVE_PUSH_FILE.exists():
        return
    for name, saved in json.loads(ACTIVE_PUSH_FILE.read_text()).items():
        # Whatever happened during the restart, only the router's state from now on tells the outcome.
        active_pushes[name] = {**saved, "started": time.monotonic(), "went_offline": True, "downloading": True}
        push_log({"device": name, "id": saved["build_id"]}, "Builder restarted; still following this update")


def finish_push(name, text):
    """Caller holds state_lock."""
    push = active_pushes.pop(name)
    push_log({"device": name, "id": push["build_id"]}, f"== {text}")
    add_event(name, f"OTA update {push['version']}: {text}")
    if text.startswith("Done"):
        mark_deployed(name, push["build_id"])
    save_active_pushes()


def mark_deployed(name, build_id):
    try:
        meta = load_meta(name, build_id)
        meta["deployed"] = now_iso()
        save_meta(meta)
    except Exception:  # noqa: BLE001 - bookkeeping only
        pass


def follow_push(name, status, text, changed):
    """Log router progress for the device's active push and detect its outcome. Caller holds state_lock."""
    push = active_pushes.get(name)
    if not push:
        return
    meta = {"device": name, "id": push["build_id"]}
    if changed:
        push_log(meta, f"router: {text}")
    if status is None:
        push["went_offline"] = True
    elif status["state"] in ("downloading", "receiving", "rebooting"):
        push["downloading"] = True
    elif status["state"] == "failed" and push.get("downloading"):
        router_log_requests.append((name, push["build_id"]))
        finish_push(name, f"Failed: router reported {status['error'] or 'an error'}; it keeps running {status['version']}")
    elif push.get("went_offline") and status["state"] == "idle":
        started_on = push.get("partition")
        if status["version"] == push["version"] or (started_on and status["partition"] != started_on):
            if not status["pending_verify"]:
                finish_push(name, f"Done: router runs {status['version']} (compiled {status['built']}) on "
                                  f"{status['partition']}, marked valid")
            elif changed:
                push_log(meta, "New firmware booted; waiting until it is marked valid")
        else:
            finish_push(name, f"Router came back on {status['version']} ({status['partition']}): the new image did "
                              "not stay (rolled back or not applied)")
    if name in active_pushes and time.monotonic() - push["started"] > PUSH_TIMEOUT_S:
        finish_push(name, f"Gave up after {PUSH_TIMEOUT_S // 60} min without an outcome")


def start_push(device, meta, key_override=None, image_base=None):
    """Upload (or, for older router firmware, hand over a URL for) the build's OTA image. Returns a dict."""
    name = device.name
    push_log(meta, f"== OTA update {meta['version']} to {name}")
    if meta["status"] != "success":
        raise ValueError("build has no OTA image")
    key = key_override or device.ota_key
    if not KEY_RE.match(key or ""):
        raise ValueError("invalid OTA key")
    target = normalize_url(device.address)
    if not target:
        raise ValueError("set otbr.address in the device config first")
    with state_lock:
        if name in active_pushes:
            raise RuntimeError(f"OTA update of {active_pushes[name]['version']} is still in progress")
        active_pushes[name] = {"device": name, "build_id": meta["id"], "version": meta["version"],
                               "started": time.monotonic(),
                               "partition": (router(name).get("status") or {}).get("partition")}
        save_active_pushes()

    def abort_push(message):
        with state_lock:
            active_pushes.pop(name, None)
            save_active_pushes()
            add_event(name, f"OTA update {meta['version']}: {message}")
        push_log(meta, f"== Not installed: {message}")
        raise RuntimeError(message)

    probe = probe_upload(target, key)
    if probe == "unauthorized":
        abort_push("router refused the OTA key (HTTP 401): it runs firmware built with a different key. "
                   "Install once with the old key, or install over USB")
    if probe.startswith("unreachable"):
        abort_push(f"border router {probe}")
    meta.setdefault("pushes", []).append(now_iso())
    save_meta(meta)
    if probe == "upload":
        image = BUILDS / name / meta["id"] / OTA_IMAGE
        with state_lock:
            active_pushes[name].update(uploading=True, downloading=True)
        push_log(meta, f"Uploading {image.stat().st_size} bytes to {target}/ota/upload")
        threading.Thread(target=upload_image, args=(meta, target, key, image), daemon=True).start()
        return {"mode": "upload"}

    base = (image_base or PUBLIC_URL).rstrip("/")
    push_log(meta, "Router firmware has no /ota/upload; it downloads the image itself instead")
    if urlparse(base).hostname in ("localhost", "127.0.0.1", "::1", None):
        abort_push("set PUBLIC_URL to this builder's LAN address so the router can download the image")
    image_url = f"{base}/images/{name}/{meta['id']}/{OTA_IMAGE}"
    push_log(meta, f"POST {target}/ota/update with image URL {image_url}")
    req = urllib.request.Request(f"{target}/ota/update", data=image_url.encode(), method="POST",
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "text/plain"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            code, text = resp.status, resp.read().decode()
    except urllib.error.HTTPError as exc:
        code, text = exc.code, exc.read().decode()
    except urllib.error.URLError as exc:
        abort_push(f"border router unreachable: {exc.reason}")
    push_log(meta, f"router answered HTTP {code}: {text}")
    if code != 202:
        abort_push(f"router refused the update with HTTP {code}")
    push_log(meta, "Router accepted; it downloads the image next")
    return {"mode": "download"}


def probe_upload(target, key):
    """An empty POST tells firmware with /ota/upload (411) apart from older firmware (404)."""
    req = urllib.request.Request(f"{target}/ota/upload", data=b"", method="POST",
                                 headers={"Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=10):
            return "upload"
    except urllib.error.HTTPError as exc:
        return {401: "unauthorized", 404: "download"}.get(exc.code, "upload")
    except urllib.error.URLError as exc:
        return f"unreachable: {exc.reason}"


def upload_image(meta, target, key, path):
    """Stream the OTA image to the router's /ota/upload, logging how much it has taken."""
    name = meta["device"]
    size = path.stat().st_size
    url = urlparse(target)
    conn = http.client.HTTPConnection(url.hostname, url.port or 80, timeout=UPLOAD_TIMEOUT_S)
    try:
        conn.putrequest("POST", "/ota/upload")
        conn.putheader("Authorization", f"Bearer {key}")
        conn.putheader("Content-Type", "application/octet-stream")
        conn.putheader("Content-Length", str(size))
        conn.endheaders()
        sent, next_mark, started = 0, 10, time.monotonic()
        with open(path, "rb") as f:
            while chunk := f.read(16 * 1024):
                conn.send(chunk)
                sent += len(chunk)
                while sent * 100 >= next_mark * size and next_mark <= 100:
                    push_log(meta, f"sent {next_mark}% ({sent} bytes, {time.monotonic() - started:.0f}s)")
                    next_mark += 10
        push_log(meta, "Image sent; waiting for the router to verify and store it")
        resp = conn.getresponse()
        code, text = resp.status, resp.read().decode(errors="replace")
    except Exception as exc:  # noqa: BLE001 - reported in the push log
        with state_lock:
            if active_pushes.get(name, {}).get("build_id") == meta["id"]:
                router_log_requests.append((name, meta["id"]))
                finish_push(name, f"Failed: upload broke off ({exc}); the router keeps its current firmware")
        return
    finally:
        conn.close()
    push_log(meta, f"router answered HTTP {code}: {text}")
    with state_lock:
        push = active_pushes.get(name)
        if not push or push["build_id"] != meta["id"]:
            return
        push["uploading"] = False
        if code == 200:
            push_log(meta, "Router stored the update and reboots into it")
            add_event(name, f"OTA update {push['version']} stored by the router")
        else:
            router_log_requests.append((name, meta["id"]))
            finish_push(name, f"Failed: router rejected the image with HTTP {code}; it keeps its current firmware")


def append_router_log(url, name, build_id):
    """Copy the router's own OTA log (GET /ota/log) into the push log."""
    meta = {"device": name, "id": build_id}
    try:
        with urllib.request.urlopen(f"{url}/ota/log", timeout=4) as resp:
            text = resp.read().decode(errors="replace")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            push_log(meta, "router firmware has no /ota/log yet; connect USB serial for details")
        return
    except Exception as exc:  # noqa: BLE001 - best effort diagnostics
        push_log(meta, f"could not fetch the router log: {exc}")
        return
    push_log(meta, "router OTA log:")
    for line in ANSI_RE.sub("", text).splitlines():
        if line.strip():
            push_log(meta, f"  | {line}")


# ---------- router polling ----------

def fetch_ota_status(base_url, timeout=4):
    with urllib.request.urlopen(f"{base_url}/ota/status", timeout=timeout) as resp:
        return json.loads(resp.read())


def describe(status, error):
    if status is None:
        return f"unreachable ({error})"
    text = f"{status['state']} - {status['version']} on {status['partition']}"
    if status.get("pending_verify"):
        text += " (pending verify)"
    if status.get("error"):
        text += f" error={status['error']}"
    return text


def config_address(name):
    """otbr.address straight from the YAML, so routers are monitored even while the config has errors."""
    device = cached_device(name)
    if device:
        return device.address
    try:
        data, _, _ = config.parse_yaml(store.read_device(name) or "")
        return str((data.get("otbr") or {}).get("address") or "")
    except Exception:  # noqa: BLE001 - unparseable config: nothing to poll
        return ""


def poll_once(name, last):
    try:
        url = normalize_url(config_address(name))
    except ValueError:
        url = ""
    with state_lock:
        r = router(name)
        if r["url"] != url:
            r.update(url=url, status=None, error=None, checked=None, last_ok=None)
        uploading = active_pushes.get(name, {}).get("uploading")
    if not url or uploading:
        # The router's single-threaded OTA server is busy taking the upload; a poll would only time out.
        return last
    try:
        status, error = fetch_ota_status(url), None
    except Exception as exc:  # noqa: BLE001 - any failure means unreachable
        status, error = None, getattr(exc, "reason", None) or str(exc)
    text = describe(status, error)
    fetch_log_for = None
    with state_lock:
        r = router(name)
        if r["url"] == url:
            r.update(status=status, error=None if status else str(error), checked=now_iso())
            if status:
                r["last_ok"] = r["checked"]
            if text != last:
                add_event(name, text)
            follow_push(name, status, text, text != last)
            fetch_log_for = next((b for n, b in router_log_requests if n == name), None)
            if fetch_log_for:
                router_log_requests.remove((name, fetch_log_for))
    if fetch_log_for:
        append_router_log(url, name, fetch_log_for)
    return text


def poll_routers():
    last = {}
    while True:
        for name in store.device_names():
            try:
                last[name] = poll_once(name, last.get(name))
            except Exception as exc:  # noqa: BLE001 - keep polling the others
                print(f"poll {name}: {exc}", flush=True)
        time.sleep(POLL_INTERVAL_S)


def discover_border_routers(browse_s=3.0):
    """Find Thread border routers via mDNS and flag those that expose the OTA endpoint."""
    from zeroconf import AddressResolverIPv4, IPVersion, ServiceBrowser, Zeroconf

    candidates = {}
    zc = Zeroconf(ip_version=IPVersion.V4Only)
    try:
        names = []
        browser = ServiceBrowser(zc, MESHCOP_SERVICE, handlers=[
            lambda zeroconf, service_type, name, state_change: names.append(name)])
        time.sleep(browse_s)
        browser.cancel()
        for name in dict.fromkeys(names):
            info = zc.get_service_info(MESHCOP_SERVICE, name, timeout=1500)
            for ip in info.parsed_addresses(IPVersion.V4Only) if info else []:
                candidates[ip] = {"ip": ip, "name": name.removesuffix(f".{MESHCOP_SERVICE}")}
        resolver = AddressResolverIPv4(MDNS_HOSTNAME)
        if resolver.request(zc, 2000):
            for ip in resolver.parsed_addresses(IPVersion.V4Only):
                candidates.setdefault(ip, {"ip": ip, "name": MDNS_HOSTNAME.rstrip(".")})
    finally:
        zc.close()
    for candidate in candidates.values():
        try:
            status = fetch_ota_status(f"http://{candidate['ip']}:{DEFAULT_OTA_PORT}", timeout=2)
            candidate.update(ota=True, version=status.get("version"))
        except Exception:  # noqa: BLE001 - other border routers (HomePod, Nest...) have no OTA endpoint
            candidate["ota"] = False
    return sorted(candidates.values(), key=lambda c: not c["ota"])


# ---------- routes: meta ----------

@app.errorhandler(config.ConfigError)
def config_error(exc):
    return jsonify(error=str(exc), issues=exc.issues), 400


@app.get("/")
def index():
    return app.send_static_file("index.html")


@app.get("/favicon.ico")
def favicon():
    return app.send_static_file("favicon.svg")


@app.get("/api/info")
def info():
    idf = chip_db.idf_info()
    return jsonify(version=VERSION, idf=idf, releases=idf_releases.supported(), installed=idf_releases.installed(),
                   public_url=PUBLIC_URL, now=now_iso(), building=dict(current_build) if build_lock.locked() else None)


@app.get("/api/update")
def update_status():
    return jsonify(updates.status(force=request.args.get("force") == "1"))


@app.get("/api/schema")
def schema():
    return jsonify(config.load_schema())


@app.get("/api/boards")
def boards():
    return jsonify(list(board_presets.load_all().values()))


@app.get("/api/chips")
def chips():
    return jsonify([chip_db.to_json(c) for c in chip_db.CHIPS.values()])


# ---------- routes: devices ----------

def firmware_release(version):
    """Builder release a firmware version was built by: '2026.12.3-v6.1.1' -> '2026.12.3'."""
    return version.rsplit("-v", 1)[0] if version else ""


def firmware_outdated(status):
    """True when the router runs firmware from another builder release (or the old timestamp format)."""
    running = (status or {}).get("version") or ""
    return bool(running and updates.parse(VERSION)) and firmware_release(running) != VERSION


def device_card(name):
    text, device, issues = load_device(name)
    with state_lock:
        r = dict(router(name))
        push = active_pushes.get(name)
    builds = all_builds(name)
    deployed = latest_deployed(builds)
    return {
        "name": name,
        "valid": device is not None,
        "errors": sum(i["level"] == "error" for i in issues),
        "warnings": sum(i["level"] == "warning" for i in issues),
        "device": device.summary() if device else None,
        "address": device.address if device else config_address(name),
        "router": {k: r[k] for k in ("url", "status", "error", "checked", "last_ok")},
        "firmware_outdated": firmware_outdated(r.get("status")),
        "push": {k: push[k] for k in ("build_id", "version")} if push else None,
        "last_build": build_json(builds[0]) if builds else None,
        "deployed": build_json(deployed) if deployed else None,
        "building": current_build.get("device") == name,
    }


@app.get("/api/devices")
def list_devices():
    return jsonify([device_card(n) for n in store.device_names()])


@app.post("/api/devices")
def create_device():
    body = request.get_json(force=True)
    name = body.get("name", "")
    if not config.NAME_RE.match(name):
        return jsonify(error="invalid device name"), 400
    if store.read_device(name) is not None:
        return jsonify(error=f"{name} already exists"), 409
    text = body.get("yaml") or f"otbr:\n  name: {name}\nboard: esp-thread-br-v1.2\nota:\n  key: !secret {name.replace('-', '_')}_ota_key\n"
    store.write_device(name, text)
    return jsonify(device_card(name)), 201


@app.get("/api/devices/<name>")
def get_device(name):
    return jsonify(device_card(name))


@app.get("/api/devices/<name>/config")
def get_config(name):
    text = store.read_device(name)
    if text is None:
        abort(404)
    return Response(text, mimetype="text/yaml")


@app.put("/api/devices/<name>/config")
def put_config(name):
    if store.read_device(name) is None:
        abort(404)
    text = request.get_data(as_text=True)
    store.write_device(name, text)
    _, _, issues = load_device(name, text, idf_releases.releases())
    return jsonify(saved=True, issues=issues)


@app.delete("/api/devices/<name>")
def delete_device(name):
    with state_lock:
        if name in active_pushes:
            return jsonify(error="an OTA update is in progress"), 409
        routers.pop(name, None)
    store.delete_device(name)
    if request.args.get("builds") == "1":
        shutil.rmtree(device_builds_dir(name), ignore_errors=True)
    return "", 204


@app.post("/api/devices/<name>/validate")
def validate_device(name):
    text = request.get_data(as_text=True) or None
    _, device, issues = load_device(name, text, idf_releases.releases())
    return jsonify(valid=device is not None, issues=issues, device=device.summary() if device else None)


@app.get("/api/devices/<name>/status")
def device_status(name):
    with state_lock:
        r = router(name)
        return jsonify({k: r[k] for k in ("url", "status", "error", "checked", "last_ok")})


@app.get("/api/devices/<name>/logs")
def device_logs(name):
    with state_lock:
        return jsonify(events=list(router(name)["events"]))


@app.get("/api/devices/<name>/device-log")
def device_log(name):
    """Live log from the router's own /log ring buffer: output after byte `since`."""
    since = request.args.get("since", 0, type=int)
    _, device, _ = load_device(name)
    if device is None:
        return jsonify(error="the config has errors; the OTA key is needed to read the router log"), 400
    url = normalize_url(device.address)
    if not url:
        return jsonify(error="set otbr.address in the config to read the router log"), 400
    with state_lock:
        if active_pushes.get(name, {}).get("uploading"):
            return jsonify(text="", next=since, busy=True)
    req = urllib.request.Request(f"{url}/log?since={since}", headers={"Authorization": f"Bearer {device.ota_key}"})
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            text = resp.read().decode(errors="replace")
            nxt = int(resp.headers.get("X-Log-Next", since))
            start = int(resp.headers.get("X-Log-Start", 0))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return jsonify(error="the router firmware has no live log yet; install a current build once",
                           unsupported=True), 200
        if exc.code == 401:
            return jsonify(error="the router rejected the OTA key (it runs firmware built with another key)"), 200
        return jsonify(error=f"router answered HTTP {exc.code}"), 200
    except Exception as exc:  # noqa: BLE001 - shown in the log view while it keeps retrying
        return jsonify(error=f"router unreachable ({getattr(exc, 'reason', exc)})", offline=True), 200
    return jsonify(text=text, next=nxt, restarted=since > nxt, dropped=0 < since < start)


@app.post("/api/devices/<name>/install")
def install(name):
    """mode: ota (build if needed, then push), usb or download (build if needed). build_id reuses a build."""
    body = request.get_json(force=True)
    mode = body.get("mode")
    if mode not in ("ota", "usb", "download"):
        return jsonify(error="mode must be ota, usb or download"), 400
    key = (body.get("key") or "").strip() or None
    if key and not KEY_RE.match(key):
        return jsonify(error="OTA key must be 32-128 characters of A-Z, a-z, 0-9, _ or -"), 400
    _, device, issues = load_device(name, releases=idf_releases.releases())
    if device is None:
        return jsonify(error="the config has errors; fix them first",
                       issues=[i for i in issues if i["level"] == "error"]), 400
    if mode == "ota" and not device.address:
        return jsonify(error="set otbr.address in the config to install over the network"), 400
    if body.get("build_id"):
        meta = load_meta(name, body["build_id"])
        if meta["status"] != "success":
            return jsonify(error="that build did not succeed"), 400
        if mode == "ota":
            try:
                result = start_push(device, meta, key, body.get("image_base"))
            except (ValueError, RuntimeError) as exc:
                return jsonify(error=str(exc), build=build_json(meta)), 502
            return jsonify(build=build_json(meta), push=result), 202
        return jsonify(build=build_json(meta)), 200
    rebuild_rcp, clean = bool(body.get("rebuild_rcp")), bool(body.get("clean"))
    meta = None if rebuild_rcp or clean or body.get("force") else reusable_build(device)
    if meta:
        if mode != "ota":
            return jsonify(build=build_json(meta), reused=True), 200
        with state_lock:
            running = (router(name).get("status") or {}).get("version")
        # The version is not unique per build (release + ESP-IDF), so also require this to be the last build installed.
        if running == meta["version"] and (latest_deployed(all_builds(name)) or {}).get("id") == meta["id"]:
            return jsonify(build=build_json(meta), reused=True, up_to_date=True), 200
        try:
            result = start_push(device, meta, key, body.get("image_base"))
        except (ValueError, RuntimeError) as exc:
            return jsonify(error=str(exc), build=build_json(meta)), 502
        return jsonify(build=build_json(meta), push=result, reused=True), 202
    try:
        meta = start_build(device, mode, rebuild_rcp, clean, key)
    except RuntimeError as exc:
        return jsonify(error=str(exc)), 409
    return jsonify(build=build_json(meta)), 202


@app.get("/api/devices/<name>/builds")
def list_builds(name):
    return jsonify([build_json(m) for m in all_builds(name)])


@app.delete("/api/devices/<name>/builds/<build_id>")
def delete_build(name, build_id):
    meta = load_meta(name, build_id)
    if meta["status"] == "running":
        return jsonify(error="build is running"), 409
    shutil.rmtree(build_dir(name, build_id))
    return "", 204


@app.get("/api/devices/<name>/builds/<build_id>/log")
def build_log(name, build_id):
    meta = load_meta(name, build_id)
    offset = request.args.get("offset", 0, type=int)
    is_push = request.args.get("kind") == "push"
    path = build_dir(name, build_id) / (PUSH_LOG_FILE if is_push else "build.log")
    data = b""
    if path.exists():
        with open(path, "rb") as f:
            f.seek(offset)
            data = f.read(256 * 1024)
    if is_push:
        with state_lock:
            status = "running" if active_pushes.get(name, {}).get("build_id") == build_id else "done"
    else:
        status = meta["status"]
    return jsonify(status=status, offset=offset + len(data), text=data.decode(errors="replace"), build=build_json(meta))


@app.get("/api/discover")
def discover():
    try:
        return jsonify(candidates=discover_border_routers())
    except OSError as exc:
        return jsonify(error=f"mDNS unavailable here ({exc}); enter the address manually"), 503


# ---------- routes: secrets ----------

@app.get("/api/secrets/<secret>")
def get_secret(secret):
    try:
        values = store.secrets()
    except config.ConfigError as exc:
        return jsonify(error=str(exc)), 400
    if secret not in values:
        abort(404)
    return jsonify(name=secret, value="" if values[secret] is None else str(values[secret]))


@app.get("/api/secrets")
def list_secrets():
    try:
        return jsonify(secrets=store.masked_secrets())
    except config.ConfigError as exc:
        return jsonify(error=str(exc), secrets=[]), 400


@app.put("/api/secrets/<secret>")
def put_secret(secret):
    """Body {value} sets it; {generate: true} creates a new OTA key and returns it once."""
    body = request.get_json(force=True)
    if body.get("generate"):
        value = pysecrets.token_hex(32)
    else:
        value = body.get("value")
        if not isinstance(value, str) or value == "":
            return jsonify(error="value required"), 400
    try:
        store.update_secrets({secret: value})
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    return jsonify(name=secret, generated=value if body.get("generate") else None)


@app.delete("/api/secrets/<secret>")
def delete_secret(secret):
    try:
        store.update_secrets({secret: None})
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    return "", 204


# ---------- routes: wizard ----------

def wizard_body():
    body = request.get_json(force=True) or {}
    return body.get("answers") or {}, wizard.current_context()


@app.post("/api/wizard/questions")
def wizard_questions():
    answers, ctx = wizard_body()
    qs, _ = wizard.visible(answers, ctx)
    errs, _ = wizard.check(answers, ctx, only=set(answers))
    return jsonify(questions=qs, errors=errs)


@app.post("/api/wizard/answer")
def wizard_answer():
    answers, ctx = wizard_body()
    qid = (request.get_json(force=True) or {}).get("id")
    errs, _ = wizard.check(answers, ctx, only={qid} if qid else None)
    qs, _ = wizard.visible(answers, ctx)
    return jsonify(ok=not errs, errors=errs, questions=qs)


@app.post("/api/wizard/preview")
def wizard_preview():
    answers, ctx = wizard_body()
    try:
        return jsonify(wizard.preview(answers, ctx))
    except ValueError as exc:
        return jsonify(error="some answers are invalid", errors=json.loads(str(exc))), 400


@app.post("/api/wizard/finish")
def wizard_finish():
    answers, ctx = wizard_body()
    try:
        return jsonify(wizard.finish(answers, ctx)), 201
    except ValueError as exc:
        return jsonify(error="some answers are invalid", errors=json.loads(str(exc))), 400


# ---------- images ----------

@app.get("/images/<name>/<build_id>/manifest.json")
def manifest(name, build_id):
    """ESP Web Tools manifest for flashing the full image over USB from the browser."""
    meta = load_meta(name, build_id)
    parts = flash_parts(name, build_id)
    if meta["status"] != "success" or not parts:
        abort(404)
    return jsonify(name=f"OTBR {name}", version=meta["version"], new_install_prompt_erase=True,
                   new_install_improv_wait_time=0,
                   builds=[{"chipFamily": CHIP_FAMILY.get(meta.get("host_chip", "esp32s3"), "ESP32-S3"),
                            "parts": parts}])


@app.get("/images/<name>/<build_id>/<filename>")
def image(name, build_id, filename):
    load_meta(name, build_id)
    if filename not in STATIC_FILES and filename not in {p["path"] for p in flash_parts(name, build_id)}:
        abort(404)
    if filename == OTA_IMAGE:
        return stream_ota_image(name, build_id, build_dir(name, build_id) / OTA_IMAGE)
    return send_from_directory(build_dir(name, build_id), filename, as_attachment=filename != "build.log")


def stream_ota_image(name, build_id, path):
    """Serve the OTA image in chunks, logging the router's download progress to the active push."""
    size = path.stat().st_size
    client = request.remote_addr
    meta = {"device": name, "id": build_id}
    with state_lock:
        tracked = active_pushes.get(name, {}).get("build_id") == build_id

    def generate():
        sent, next_mark = 0, 10
        if tracked:
            push_log(meta, f"{client} started downloading the image ({size} bytes)")
        try:
            with open(path, "rb") as f:
                while chunk := f.read(64 * 1024):
                    yield chunk
                    sent += len(chunk)
                    while sent * 100 >= next_mark * size and next_mark <= 100:
                        if tracked:
                            push_log(meta, f"download {next_mark}% ({sent} bytes)")
                        next_mark += 10
        finally:
            if tracked:
                push_log(meta, f"download from {client} stopped at {sent * 100 // size}%" if sent < size
                         else f"{client} downloaded the whole image; the router now verifies it and reboots")

    return Response(generate(), mimetype="application/octet-stream",
                    headers={"Content-Length": str(size), "Content-Disposition": f"attachment; filename={OTA_IMAGE}"})


# ---------- startup ----------

def main():
    BUILDS.mkdir(parents=True, exist_ok=True)
    store.config_dir()
    for line in migrate.run():
        print(f"migrate: {line}", flush=True)
    for name_dir in BUILDS.iterdir():
        for meta_path in name_dir.glob("*/meta.json"):
            meta = json.loads(meta_path.read_text())
            (meta_path.parent / BUILD_KEY_FILE).unlink(missing_ok=True)
            (meta_path.parent / BUILD_INPUTS_FILE).unlink(missing_ok=True)
            if meta["status"] == "running":
                meta.update(status="failed", error="interrupted by container restart", finished=now_iso())
                save_meta(meta)
    resume_active_pushes()
    for name_dir in BUILDS.iterdir():
        try:
            prune_builds(name_dir.name)
        except Exception as exc:  # noqa: BLE001 - housekeeping only
            print(f"prune {name_dir.name}: {exc}", flush=True)
    threading.Thread(target=poll_routers, daemon=True).start()
    serve(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8090")), threads=8)


if __name__ == "__main__":
    main()
