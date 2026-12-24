import json
import sys
import textwrap

import pytest

from otbr_builder import build, cli, console, ota, paths, project, usb, wizard

YAML = """\
otbr:
  name: living-room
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
SECRETS = 'wifi_ssid: "home"\nwifi_password: "supersecret"\nk: "' + "k" * 40 + '"\n'

# Stands in for firmware.py: writes the OTA image and the flash parts.
FAKE_BUILD = textwrap.dedent("""\
    import json, pathlib, sys
    out = pathlib.Path(sys.argv[1])
    print("== fake build")
    (out / "ota_with_rcp_image").write_bytes(b"image")
    (out / "bootloader.bin").write_bytes(b"b")
    (out / "flash_parts.json").write_text(json.dumps([{"path": "bootloader.bin", "offset": 0}]))
""")


@pytest.fixture(autouse=True)
def releases(monkeypatch):
    monkeypatch.setattr(project.idf_releases, "releases", lambda: ["v6.1.1", "v5.5.1"])
    for name in ("CONFIG", "DATA", "IDF_ROOT"):
        monkeypatch.setattr(paths, name, getattr(paths, name))


@pytest.fixture
def device_file(tmp_path):
    (tmp_path / "secrets.yaml").write_text(SECRETS)
    file = tmp_path / "living-room.yaml"
    file.write_text(YAML)
    return file


@pytest.fixture
def fake_build(tmp_path, monkeypatch):
    """Builds run a tiny script instead of firmware.py; returns the list of commands it was started with."""
    script = tmp_path / "fake_build.py"
    script.write_text(FAKE_BUILD)
    started = []

    def command(out, meta):
        started.append(meta)
        return [sys.executable, str(script), str(out)]

    monkeypatch.setattr(build, "build_command", command)
    return started


# ---------- project ----------

def test_project_layout_and_issues(device_file):
    found = project.load(device_file)
    assert found.device.name == "living-room" and not found.errors
    assert found.root == device_file.parent / ".esp-otbr-builder" / "living-room"
    device_file.write_text(YAML.replace("living-room", "other"))
    found = project.load(device_file)
    assert found.device is None and "must match the file name" in found.errors[0]["message"]
    assert project.describe_issue(found, found.errors[0]).startswith("living-room.yaml:2:1: error:")


def test_project_rejects_missing_files_and_other_extensions(tmp_path):
    with pytest.raises(project.ProjectError, match="does not exist"):
        project.load(tmp_path / "nope.yaml")
    other = tmp_path / "x.yml"
    other.write_text(YAML)
    with pytest.raises(project.ProjectError, match=r"\.yaml"):
        project.load(other)


def test_project_reports_unreadable_secrets(device_file):
    (device_file.parent / "secrets.yaml").write_text("a: [1\n")
    with pytest.raises(project.ProjectError, match="secrets.yaml"):
        project.load(device_file)


# ---------- validate ----------

def test_validate_a_good_config(device_file, capsys):
    assert cli.main(["validate", str(device_file)]) == 0
    assert "living-room.yaml: valid" in capsys.readouterr().out


def test_validate_prints_issues_with_line_numbers(device_file, capsys):
    device_file.write_text(YAML.replace("v6.1.1", "v1.0"))
    assert cli.main(["validate", str(device_file)]) == 1
    captured = capsys.readouterr()
    assert "living-room.yaml:" in captured.err and "error" in captured.err and "error(s)" in captured.out


def test_validate_without_secrets_says_which_one_is_missing(device_file, capsys):
    (device_file.parent / "secrets.yaml").unlink()
    assert cli.main(["validate", str(device_file)]) == 1
    assert "wifi_ssid" in capsys.readouterr().err


def test_a_missing_file_is_one_line(capsys):
    assert cli.main(["validate", "nope.yaml"]) == 1
    assert capsys.readouterr().err.startswith("error: ")


# ---------- wizard ----------

def test_wizard_names_the_device_after_the_file(tmp_path, monkeypatch, capsys):
    seen = {}
    monkeypatch.setattr(wizard, "cli", lambda name=None: seen.update(name=name, config=paths.CONFIG) or 0)
    assert cli.main(["wizard", str(tmp_path / "kitchen.yaml")]) == 0
    assert seen == {"name": "kitchen", "config": tmp_path.resolve()}
    assert "esp-otbr-builder validate" in capsys.readouterr().out


@pytest.mark.parametrize("name", ["Kitchen.yaml", "kitchen.yml", "my_router.yaml"])
def test_wizard_refuses_bad_file_names(tmp_path, name, capsys):
    assert cli.main(["wizard", str(tmp_path / name)]) == 1
    assert capsys.readouterr().err.startswith("error: ")


def test_wizard_does_not_overwrite(device_file, capsys):
    assert cli.main(["wizard", str(device_file)]) == 1
    assert "already exists" in capsys.readouterr().err


def test_wizard_cli_refuses_a_bad_name_before_asking_anything(tmp_path, monkeypatch, capsys):
    paths.configure(config=tmp_path)
    monkeypatch.setattr(wizard.idf_releases, "releases", lambda: ["v6.1.1"])
    monkeypatch.setattr("builtins.input", lambda *_a: pytest.fail("no question expected"))
    assert wizard.cli("Bad Name") == 1
    assert "!" in capsys.readouterr().out


# ---------- build ----------

def test_build_runs_once_and_then_reuses(device_file, fake_build, capsys):
    assert cli.main(["build", str(device_file)]) == 0
    out = capsys.readouterr().out
    assert "== Building" in out and "== fake build" in out and len(fake_build) == 1
    root = device_file.parent / ".esp-otbr-builder" / "living-room"
    assert len(list(root.glob("*/ota_with_rcp_image"))) == 1
    assert cli.main(["build", str(device_file)]) == 0
    assert "Reusing build" in capsys.readouterr().out and len(fake_build) == 1
    assert cli.main(["build", str(device_file), "--force", "--rebuild-rcp"]) == 0
    assert len(fake_build) == 2 and fake_build[1]["rebuild_rcp"] is True


def test_build_failure_points_at_the_log(device_file, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(build, "build_command", lambda out, meta: [sys.executable, "-c", "raise SystemExit(3)"])
    assert cli.main(["build", str(device_file)]) == 1
    assert "build.log" in capsys.readouterr().err


def test_build_refuses_a_config_with_errors(device_file, fake_build, capsys):
    device_file.write_text(YAML.replace("v6.1.1", "v1.0"))
    assert cli.main(["build", str(device_file)]) == 1
    assert fake_build == [] and "has errors" in capsys.readouterr().err


# ---------- flash ----------

def test_flash_over_usb_writes_the_build_parts(device_file, fake_build, monkeypatch, capsys):
    calls = {}
    monkeypatch.setattr(usb, "candidate_ports", lambda: [("COM7", "ESP32-S3")])

    def flash(chip, parts, directory, echo, port, baud):
        calls.update(chip=chip, parts=parts, directory=directory, port=port, baud=baud)
        echo("writing")

    monkeypatch.setattr(usb, "flash", flash)
    assert cli.main(["flash", str(device_file)]) == 0
    assert calls["chip"] == "esp32s3" and calls["port"] == "COM7" and calls["baud"] == 460800
    assert calls["parts"] == [{"path": "bootloader.bin", "offset": 0}] and (calls["directory"] / "ota_with_rcp_image").exists()
    assert "Flashed" in capsys.readouterr().out
    meta = build.load_meta(device_file.parent / ".esp-otbr-builder" / "living-room", calls["directory"].name)
    assert meta["deployed"]


def test_flash_over_usb_uses_the_named_port_and_reports_problems(device_file, fake_build, monkeypatch, capsys):
    monkeypatch.setattr(usb, "flash", lambda *a: (_ for _ in ()).throw(usb.UsbError("esptool exited with 2")))
    assert cli.main(["flash", str(device_file), "--device", "COM3", "--baud", "115200"]) == 1
    assert "esptool exited with 2" in capsys.readouterr().err


def test_flash_ota_installs_over_the_network(device_file, fake_build, monkeypatch, capsys):
    seen = {}

    def install(target, key, image, version, log, **_):
        seen.update(target=target, key=key, image=image.read_bytes(), version=version)
        log("Uploading")
        return "Done: router runs it"

    monkeypatch.setattr(ota, "install", install)
    assert cli.main(["flash", str(device_file), "--ota"]) == 0
    assert seen["target"] == "http://10.20.30.170:8081" and seen["key"] == "k" * 40 and seen["image"] == b"image"
    assert "== Done: router runs it" in capsys.readouterr().out
    root = device_file.parent / ".esp-otbr-builder" / "living-room"
    assert build.latest_deployed(build.all_builds(root))


def test_flash_ota_with_an_old_key_and_a_failed_update(device_file, fake_build, monkeypatch, capsys):
    keys = []
    monkeypatch.setattr(ota, "install", lambda target, key, *a, **k: keys.append(key) or "Failed: router reported x")
    assert cli.main(["flash", str(device_file), "--ota", "--key", "o" * 40]) == 1
    assert keys == ["o" * 40]
    root = device_file.parent / ".esp-otbr-builder" / "living-room"
    assert build.latest_deployed(build.all_builds(root)) is None


def test_flash_ota_needs_an_address_and_a_valid_key(device_file, fake_build, capsys):
    device_file.write_text(YAML.replace("  address: 10.20.30.170\n", ""))
    assert cli.main(["flash", str(device_file), "--ota"]) == 1
    assert "otbr.address" in capsys.readouterr().err and fake_build == []
    device_file.write_text(YAML)
    assert cli.main(["flash", str(device_file), "--ota", "--key", "short"]) == 1
    assert "OTA key" in capsys.readouterr().err


def test_flash_ota_errors_from_the_router_are_one_line(device_file, fake_build, monkeypatch, capsys):
    monkeypatch.setattr(ota, "install", lambda *a, **k: (_ for _ in ()).throw(ota.OtaError("offline", "router down")))
    assert cli.main(["flash", str(device_file), "--ota"]) == 1
    assert "error: router down" in capsys.readouterr().err


def test_usb_and_ota_are_exclusive(device_file):
    with pytest.raises(SystemExit):
        cli.main(["flash", str(device_file), "--ota", "--device", "COM3"])


# ---------- adopt ----------

def test_adopt_locks_the_router_with_the_config_key(device_file, monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(ota, "adopt", lambda target, key, current: calls.append((target, key, current)) or "locked")
    assert cli.main(["adopt", str(device_file), "--key", "o" * 40]) == 0
    assert calls == [("http://10.20.30.170:8081", "k" * 40, "o" * 40)]
    assert "living-room: locked" in capsys.readouterr().out


def test_adopt_needs_a_key_and_an_address_and_reports_router_errors(device_file, monkeypatch, capsys):
    device_file.write_text(YAML.replace("ota:\n  key: !secret k\n", ""))
    assert cli.main(["adopt", str(device_file)]) == 1
    assert "ota.key" in capsys.readouterr().err
    device_file.write_text(YAML.replace("  address: 10.20.30.170\n", ""))
    assert cli.main(["adopt", str(device_file)]) == 1
    assert "otbr.address" in capsys.readouterr().err
    device_file.write_text(YAML)
    monkeypatch.setattr(ota, "adopt", lambda *a: (_ for _ in ()).throw(ota.OtaError("unauthorized", "other key")))
    assert cli.main(["adopt", str(device_file)]) == 1
    assert "error: other key (--key)" in capsys.readouterr().err


# ---------- logs ----------

def test_logs_follow_the_router_and_stop_on_ctrl_c(device_file, monkeypatch, capsys):
    def follow(url, key, write, note, **_):
        assert url == "http://10.20.30.170:8081" and key == "k" * 40
        write("I (1) ok\nE (2) bad\npartial")
        write(" line\n")
        raise KeyboardInterrupt

    monkeypatch.setattr(ota, "follow_log", follow)
    assert cli.main(["logs", str(device_file), "--no-color"]) == 0
    assert capsys.readouterr().out.splitlines()[1:4] == ["I (1) ok", "E (2) bad", "partial line"]


def test_logs_explain_what_to_do_when_the_firmware_has_no_log(device_file, monkeypatch, capsys):
    monkeypatch.setattr(ota, "follow_log", lambda *a, **k: (_ for _ in ()).throw(ota.OtaError("unsupported", "no log")))
    assert cli.main(["logs", str(device_file)]) == 1
    assert "--device" in capsys.readouterr().err


def test_logs_read_a_serial_port(monkeypatch, capsys):
    monkeypatch.setattr(usb, "read_serial", lambda port, write, baud: write(f"I (1) {port} {baud}\n"))
    assert cli.main(["logs", "--device", "COM9", "--baud", "9600", "--no-color"]) == 0
    assert "I (1) COM9 9600" in capsys.readouterr().out


def test_logs_need_a_file_or_a_port(capsys):
    assert cli.main(["logs"]) == 1
    assert "--device" in capsys.readouterr().err


# ---------- console ----------

def test_log_lines_are_coloured_by_level():
    assert console.log_line("E (1) x", True) == f"{console.RED}E (1) x{console.RESET}"
    assert console.log_line("W (1) x", True).startswith(console.YELLOW)
    assert console.log_line("I (1) x", True) == "I (1) x"
    assert console.log_line("D (1) x", True).startswith(console.DIM)
    assert console.log_line("--- note", True).startswith(console.BOLD)
    assert console.log_line("\x1b[0;31mE (1) x\x1b[0m", False) == "E (1) x"


def test_line_splitter_keeps_partial_lines():
    splitter = console.LineSplitter()
    assert splitter.feed("a\nb") == ["a"] and splitter.feed("c\r\nd\n") == ["bc", "d"]


# ---------- usb ----------

def test_flash_command_lists_every_part(tmp_path):
    parts = [{"path": "bootloader.bin", "offset": 0}, {"path": "app.bin", "offset": 0x20000}]
    command = usb.flash_command("esp32s3", parts, tmp_path, "COM3", 921600)
    assert command[1:3] == ["-m", "esptool"] and command[command.index("--chip") + 1] == "esp32s3"
    assert command[command.index("--baud") + 1] == "921600" and command[command.index("--port") + 1] == "COM3"
    tail = command[command.index("write-flash") + 1:]
    assert tail == ["0x0", str(tmp_path / "bootloader.bin"), "0x20000", str(tmp_path / "app.bin")]
    assert "--port" not in usb.flash_command("esp32s3", parts, tmp_path)


def test_pick_port(monkeypatch):
    monkeypatch.setattr(usb, "candidate_ports", lambda: [])
    assert usb.pick_port("COM1") == "COM1"
    with pytest.raises(usb.UsbError, match="no ESP board"):
        usb.pick_port()
    monkeypatch.setattr(usb, "candidate_ports", lambda: [("COM4", "a"), ("COM5", "b")])
    with pytest.raises(usb.UsbError, match="COM4.*COM5"):
        usb.pick_port()
    monkeypatch.setattr(usb, "candidate_ports", lambda: [("COM4", "a")])
    assert usb.pick_port() == "COM4"


def test_flash_streams_esptool_output_and_reports_failure(tmp_path, monkeypatch):
    parts = [{"path": "a.bin", "offset": 0}]
    script = "import sys; print('Writing at 0x0'); sys.exit(int(sys.argv[1]))"
    for code, ok in (("0", True), ("2", False)):
        monkeypatch.setattr(usb, "flash_command", lambda *a, code=code: [sys.executable, "-c", script, code])
        lines = []
        if ok:
            usb.flash("esp32s3", parts, tmp_path, lines.append)
            assert "Writing at 0x0" in lines
        else:
            with pytest.raises(usb.UsbError, match="exited with 2"):
                usb.flash("esp32s3", parts, tmp_path, lines.append)
    with pytest.raises(usb.UsbError, match="no flash parts"):
        usb.flash("esp32s3", [], tmp_path, print)


def test_read_serial_passes_text_until_stopped(monkeypatch):
    import serial

    class FakePort:
        def __init__(self, port, baud, timeout):
            self.chunks = [b"I (1) hi\n", b"\xff"]
            self.in_waiting = 0
            self.closed = False

        def read(self, _n):
            return self.chunks.pop(0) if self.chunks else b""

        def close(self):
            self.closed = True

    ports = []
    monkeypatch.setattr(serial, "Serial", lambda *a, **k: ports.append(FakePort(*a, **k)) or ports[-1])
    got = []
    usb.read_serial("COM1", got.append, 115200, stop=lambda: not ports[0].chunks)
    assert got[0] == "I (1) hi\n" and ports[0].closed

    def refuse(*_a, **_k):
        raise serial.SerialException("busy")

    monkeypatch.setattr(serial, "Serial", refuse)
    with pytest.raises(usb.UsbError, match="could not open COM1"):
        usb.read_serial("COM1", got.append)


def test_flash_command_takes_the_parts_a_build_wrote(tmp_path):
    directory = tmp_path / "20261201-000000"
    directory.mkdir()
    (directory / "flash_parts.json").write_text(json.dumps([{"path": "a.bin", "offset": 4096}]))
    parts = build.flash_parts(tmp_path, directory.name)
    assert usb.flash_command("esp32c6", parts, directory)[-2:] == ["0x1000", str(directory / "a.bin")]
