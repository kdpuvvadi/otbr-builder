import json
import sys
import textwrap

import pytest

from otbr_builder import build, config

SECRETS = {"wifi_ssid": "home", "wifi_password": "supersecret", "k": "k" * 40}
YAML = """\
otbr:
  name: x1
  address: 10.20.30.170
board: esp-thread-br-v1.2
esp_idf:
  version: v6.1.1
wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password
ota:
  key: !secret k
"""

# Stands in for firmware.py: prints a line, writes the OTA image, or fails.
FAKE_BUILD = textwrap.dedent("""\
    import pathlib, sys
    out = pathlib.Path(sys.argv[1])
    print("== fake build")
    if sys.argv[2] == "fail":
        sys.exit(3)
    (out / "ota_with_rcp_image").write_bytes(b"image")
    print("== BUILD_OK")
""")


@pytest.fixture
def device():
    device, issues = config.validate(YAML, SECRETS, {"v6.1.1"})
    assert device, issues
    return device


def fake_command(tmp_path, mode="ok"):
    script = tmp_path / "fake_build.py"
    script.write_text(FAKE_BUILD)
    return lambda out: [sys.executable, str(script), str(out), mode]


def make_build(root, build_id, status, **extra):
    out = root / build_id
    out.mkdir(parents=True)
    meta = {"id": build_id, "device": "x1", "status": status, "version": "v", **extra}
    (out / "meta.json").write_text(json.dumps(meta))
    return out


def test_prepare_writes_inputs_and_a_running_meta(tmp_path, device):
    meta = build.prepare_build(tmp_path, device, "ota", rebuild_rcp=True)
    out = tmp_path / meta["id"]
    assert meta["status"] == "running" and meta["rebuild_rcp"] and meta["mode"] == "ota"
    assert meta["version"] == f"{build.VERSION}-v6.1.1"
    assert (out / build.BUILD_KEY_FILE).read_text() == "k" * 40
    assert json.loads((out / build.BUILD_INPUTS_FILE).read_text())["device"] == "x1"
    # The copy kept in the build directory must not carry the Wi-Fi password.
    assert "supersecret" not in (out / "build_inputs.json").read_text()
    assert build.load_meta(tmp_path, meta["id"]) == meta


def test_run_build_success_streams_lines_and_cleans_secrets(tmp_path, device):
    meta = build.prepare_build(tmp_path, device, "download")
    out = tmp_path / meta["id"]
    lines = []
    done = build.run_build(tmp_path, meta, fake_command(tmp_path)(out), lines.append)
    assert done["status"] == "success" and done["size"] == 5 and "finished" in done
    assert lines[0].startswith(f"== OTBR Builder {build.VERSION} (Python ")
    assert lines[1:] == ["== fake build", "== BUILD_OK"]
    assert (out / build.BUILD_LOG_FILE).read_text().splitlines() == lines
    assert not (out / build.BUILD_KEY_FILE).exists() and not (out / build.BUILD_INPUTS_FILE).exists()
    assert build.load_meta(tmp_path, meta["id"])["status"] == "success"


def test_run_build_failure_is_recorded(tmp_path, device):
    meta = build.prepare_build(tmp_path, device, "download")
    done = build.run_build(tmp_path, meta, fake_command(tmp_path, "fail")(tmp_path / meta["id"]))
    assert done["status"] == "failed" and done["error"] == "build exited with 3"


def test_run_build_reports_a_missing_command(tmp_path, device):
    meta = build.prepare_build(tmp_path, device, "download")
    done = build.run_build(tmp_path, meta, [str(tmp_path / "does-not-exist")])
    assert done["status"] == "failed" and done["error"]


def test_build_ids_are_validated(tmp_path):
    assert build.build_path(tmp_path, "20261201-000000") == tmp_path / "20261201-000000"
    assert build.build_path(tmp_path, "../etc") is None and build.build_path(tmp_path, None) is None
    assert build.load_meta(tmp_path, "20261201-000000") is None
    assert build.flash_parts(tmp_path, "nope") == []


def test_prune_keeps_the_ones_worth_keeping(tmp_path):
    for build_id, status in (("20261130-000000", "success"), ("20261201-000000", "success"),
                             ("20261202-000000", "success"), ("20261203-000000", "failed"),
                             ("20261204-000000", "failed")):
        extra = {"deployed": "2026-12-01T01:00:00"} if build_id == "20261201-000000" else {}
        make_build(tmp_path, build_id, status, **extra)
    build.prune_builds(tmp_path, protected={"20261130-000000"})
    left = sorted(p.name for p in tmp_path.iterdir())
    # newest, newest success, last installed, and the protected one
    assert left == ["20261130-000000", "20261201-000000", "20261202-000000", "20261204-000000"]


def test_latest_deployed_and_mark_deployed(tmp_path):
    make_build(tmp_path, "20261201-000000", "success")
    assert build.latest_deployed(build.all_builds(tmp_path)) is None
    build.mark_deployed(tmp_path, "20261201-000000")
    assert build.latest_deployed(build.all_builds(tmp_path))["id"] == "20261201-000000"
    build.mark_deployed(tmp_path, "20250101-000000")  # unknown build: ignored


def test_reusable_build_needs_the_same_inputs_and_an_image(tmp_path, device, monkeypatch):
    fingerprint = build.device_inputs(device)["fingerprint"]
    out = make_build(tmp_path, "20261201-000000", "success", fingerprint=fingerprint)
    assert build.reusable_build(tmp_path, device) is None  # image missing
    (out / build.OTA_IMAGE).write_bytes(b"i")
    assert build.reusable_build(tmp_path, device)["id"] == "20261201-000000"
    monkeypatch.setattr(build, "VERSION", "2099.01.1")  # another builder release: never reuse
    assert build.reusable_build(tmp_path, device) is None


def test_two_builds_in_the_same_second_get_different_ids(tmp_path, device):
    first = build.prepare_build(tmp_path, device, "download")
    second = build.prepare_build(tmp_path, device, "download")
    assert first["id"] != second["id"] and second["id"] > first["id"]
    assert build.valid_id(second["id"])

