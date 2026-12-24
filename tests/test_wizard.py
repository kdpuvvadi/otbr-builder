import os
import pytest

from otbr_builder import config, store, wizard


@pytest.fixture
def ctx():
    return wizard.Context(existing={"taken"}, secrets={}, releases=["v6.1.1", "v6.0", "v5.5.4", "v5.4.1"])


@pytest.fixture
def tmp_config(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "CONFIG", tmp_path)
    return tmp_path


PRESET_ANSWERS = {"name": "living", "address": "10.20.30.170", "board": "esp-thread-br-v1.2",
                  "wifi_ssid": "home", "wifi_password": "supersecret"}


def ids(qs):
    return [q["id"] for q in qs]


def test_preset_path_questions(ctx):
    qs, _ = wizard.visible(PRESET_ANSWERS, ctx)
    assert "rcp_chip" not in ids(qs) and "reset_pin" not in ids(qs)
    assert ids(qs)[:3] == ["name", "address", "board"]


def test_preset_yaml_validates(ctx):
    text, updates, key = wizard.generate(PRESET_ANSWERS, ctx)
    assert "board: esp-thread-br-v1.2" in text
    assert updates["living_wifi_ssid"] == "home" and updates["living_ota_key"] == key and len(key) == 64
    device, issues = config.validate(text, updates)
    assert device and not [i for i in issues if i["level"] == "error"]
    assert device.board.host_rx_pin == 17


def test_diy_path(ctx):
    answers = {**PRESET_ANSWERS, "board": "custom", "rcp_chip": "esp32c6", "wifi_skip": True}
    qs, a = wizard.visible(answers, ctx)
    assert {"host_chip", "flash_size", "rcp_chip", "reset_pin", "host_tx_pin", "rcp_uart", "baud_rate"} <= set(ids(qs))
    assert "wifi_ssid" not in ids(qs)
    assert (a["reset_pin"], a["boot_pin"], a["host_tx_pin"], a["host_rx_pin"]) == (7, 8, 5, 4)
    text, updates, _ = wizard.generate(answers, ctx)
    device, issues = config.validate(text, updates)
    assert device, issues
    assert device.board.rcp_chip == "esp32c6" and device.wifi_ssid == ""


def test_used_pins_disabled(ctx):
    answers = {**PRESET_ANSWERS, "board": "custom", "reset_pin": 10}
    qs, _ = wizard.visible(answers, ctx)
    boot = next(q for q in qs if q["id"] == "boot_pin")
    assert next(c for c in boot["choices"] if c["value"] == 10)["disabled"]
    assert all(c["value"] not in range(26, 33) for c in boot["choices"])  # SPI flash pins hidden
    assert next(c for c in boot["choices"] if c["value"] == 0)["warn"]  # strapping


def test_idf_filtered_by_chip(ctx):
    answers = {**PRESET_ANSWERS, "board": "custom", "rcp_chip": "esp32c5"}
    qs, _ = wizard.visible(answers, ctx)
    idf = next(q for q in qs if q["id"] == "idf_version")
    values = [c["value"] for c in idf["choices"]]
    assert values[0] == "recommended" and "v5.5.4" in values and "v5.4.1" not in values


def test_invalid_answer_reset_with_note(ctx):
    answers = {**PRESET_ANSWERS, "board": "custom", "rcp_chip": "esp32s31", "idf_version": "v6.0"}
    qs, a = wizard.visible(answers, ctx)
    idf = next(q for q in qs if q["id"] == "idf_version")
    assert idf["note"] and a["idf_version"] == "recommended"


def test_invalid_answers_rejected(ctx):
    errs, _ = wizard.check({**PRESET_ANSWERS, "name": "Bad Name"}, ctx)
    assert "name" in errs
    errs, _ = wizard.check({**PRESET_ANSWERS, "name": "taken"}, ctx)
    assert "already exists" in errs["name"]
    errs, _ = wizard.check({**PRESET_ANSWERS, "wifi_password": "short"}, ctx)
    assert "wifi_password" in errs
    errs, _ = wizard.check({**PRESET_ANSWERS, "ota_mode": "paste", "ota_key": "x"}, ctx)
    assert "ota_key" in errs
    errs, _ = wizard.check({**PRESET_ANSWERS, "mark_valid_after": "soon"}, ctx)
    assert "mark_valid_after" in errs


def test_existing_key_kept(ctx):
    ctx.secrets = {"living_ota_key": "k" * 40}
    qs, a = wizard.visible(PRESET_ANSWERS, ctx)
    assert a["ota_mode"] == "existing"
    _, updates, key = wizard.generate(PRESET_ANSWERS, ctx)
    assert key is None and "living_ota_key" not in updates


def test_finish_writes_files(ctx, tmp_config):
    (tmp_config / "secrets.yaml").write_text("# my secrets\nother: \"x\"\n")
    done = wizard.finish(PRESET_ANSWERS, ctx)
    assert (tmp_config / "living.yaml").read_text() == done["yaml"]
    secrets_text = (tmp_config / "secrets.yaml").read_text()
    assert secrets_text.startswith("# my secrets\nother: \"x\"\n")
    assert store.secrets()["living_ota_key"] == done["generated_key"]
    if os.name != "nt":  # Windows has no owner-only file mode
        assert oct((tmp_config / "secrets.yaml").stat().st_mode & 0o777) == "0o600"
