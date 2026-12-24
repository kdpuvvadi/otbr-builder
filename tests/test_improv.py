"""The firmware's Improv serial constants match the spec (https://www.improv-wifi.com/serial/)."""
import re

from otbr_builder import paths

SOURCE = paths.SOURCES / "components" / "otbr_improv" / "src" / "otbr_improv.c"
SPEC = {
    "IMPROV_VERSION": 0x01,
    "TYPE_CURRENT_STATE": 0x01, "TYPE_ERROR_STATE": 0x02, "TYPE_RPC_COMMAND": 0x03, "TYPE_RPC_RESULT": 0x04,
    "STATE_READY": 0x02, "STATE_PROVISIONING": 0x03, "STATE_PROVISIONED": 0x04,
    "ERROR_NONE": 0x00, "ERROR_INVALID_RPC": 0x01, "ERROR_UNKNOWN_RPC": 0x02, "ERROR_UNABLE_TO_CONNECT": 0x03,
    "ERROR_UNKNOWN": 0xFF,
    "CMD_WIFI_SETTINGS": 0x01, "CMD_GET_CURRENT_STATE": 0x02, "CMD_GET_DEVICE_INFO": 0x03,
    "CMD_GET_WIFI_NETWORKS": 0x04,
}


def defines():
    return {m[1]: int(m[2], 16) for m in re.finditer(r"^#define (\w+) (0x[0-9A-Fa-f]+)$", SOURCE.read_text(), re.M)}


def frame(packet_type, data):
    body = b"IMPROV" + bytes([1, packet_type, len(data)]) + data
    return body + bytes([sum(body) % 256])


def test_constants_match_the_spec():
    found = defines()
    assert {k: found.get(k) for k in SPEC} == SPEC
    assert '#define HEADER "IMPROV"' in SOURCE.read_text()


def test_wifi_settings_frame_fits_the_parser_limits():
    ssid, password = b"x" * 32, b"p" * 63
    data = bytes([SPEC["CMD_WIFI_SETTINGS"], 2 + len(ssid) + len(password), len(ssid)]) + ssid + bytes(
        [len(password)]) + password
    packet = frame(SPEC["TYPE_RPC_COMMAND"], data)
    assert len(packet) <= 6 + 3 + 255 + 1
    assert packet[-1] == sum(packet[:-1]) % 256
