"""Talk to a router's OTA endpoint (sources/components/otbr_ota): status, image upload, logs and the outcome of an update.

Nothing here knows about the dashboard: every function takes plain arguments and, where it has progress to
report, a ``log`` callable taking one line of text.
"""

import hashlib
import http.client
import json
import re
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

DEFAULT_OTA_PORT = 8081
PUSH_TIMEOUT_S = 15 * 60
UPLOAD_TIMEOUT_S = 90
KEY_RE = re.compile(r"^[A-Za-z0-9_-]{32,128}$")
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


class OtaError(Exception):
    """A router answered, or failed to, in a way the caller reports to the user. ``kind`` says which way."""

    def __init__(self, kind, message):
        super().__init__(message)
        self.kind = kind  # unsupported | unauthorized | http | offline


def key_sha256(key):
    return hashlib.sha256(key.encode()).hexdigest()


def auth_headers(key):
    """Bearer header for the router's OTA endpoint; none without a key (open routers accept that)."""
    return {"Authorization": f"Bearer {key}"} if key else {}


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


# ---------- status ----------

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
    if status.get("locked") is False:
        text += " (open: no OTA key)"
    return text


# ---------- install ----------

def probe_upload(target, key):
    """An empty POST tells firmware with /ota/upload (411) apart from older firmware (404).

    Returns 'upload', 'download' (older firmware), 'unauthorized' or 'unreachable: <reason>'.
    """
    req = urllib.request.Request(f"{target}/ota/upload", data=b"", method="POST", headers=auth_headers(key))
    try:
        with urllib.request.urlopen(req, timeout=10):
            return "upload"
    except urllib.error.HTTPError as exc:
        return {401: "unauthorized", 404: "download"}.get(exc.code, "upload")
    except urllib.error.URLError as exc:
        return f"unreachable: {exc.reason}"


def upload_image(target, key, path, log=lambda _line: None):
    """Stream the OTA image to the router's /ota/upload, logging how much it has taken.

    Returns the router's (HTTP status, body). Network failures are raised.
    """
    size = path.stat().st_size
    url = urlparse(target)
    conn = http.client.HTTPConnection(url.hostname, url.port or 80, timeout=UPLOAD_TIMEOUT_S)
    try:
        conn.putrequest("POST", "/ota/upload")
        for name, value in auth_headers(key).items():
            conn.putheader(name, value)
        conn.putheader("Content-Type", "application/octet-stream")
        conn.putheader("Content-Length", str(size))
        conn.endheaders()
        sent, next_mark, started = 0, 10, time.monotonic()
        with open(path, "rb") as f:
            while chunk := f.read(16 * 1024):
                conn.send(chunk)
                sent += len(chunk)
                while sent * 100 >= next_mark * size and next_mark <= 100:
                    log(f"sent {next_mark}% ({sent} bytes, {time.monotonic() - started:.0f}s)")
                    next_mark += 10
        log("Image sent; waiting for the router to verify and store it")
        resp = conn.getresponse()
        return resp.status, resp.read().decode(errors="replace")
    finally:
        conn.close()


def request_update(target, key, image_url):
    """Older firmware: ask the router to download the image itself. Returns (HTTP status, body)."""
    req = urllib.request.Request(f"{target}/ota/update", data=image_url.encode(), method="POST",
                                 headers={**auth_headers(key), "Content-Type": "text/plain"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


def follow_step(push, status, text, changed, log, now=None):
    """Advance one update by one poll of the router and detect its outcome.

    ``push`` is a dict that lives as long as the update: started (monotonic seconds), partition (the one the
    router booted from before the update), went_offline and downloading. Returns (outcome, want_router_log):
    outcome is None while the update is still going, else the line that ends it ('Done: ...', 'Failed: ...').
    """
    outcome, want_router_log = None, False
    if changed:
        log(f"router: {text}")
    if status is None:
        push["went_offline"] = True
    elif status["state"] in ("downloading", "receiving", "rebooting"):
        push["downloading"] = True
    elif status["state"] == "failed" and push.get("downloading"):
        want_router_log = True
        outcome = f"Failed: router reported {status['error'] or 'an error'}; it keeps running {status['version']}"
    elif push.get("went_offline") and status["state"] == "idle":
        started_on = push.get("partition")
        if status["version"] == push["version"] or (started_on and status["partition"] != started_on):
            if not status["pending_verify"]:
                outcome = (f"Done: router runs {status['version']} (compiled {status['built']}) on "
                           f"{status['partition']}, marked valid")
            elif changed:
                log("New firmware booted; waiting until it is marked valid")
        else:
            outcome = (f"Router came back on {status['version']} ({status['partition']}): the new image did "
                       "not stay (rolled back or not applied)")
    if outcome is None and (time.monotonic() if now is None else now) - push["started"] > PUSH_TIMEOUT_S:
        outcome = f"Gave up after {PUSH_TIMEOUT_S // 60} min without an outcome"
    return outcome, want_router_log


def install(target, key, image, version, log, poll_s=2.0, sleep=time.sleep):
    """Upload an image to a router and follow the update to its end, without any dashboard state.

    ``image`` is the path of the OTA image, ``version`` the firmware version it carries. Progress goes to ``log``
    (one line at a time). Returns the line that ends the update: 'Done: ...' on success, otherwise 'Failed: ...'
    or what the router did instead. Raises OtaError when the router cannot take the upload at all.
    """
    probe = probe_upload(target, key)
    if probe == "unauthorized" and not key:
        raise OtaError("unauthorized", "the router is locked with an OTA key (HTTP 401): set ota.key in the config, "
                                       "or pass the key it uses (--key)")
    if probe == "unauthorized":
        raise OtaError("unauthorized", "router refused the OTA key (HTTP 401): it runs firmware built with a "
                                       "different key. Install once with the old key (--key), or over USB")
    if probe.startswith("unreachable"):
        raise OtaError("offline", f"border router {probe}")
    if probe == "download":
        raise OtaError("unsupported", "the router firmware has no /ota/upload; install this build once over USB")
    try:
        started_on = (fetch_ota_status(target) or {}).get("partition")
    except Exception:  # noqa: BLE001 - only used to tell whether the router booted another partition later
        started_on = None
    push = {"started": time.monotonic(), "version": version, "partition": started_on, "downloading": True}
    log(f"Uploading {image.stat().st_size} bytes to {target}/ota/upload")
    try:
        code, text = upload_image(target, key, image, log)
    except Exception as exc:  # noqa: BLE001 - network failures end the update
        return f"Failed: upload broke off ({getattr(exc, 'reason', exc)}); the router keeps its current firmware"
    log(f"router answered HTTP {code}: {text}")
    if code != 200:
        _append_router_log(target, log)
        return f"Failed: router rejected the image with HTTP {code}; it keeps its current firmware"
    log("Router stored the update and reboots into it")
    last = None
    while True:
        try:
            status, error = fetch_ota_status(target), None
        except Exception as exc:  # noqa: BLE001 - any failure means unreachable, as while the router reboots
            status, error = None, getattr(exc, "reason", None) or str(exc)
        text = describe(status, error)
        outcome, want_router_log = follow_step(push, status, text, text != last, log)
        last = text
        if want_router_log:
            _append_router_log(target, log)
        if outcome:
            return outcome
        sleep(poll_s)


def _append_router_log(target, log):
    try:
        lines = fetch_ota_log(target)
    except Exception as exc:  # noqa: BLE001 - best effort diagnostics
        log(f"could not fetch the router log: {exc}")
        return
    if lines is None:
        log("router firmware has no /ota/log yet; connect USB serial for details")
        return
    log("router OTA log:")
    for line in lines:
        log(f"  | {line}")


# ---------- logs ----------

def fetch_ota_log(url, timeout=4):
    """The router's own OTA log (GET /ota/log) without colour codes, as a list of non-empty lines.

    Returns None when the firmware has no /ota/log yet. Other failures are raised.
    """
    try:
        with urllib.request.urlopen(f"{url}/ota/log", timeout=timeout) as resp:
            text = resp.read().decode(errors="replace")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    return [line for line in ANSI_RE.sub("", text).splitlines() if line.strip()]


def fetch_router_log(url, key, since=0, timeout=5):
    """Output of the router's live log (GET /log) after byte ``since``: {text, next, start}. Raises OtaError."""
    req = urllib.request.Request(f"{url}/log?since={since}", headers=auth_headers(key))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return {"text": resp.read().decode(errors="replace"),
                    "next": int(resp.headers.get("X-Log-Next", since)),
                    "start": int(resp.headers.get("X-Log-Start", 0))}
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise OtaError("unsupported", "the router firmware has no live log yet; install a current build once")
        if exc.code == 401:
            raise OtaError("unauthorized",
                           "the router rejected the OTA key (it runs firmware built with another key)" if key else
                           "the router is locked with an OTA key: set ota.key in the config")
        raise OtaError("http", f"router answered HTTP {exc.code}")
    except Exception as exc:  # noqa: BLE001 - shown while the caller keeps retrying
        raise OtaError("offline", f"router unreachable ({getattr(exc, 'reason', exc)})")


# ---------- keys ----------

def set_key(target, new_key, current_key="", timeout=10):
    """POST /ota/key: store ``new_key`` on the router (authorised with ``current_key`` once it has one)."""
    req = urllib.request.Request(f"{target}/ota/key", data=new_key.encode(), method="POST",
                                 headers={**auth_headers(current_key), "Content-Type": "text/plain"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise OtaError("unsupported", "the router firmware cannot store a key; install a current build once")
        if exc.code == 401:
            raise OtaError("unauthorized", "the router is locked with another key; pass that key to replace it")
        if exc.code == 409:
            raise OtaError("http", "the router's key is compiled into its firmware; install a build with the new "
                                   "ota.key instead (flash --ota --key <old key>)")
        raise OtaError("http", f"router answered HTTP {exc.code}: {exc.read().decode(errors='replace')}")
    except urllib.error.URLError as exc:
        raise OtaError("offline", f"router unreachable ({exc.reason})")


def adopt(target, key, current_key=""):
    """Lock an open router with ``key`` (or move a locked one from ``current_key`` to it). Returns a message.

    Raises OtaError when the router is unreachable, too old, or locked with a key the caller does not have.
    """
    if not KEY_RE.match(key or ""):
        raise OtaError("http", "the OTA key is invalid (32 to 128 letters, digits, '-' and '_')")
    try:
        status = fetch_ota_status(target)
    except Exception as exc:  # noqa: BLE001 - reported as one line
        raise OtaError("offline", f"router unreachable ({getattr(exc, 'reason', exc)})")
    if "locked" not in status:
        raise OtaError("unsupported", "the router firmware cannot store a key; install a current build once")
    if status["locked"] and probe_upload(target, key) != "unauthorized":
        return "the router already uses this key"
    if status["locked"] and not current_key:
        raise OtaError("unauthorized", "the router is locked with another key; pass that key to replace it")
    set_key(target, key, current_key if status["locked"] else "")
    if probe_upload(target, key) == "unauthorized":
        raise OtaError("http", "the router did not accept the new key")
    return "the router now needs the key from ota.key"


def follow_log(url, key, write, note, poll_s=1.0, sleep=time.sleep):
    """Pass the router's live log to ``write`` (text chunks) for as long as the caller lets it run.

    ``note`` gets messages about the connection. Raises OtaError when retrying cannot help (the firmware has no
    live log, or the OTA key is wrong); an unreachable router is retried.
    """
    since, offline = 0, False
    while True:
        try:
            chunk = fetch_router_log(url, key, since)
        except OtaError as exc:
            if exc.kind != "offline":
                raise
            if not offline:
                note(f"{exc}; retrying")
                offline = True
            sleep(poll_s * 2)
            continue
        if offline:
            note("router is reachable again")
            offline = False
        if since > chunk["next"]:
            note("router restarted")
        elif 0 < since < chunk["start"]:
            note("some log lines were dropped")
        if chunk["text"]:
            write(chunk["text"])
        since = chunk["next"]
        sleep(poll_s)

