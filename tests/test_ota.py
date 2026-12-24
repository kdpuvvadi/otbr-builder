import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from otbr_builder import ota

KEY = "k" * 40


class FakeRouter:
    """A router's OTA endpoint, with just enough behaviour for the client code."""

    def __init__(self, upload=True, status=None):
        self.upload = upload  # False: older firmware without /ota/upload
        self.status = status or {"state": "idle", "version": "2026.12.5-v6.1.1", "partition": "ota_0"}
        self.received = b""
        self.update_url = None
        router = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _reply(self, code, body=b"", headers=None):
                self.send_response(code)
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _authorized(self):
                return self.headers.get("Authorization") == f"Bearer {KEY}"

            def do_GET(self):
                if self.path == "/ota/status":
                    self._reply(200, json.dumps(router.status).encode())
                elif self.path == "/ota/log":
                    self._reply(200, b"\x1b[0;32mI (1) ota: hello\x1b[0m\n\nE (2) ota: boom\n")
                elif self.path.startswith("/log"):
                    if not self._authorized():
                        return self._reply(401)
                    self._reply(200, b"line\n", {"X-Log-Next": "5", "X-Log-Start": "0"})
                else:
                    self._reply(404)

            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(length)
                if self.path == "/ota/upload" and router.upload:
                    if not self._authorized():
                        return self._reply(401)
                    if not body:
                        return self._reply(411)
                    router.received = body
                    self._reply(200, b"stored")
                elif self.path == "/ota/update":
                    if not self._authorized():
                        return self._reply(401)
                    router.update_url = body.decode()
                    self._reply(202, b"accepted")
                else:
                    self._reply(404)

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def router():
    r = FakeRouter()
    yield r
    r.close()


def test_normalize_url():
    assert ota.normalize_url("10.20.30.170") == "http://10.20.30.170:8081"
    assert ota.normalize_url("otbr.local:9000") == "http://otbr.local:9000"
    assert ota.normalize_url("http://10.0.0.2:8081/") == "http://10.0.0.2:8081"
    assert ota.normalize_url("  ") == ""
    with pytest.raises(ValueError):
        ota.normalize_url("https://10.0.0.2")
    with pytest.raises(ValueError):
        ota.normalize_url("10.0.0.2/path")


def test_key_pattern_and_hash():
    assert ota.KEY_RE.match("A" * 32) and ota.KEY_RE.match("a-b_c" * 7)
    assert not ota.KEY_RE.match("short") and not ota.KEY_RE.match("bad key " * 5)
    assert ota.key_sha256("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_status_and_describe(router):
    status = ota.fetch_ota_status(router.url)
    assert status["version"] == "2026.12.5-v6.1.1"
    assert ota.describe(status, None) == "idle - 2026.12.5-v6.1.1 on ota_0"
    assert ota.describe({**status, "pending_verify": True, "error": "x"}, None).endswith("(pending verify) error=x")
    assert ota.describe(None, "timed out") == "unreachable (timed out)"


def test_probe_upload_tells_firmware_apart(router):
    assert ota.probe_upload(router.url, KEY) == "upload"
    assert ota.probe_upload(router.url, "x" * 40) == "unauthorized"
    router.upload = False
    assert ota.probe_upload(router.url, KEY) == "download"
    router.close()
    assert ota.probe_upload(router.url, KEY).startswith("unreachable")


def test_upload_image_sends_the_file_and_reports_progress(router, tmp_path):
    image = tmp_path / "image.bin"
    image.write_bytes(b"x" * 100_000)
    lines = []
    code, text = ota.upload_image(router.url, KEY, image, lines.append)
    assert (code, text) == (200, "stored")
    assert router.received == image.read_bytes()
    assert any(line.startswith("sent 50% (") for line in lines)
    assert any(line.startswith("sent 100% (100000 bytes") for line in lines)
    assert lines[-1].startswith("Image sent")


def test_request_update_hands_over_a_url(router):
    assert ota.request_update(router.url, KEY, "http://builder/img") == (202, "accepted")
    assert router.update_url == "http://builder/img"
    assert ota.request_update(router.url, "x" * 40, "http://builder/img")[0] == 401


def test_router_logs(router):
    assert ota.fetch_ota_log(router.url) == ["I (1) ota: hello", "E (2) ota: boom"]
    assert ota.fetch_router_log(router.url, KEY, 0) == {"text": "line\n", "next": 5, "start": 0}
    with pytest.raises(ota.OtaError) as exc:
        ota.fetch_router_log(router.url, "x" * 40)
    assert exc.value.kind == "unauthorized"
    router.close()
    with pytest.raises(ota.OtaError) as exc:
        ota.fetch_router_log(router.url, KEY)
    assert exc.value.kind == "offline"


def _status(state="idle", version="new", partition="ota_1", pending=False, error=None):
    return {"state": state, "version": version, "partition": partition, "pending_verify": pending,
            "built": "Dec 24 2026", "error": error}


def _push(**kw):
    return {"started": 0.0, "version": "new", "partition": "ota_0", **kw}


def test_follow_step_success_after_reboot_and_verification():
    log, push = [], _push()
    assert ota.follow_step(push, _status("receiving"), "receiving", True, log.append, now=1) == (None, False)
    assert ota.follow_step(push, None, "unreachable", True, log.append, now=2) == (None, False)
    # Back on the new image, still pending verification: keep waiting.
    assert ota.follow_step(push, _status(pending=True), "idle", True, log.append, now=3) == (None, False)
    assert "New firmware booted; waiting until it is marked valid" in log
    outcome, want_log = ota.follow_step(push, _status(), "idle", False, log.append, now=4)
    assert outcome.startswith("Done: router runs new") and not want_log


def test_follow_step_failure_asks_for_the_router_log():
    push = _push(downloading=True)
    outcome, want_log = ota.follow_step(push, _status("failed", "old", error="bad crc"), "failed", False,
                                        lambda _l: None, now=1)
    assert outcome == "Failed: router reported bad crc; it keeps running old" and want_log


def test_follow_step_rollback_and_timeout():
    push = _push(went_offline=True)
    outcome, _ = ota.follow_step(push, _status(version="old", partition="ota_0"), "idle", False, lambda _l: None, now=1)
    assert outcome.startswith("Router came back on old") and "rolled back" in outcome
    outcome, _ = ota.follow_step(_push(), _status("downloading"), "downloading", False, lambda _l: None,
                                 now=ota.PUSH_TIMEOUT_S + 1)
    assert outcome == "Gave up after 15 min without an outcome"
