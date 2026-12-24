import json
import re

import pytest

from otbr_builder import app as app_mod
from otbr_builder import build as build_mod
from otbr_builder import idf_releases, migrate, paths, store


@pytest.fixture
def client(tmp_path, monkeypatch):
    cfg, data = tmp_path / "config", tmp_path / "data"
    cfg.mkdir()
    data.mkdir()
    monkeypatch.setattr(store, "CONFIG", cfg)
    monkeypatch.setattr(app_mod, "BUILDS", data / "builds")
    monkeypatch.setattr(app_mod, "ACTIVE_PUSH_FILE", data / "active_pushes.json")
    monkeypatch.setattr(migrate, "BUILDS", data / "builds")
    monkeypatch.setattr(migrate, "OLD_CONFIG", data / "config.json")
    monkeypatch.setattr(migrate, "OLD_ACTIVE_PUSH", data / "active_push.json")
    monkeypatch.setattr(idf_releases, "releases", lambda: ["v6.1.1", "v5.5.4"])
    (data / "builds").mkdir()
    app_mod.routers.clear()
    app_mod.active_pushes.clear()
    return app_mod.app.test_client(), cfg, data


def test_wizard_to_device_card(client):
    c, cfg, _ = client
    answers = {"name": "living", "address": "10.20.30.170", "board": "esp-thread-br-v1.2", "wifi_skip": True}
    r = c.post("/api/wizard/questions", json={"answers": answers})
    assert r.status_code == 200 and r.json["questions"][0]["id"] == "name"
    r = c.post("/api/wizard/preview", json={"answers": answers})
    assert "board: esp-thread-br-v1.2" in r.json["yaml"]
    r = c.post("/api/wizard/finish", json={"answers": answers})
    key = r.json["generated_key"]
    assert r.status_code == 201 and len(key) == 64
    cards = c.get("/api/devices").json
    assert cards[0]["name"] == "living" and cards[0]["valid"]
    assert cards[0]["device"]["board"]["host_rx_pin"] == 17
    assert key not in json.dumps(cards)


def test_config_roundtrip_and_validate(client):
    c, _, _ = client
    c.post("/api/devices", json={"name": "x1"})
    text = c.get("/api/devices/x1/config").get_data(as_text=True)
    assert "name: x1" in text
    r = c.put("/api/devices/x1/config", data=text + "bogus: 1\n")
    assert r.json["saved"] and any("unknown key 'bogus'" in i["message"] for i in r.json["issues"])
    r = c.post("/api/devices/x1/validate", data="otbr:\n  name: other\nboard: esp-thread-br-v1.2\n")
    assert not r.json["valid"]


def test_install_rejects_invalid_config(client):
    c, _, _ = client
    c.post("/api/devices", json={"name": "x2"})  # its OTA key secret is missing
    r = c.post("/api/devices/x2/install", json={"mode": "download"})
    assert r.status_code == 400 and r.json["issues"]


def test_adopt_uses_the_config_key_and_reports_router_errors(client, monkeypatch):
    c, _, _ = client
    c.put("/api/secrets/a_ota_key", json={"generate": True})
    c.post("/api/devices", json={"name": "a", "yaml": "otbr:\n  name: a\n  address: 10.0.0.9\n"
                                                      "board: esp-thread-br-v1.2\nota:\n  key: !secret a_ota_key\n"})
    calls = []
    monkeypatch.setattr(app_mod.ota, "adopt", lambda target, key, current: calls.append((target, current)) or "locked")
    r = c.post("/api/devices/a/adopt")
    assert r.status_code == 200 and r.json["message"] == "locked" and calls == [("http://10.0.0.9:8081", "")]
    assert app_mod.router("a")["events"][0]["text"] == "Adopted: locked"
    monkeypatch.setattr(app_mod.ota, "adopt",
                        lambda *a: (_ for _ in ()).throw(app_mod.ota.OtaError("unauthorized", "other key")))
    r = c.post("/api/devices/a/adopt", json={"key": "o" * 40})
    assert r.status_code == 502 and r.json == {"error": "other key", "kind": "unauthorized"}
    c.post("/api/devices", json={"name": "b", "yaml": "otbr:\n  name: b\nboard: esp-thread-br-v1.2\n"})
    assert "ota.key" in c.post("/api/devices/b/adopt").json["error"]


def test_secrets_masked(client):
    c, _, _ = client
    r = c.put("/api/secrets/x_ota_key", json={"generate": True})
    key = r.json["generated"]
    listed = c.get("/api/secrets").json["secrets"]
    assert listed == [{"name": "x_ota_key", "length": 64, "set": True}] and key not in json.dumps(listed)
    assert c.put("/api/secrets/bad name", json={"value": "v"}).status_code == 400


def test_secret_reveal(client):
    c, _, _ = client
    c.put("/api/secrets/home_wifi", json={"value": "hunter22"})
    assert c.get("/api/secrets/home_wifi").json["value"] == "hunter22"
    assert c.get("/api/secrets/nope").status_code == 404


def _fake_build(data, device, build_id, status, fingerprint=None, image=True):
    out = data / "builds" / device / build_id
    out.mkdir(parents=True)
    meta = {"id": build_id, "device": device, "status": status, "version": f"{build_id}-v6.1.1"}
    if fingerprint:
        meta["fingerprint"] = fingerprint
    (out / "meta.json").write_text(json.dumps(meta))
    if image:
        (out / "ota_with_rcp_image").write_bytes(b"img")
    return out


def test_prune_keeps_latest_and_latest_success(client):
    _, _, data = client
    for build_id, status in (("20261130-000000", "success"), ("20261201-000000", "success"),
                             ("20261202-000000", "success"), ("20261203-000000", "failed")):
        _fake_build(data, "dev", build_id, status)
    meta_path = data / "builds" / "dev" / "20261201-000000" / "meta.json"
    meta_path.write_text(json.dumps({**json.loads(meta_path.read_text()), "deployed": "2026-12-01T01:00:00"}))
    app_mod.prune_builds("dev")
    left = sorted(p.name for p in (data / "builds" / "dev").iterdir())
    assert left == ["20261201-000000", "20261202-000000", "20261203-000000"]


def test_unchanged_config_reuses_build(client):
    c, _, data = client
    c.put("/api/secrets/x3_ota_key", json={"generate": True})
    c.post("/api/devices", json={"name": "x3"})
    _, device, _ = app_mod.load_device("x3")
    fp = app_mod.device_inputs(device)["fingerprint"]
    _fake_build(data, "x3", "20261201-000000", "success", fp)
    r = c.post("/api/devices/x3/install", json={"mode": "download"})
    assert r.status_code == 200 and r.json["reused"] and r.json["build"]["id"] == "20261201-000000"
    c.put("/api/devices/x3/config", data=c.get("/api/devices/x3/config").get_data(as_text=True) + "thread:\n  auto_start: false\n")
    _, device, _ = app_mod.load_device("x3")
    assert app_mod.reusable_build(device) is None


def test_meta_endpoints(client):
    c, _, _ = client
    assert c.get("/api/boards").json[0]["id"]
    chips = {x["id"]: x for x in c.get("/api/chips").json}
    assert {"esp32h2", "esp32c6", "esp32c5", "esp32s31"} <= set(chips)
    schema = c.get("/api/schema").json
    assert "esp-thread-br-v1.2" in schema["$defs"]["boardId"]["enum"]


def test_migration(client):
    c, cfg, data = client
    (data / "config.json").write_text(json.dumps({"otbr_url": "http://10.20.30.170:8081",
                                                  "wifi": {"ssid": "home", "password": "supersecret"}}))
    old = data / "builds" / "20261223-080645"
    old.mkdir()
    (old / "meta.json").write_text(json.dumps({"id": "20261223-080645", "status": "success", "version": "v"}))
    lines = migrate.run()
    assert len(lines) == 2
    text = (cfg / "otbr.yaml").read_text()
    assert "address: 10.20.30.170\n" in text and "board: esp-thread-br-v1.2" in text
    assert store.secrets()["otbr_wifi_ssid"] == "home"
    card = c.get("/api/devices/otbr").json
    assert not card["valid"]  # placeholder key must be replaced
    assert card["last_build"]["id"] == "20261223-080645"
    assert migrate.run() == []


def test_version_is_calendar_versioned():
    assert re.fullmatch(r"\d{4}\.(0[1-9]|1[0-2])\.\d+", app_mod.VERSION)


def test_build_version_is_release_and_idf(client, monkeypatch):
    c, _, _ = client
    c.put("/api/secrets/x4_ota_key", json={"generate": True})
    c.post("/api/devices", json={"name": "x4"})
    _, device, _ = app_mod.load_device("x4")

    class NoThread:
        def __init__(self, *a, **k): pass
        def start(self): pass
    monkeypatch.setattr(app_mod.threading, "Thread", NoThread)
    meta = app_mod.start_build(device, "download")
    assert meta["version"] == f"{app_mod.VERSION}-{device.idf_version}"
    assert not meta["version"].startswith(meta["id"])
    app_mod.build_lock.release()


def test_latest_deployed_goes_by_install_time():
    builds = [{"id": "c"}, {"id": "b", "deployed": "2026-12-23T10:00:00"}, {"id": "a", "deployed": "2026-12-23T11:00:00"}]
    assert app_mod.latest_deployed(builds)["id"] == "a"
    assert app_mod.latest_deployed([{"id": "c"}]) is None


def test_firmware_from_another_builder_release_is_outdated(monkeypatch):
    monkeypatch.setattr(app_mod, "VERSION", "2026.12.4")
    assert app_mod.firmware_release("2026.12.3-v6.1.1") == "2026.12.3"
    assert app_mod.firmware_outdated({"version": "2026.12.3-v6.1.1"})
    assert app_mod.firmware_outdated({"version": "20261223-213057-v6.1.1"})
    assert not app_mod.firmware_outdated({"version": "2026.12.4-v6.1.1"})
    assert not app_mod.firmware_outdated({"version": "2026.12.4-v5.5"})
    assert not app_mod.firmware_outdated(None)
    monkeypatch.setattr(app_mod, "VERSION", "dev")
    assert not app_mod.firmware_outdated({"version": "2026.12.3-v6.1.1"})


def test_builds_are_not_reused_across_builder_releases(client, monkeypatch):
    c, _, data = client
    c.put("/api/secrets/x5_ota_key", json={"generate": True})
    c.post("/api/devices", json={"name": "x5"})
    _, device, _ = app_mod.load_device("x5")
    monkeypatch.setattr(build_mod, "VERSION", "2026.12.3")
    _fake_build(data, "x5", "20261201-000000", "success", app_mod.device_inputs(device)["fingerprint"])
    assert app_mod.reusable_build(device)["id"] == "20261201-000000"
    monkeypatch.setattr(build_mod, "VERSION", "2026.12.4")
    assert app_mod.reusable_build(device) is None
