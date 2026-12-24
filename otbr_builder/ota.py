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
    return text


# ---------- install ----------

def probe_upload(target, key):
    """An empty POST tells firmware with /ota/upload (411) apart from older firmware (404).

    Returns 'upload', 'download' (older firmware), 'unauthorized' or 'unreachable: <reason>'.
    """
    req = urllib.request.Request(f"{target}/ota/upload", data=b"", method="POST",
                                 headers={"Authorization": f"Bearer {key}"})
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
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "text/plain"})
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
    req = urllib.request.Request(f"{url}/log?since={since}", headers={"Authorization": f"Bearer {key}"})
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
                           "the router rejected the OTA key (it runs firmware built with another key)")
        raise OtaError("http", f"router answered HTTP {exc.code}")
    except Exception as exc:  # noqa: BLE001 - shown while the caller keeps retrying
        raise OtaError("offline", f"router unreachable ({getattr(exc, 'reason', exc)})")
