import textwrap

import pytest

from otbr_builder import config

SECRETS = {"wifi_ssid": "home", "wifi_password": "supersecret", "otbr_key": "k" * 40}


def check(text, secrets=SECRETS, releases=None):
    return config.validate(textwrap.dedent(text), secrets, releases)


def errors(issues):
    return [i for i in issues if i["level"] == "error"]


def warnings(issues):
    return [i for i in issues if i["level"] == "warning"]


PRESET = """\
otbr:
  name: otbr-livingroom
  address: 10.20.30.170
board: esp-thread-br-v1.2
esp_idf:
  version: v6.1.1
  sdkconfig:
    CONFIG_LWIP_MAX_SOCKETS: 16
wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password
ota:
  key: !secret otbr_key
  mark_valid_after: 30s
thread:
  auto_start: true
"""

DIY = """\
otbr:
  name: diy
board:
  type: custom
  host: {chip: esp32s3, flash_size: 8MB}
  rcp:
    chip: esp32c6
    reset_pin: 7
    boot_pin: 8
  uart:
    host_tx_pin: 5
    host_rx_pin: 4
    baud_rate: 460800
ota:
  key: !secret otbr_key
"""


def test_good_preset():
    device, issues = check(PRESET)
    assert not errors(issues), issues
    assert device.board.host_chip == "esp32s3" and device.board.rcp_chip == "esp32h2"
    assert device.board.host_rx_pin == 17 and device.board.host_tx_pin == 18
    assert device.idf_version == "v6.1.1"
    assert device.mark_valid_after_s == 30
    assert device.ota_key_secret == "otbr_key"
    lines = config.host_sdkconfig(device)
    assert not any("PROJECT_VER" in line for line in lines)
    assert "CONFIG_PIN_TO_RCP_TX=17" in lines and "CONFIG_PIN_TO_RCP_RX=18" in lines
    assert "CONFIG_ESP_BR_BOARD_DEV_KIT=y" in lines
    assert 'CONFIG_EXAMPLE_WIFI_SSID="home"' in lines
    assert lines[-1] == "CONFIG_LWIP_MAX_SOCKETS=16"
    assert config.rcp_sdkconfig(device) == []


def test_good_diy_defaults():
    device, issues = check(DIY)
    assert not errors(issues), issues
    assert device.idf_version == "v6.1.1"  # recommended
    assert device.auto_start is True and device.mark_valid_after_s == 60
    lines = config.host_sdkconfig(device)
    assert "CONFIG_ESP_BR_C6_TARGET=y" in lines and "CONFIG_OTBR_RCP_TARGET_ESP32C6=y" in lines
    assert "CONFIG_OPENTHREAD_BR_SOFTAP_SETUP=y" in lines
    assert "CONFIG_OTBR_IMPROV=y" in lines and 'CONFIG_OTBR_DEVICE_NAME="diy"' in lines
    assert any(i["level"] == "info" and i["path"] == "wifi" and "Improv" in i["message"] for i in issues)


def test_improv_can_be_turned_off_and_needs_no_ssid():
    device, issues = check("otbr: {name: x}\nboard: esp-thread-br-v1.2\nwifi: {improv: false}\n")
    assert not errors(issues), issues
    assert "# CONFIG_OTBR_IMPROV is not set" in config.host_sdkconfig(device)
    _, issues = check("otbr: {name: x}\nboard: esp-thread-br-v1.2\nwifi: {password: supersecret}\n")
    assert any(i["path"] == "wifi.password" and "wifi.ssid" in i["message"] for i in errors(issues))


def test_no_ota_key_builds_an_open_image_with_a_warning():
    device, issues = check("otbr: {name: open}\nboard: esp-thread-br-v1.2\n")
    assert not errors(issues), issues
    assert device.ota_key == "" and device.ota_port == 8081 and device.mark_valid_after_s == 60
    assert any(w["path"] == "ota" and "anyone on your network" in w["message"] for w in warnings(issues))
    assert device.summary()["ota_key_sha256"] is None


def test_diy_from_base_with_override():
    device, issues = check("""\
    otbr: {name: x}
    board:
      type: custom
      base: esp32s3-devkitc+esp32h2-devkitm
      uart: {host_tx_pin: 10, host_rx_pin: 11}
    ota: {key: !secret otbr_key}
    """)
    assert not errors(issues), issues
    assert device.board.reset_pin == 7 and device.board.host_tx_pin == 10


def test_bad_gpio_reports_line():
    text = DIY.replace("reset_pin: 7", "reset_pin: 22")
    _, issues = check(text)
    errs = errors(issues)
    assert errs and "GPIO22 does not exist" in errs[0]["message"]
    assert errs[0]["line"] == 8


def test_flash_pin_rejected():
    _, issues = check(DIY.replace("boot_pin: 8", "boot_pin: 27"))
    assert any("SPI flash" in e["message"] for e in errors(issues))


def test_pin_conflict():
    _, issues = check(DIY.replace("host_tx_pin: 5", "host_tx_pin: 7"))
    assert any("already used" in e["message"] for e in errors(issues))


def test_strapping_warning():
    _, issues = check(DIY.replace("host_tx_pin: 5", "host_tx_pin: 0"))
    assert not errors(issues)
    assert any("strapping" in w["message"] for w in warnings(issues))


def test_idf_too_old_for_c5():
    text = DIY.replace("chip: esp32c6", "chip: esp32c5") + "esp_idf: {version: v5.4.1}\n"
    _, issues = check(text)
    msgs = [e["message"] for e in errors(issues)]
    assert any("older than the minimum" in m for m in msgs)
    assert any("ESP32-C5 needs ESP-IDF v5.5" in m for m in msgs)


def test_s31_needs_newer_idf_than_minimum():
    text = DIY.replace("chip: esp32c6", "chip: esp32s31") + "esp_idf: {version: v6.0}\n"
    _, issues = check(text)
    assert any("ESP32-S31 needs ESP-IDF v6.1" in e["message"] for e in errors(issues))


def test_unknown_release():
    _, issues = check(PRESET, releases={"v6.1.1"})
    assert not errors(issues)
    _, issues = check(PRESET.replace("v6.1.1", "v6.9.0"), releases={"v6.1.1"})
    assert any("not an ESP-IDF release" in e["message"] for e in errors(issues))


def test_preset_with_pins_is_error():
    _, issues = check(PRESET.replace("board: esp-thread-br-v1.2",
                                     "board:\n  base: esp-thread-br-v1.2\n  uart: {host_tx_pin: 1}"))
    assert errors(issues)


def test_unknown_board():
    _, issues = check(PRESET.replace("esp-thread-br-v1.2", "nope"))
    assert any("unknown board 'nope'" in e["message"] for e in errors(issues))


def test_bad_sdkconfig_key():
    _, issues = check(PRESET.replace("CONFIG_LWIP_MAX_SOCKETS", "LWIP_MAX_SOCKETS"))
    err = errors(issues)[0]
    assert "sdkconfig key" in err["message"] and err["line"] == 8


def test_managed_sdkconfig_warning():
    _, issues = check(PRESET.replace("CONFIG_LWIP_MAX_SOCKETS: 16", "CONFIG_PIN_TO_RCP_TX: 4"))
    assert not errors(issues)
    assert any("managed by the builder" in w["message"] for w in warnings(issues))


def test_missing_secret():
    _, issues = check(PRESET, secrets={})
    assert any("secret 'otbr_key' is not defined" in e["message"] for e in errors(issues))
    assert [e["path"] for e in errors(issues)].count("ota.key") == 1


def test_unknown_key_line():
    _, issues = check(PRESET.replace("thread:", "threads:"))
    err = errors(issues)[0]
    assert "unknown key 'threads'" in err["message"] and err["line"] == 15


def test_yaml_syntax_error():
    _, issues = check("otbr:\n  name: [x\n")
    assert errors(issues)[0]["message"].startswith("YAML syntax")


def test_rcp_custom_pins_warn_about_updates():
    text = DIY.replace("    baud_rate: 460800", "    rcp_tx_pin: 4\n    rcp_rx_pin: 5\n    baud_rate: 460800")
    device, issues = check(text)
    assert not errors(issues), issues
    assert any("ROM bootloader" in w["message"] for w in warnings(issues))
    assert config.rcp_sdkconfig(device)[:3] == ["CONFIG_OPENTHREAD_UART_PIN_MANUAL=y",
                                                "CONFIG_OPENTHREAD_UART_TX_PIN=4", "CONFIG_OPENTHREAD_UART_RX_PIN=5"]


def test_rcp_pin_above_ot_rcp_range():
    text = DIY.replace("    baud_rate: 460800", "    rcp_tx_pin: 26\n    rcp_rx_pin: 5\n    baud_rate: 460800")
    _, issues = check(text)
    assert any("ot_rcp only accepts" in e["message"] for e in errors(issues))


def test_build_inputs_cache_key_and_redaction():
    device, _ = check(PRESET)
    a = config.build_inputs(device, "v1", "ref", "src")
    b = config.build_inputs(device, "v2", "ref", "src")
    assert a["rcp_cache_key"] == b["rcp_cache_key"]
    assert a["fingerprint"] == b["fingerprint"]  # the version alone does not need a rebuild
    assert config.build_inputs(device, "v1", "ref", "src2")["fingerprint"] != a["fingerprint"]
    assert a["host_chip"] == "esp32s3" and a["rcp_chip"] == "esp32h2"
    red = config.redacted_inputs(a)
    assert 'CONFIG_EXAMPLE_WIFI_PASSWORD="<redacted>"' in red["host_sdkconfig"]
    device.ota_key = device.ota_key + "x"
    assert config.build_inputs(device, "v1", "ref", "src")["fingerprint"] != a["fingerprint"]
    device.rcp_sdkconfig = {"CONFIG_FOO": True}
    assert config.build_inputs(device, "v1", "ref", "src")["rcp_cache_key"] != a["rcp_cache_key"]


@pytest.mark.parametrize("value,expected", [(True, "CONFIG_X=y"), (False, "# CONFIG_X is not set"),
                                            (5, "CONFIG_X=5"), ("0x10", "CONFIG_X=0x10"), ('a"b', 'CONFIG_X="a\\"b"')])
def test_sdkconfig_line(value, expected):
    assert config.sdkconfig_line("CONFIG_X", value) == expected
