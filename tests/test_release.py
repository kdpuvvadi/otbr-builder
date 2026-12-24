import json

from otbr_builder import config, release


def test_list_prints_every_board(capsys):
    assert release.main(["--list"]) == 0
    assert json.loads(capsys.readouterr().out) == ["esp-thread-br-v1.2", "esp32s3-devkitc+esp32h2-devkitm"]


def test_names_for_files_and_web_tools():
    assert release.slug("esp32s3-devkitc+esp32h2-devkitm") == "esp32s3-devkitc-esp32h2-devkitm"
    assert release.chip_family("esp32s3") == "ESP32-S3" and release.chip_family("esp32") == "ESP32"


def test_generic_device_has_no_wifi_or_key_and_reports_the_softap_name():
    device = release.generic_device("esp-thread-br-v1.2")
    assert device.wifi_ssid == "" and device.ota_key == "" and device.improv
    lines = config.host_sdkconfig(device)
    assert "CONFIG_OPENTHREAD_BR_SOFTAP_SETUP=y" in lines and "CONFIG_OTBR_IMPROV=y" in lines
    assert lines[-1] == 'CONFIG_OTBR_DEVICE_NAME=""'


def test_package_merges_the_parts_and_writes_the_manifest(tmp_path):
    build_dir, out = tmp_path / "build", tmp_path / "out"
    build_dir.mkdir()
    (build_dir / "flash_parts.json").write_text(json.dumps([{"path": "bootloader.bin", "offset": 0},
                                                            {"path": "esp_ot_br.bin", "offset": 0x20000}]))
    commands = []

    class Done:
        returncode = 0

    def fake_run(command):
        commands.append(command)
        open(command[command.index("-o") + 1], "wb").write(b"image")
        return Done()

    device = release.generic_device("esp32s3-devkitc+esp32h2-devkitm")
    info = release.package("esp32s3-devkitc+esp32h2-devkitm", device, build_dir, out, "2026.12.8", run=fake_run)
    folder = out / "esp32s3-devkitc-esp32h2-devkitm"
    assert info["file"] == "otbr-esp32s3-devkitc-esp32h2-devkitm-2026.12.8.bin" and info["size"] == 5
    assert commands[0][commands[0].index("merge-bin") - 1] == "esp32s3"
    assert commands[0][-4:] == ["0x0", str(build_dir / "bootloader.bin"), "0x20000", str(build_dir / "esp_ot_br.bin")]
    manifest = json.loads((folder / "manifest.json").read_text())
    assert manifest["version"] == "2026.12.8" and manifest["new_install_improv_wait_time"] == 15
    assert manifest["builds"] == [{"chipFamily": "ESP32-S3", "parts": [{"path": info["file"], "offset": 0}]}]
    assert json.loads((folder / "board.json").read_text())["sha256"] == info["sha256"]


def test_index_puts_the_release_first_and_replaces_a_rerun(tmp_path):
    for board, slug in (("esp-thread-br-v1.2", "esp-thread-br-v1.2"),
                        ("esp32s3-devkitc+esp32h2-devkitm", "esp32s3-devkitc-esp32h2-devkitm")):
        (tmp_path / slug).mkdir()
        (tmp_path / slug / "board.json").write_text(json.dumps(
            {"board": board, "slug": slug, "title": board.upper(), "host_chip": "esp32s3", "idf_version": "v6.1.1"}))
    old = {"releases": [{"version": "2026.12.8", "boards": []}, {"version": "2026.12.7", "boards": []}]}
    index = release.update_index(old, tmp_path, "2026.12.8", "2026-12-24")
    assert [r["version"] for r in index["releases"]] == ["2026.12.8", "2026.12.7"]
    top = index["releases"][0]
    assert top["idf"] == "v6.1.1" and top["date"] == "2026-12-24"
    assert top["boards"][1] == {"id": "esp32s3-devkitc+esp32h2-devkitm", "title": "ESP32S3-DEVKITC+ESP32H2-DEVKITM",
                                "chip": "esp32s3",
                                "manifest": "2026.12.8/esp32s3-devkitc-esp32h2-devkitm/manifest.json"}


def test_a_dev_build_replaces_the_dev_entry_and_keeps_the_releases(tmp_path):
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / "board.json").write_text(json.dumps(
        {"board": "b", "slug": "b", "title": "B", "host_chip": "esp32s3", "idf_version": "v6.1.1"}))
    old = {"releases": [{"version": "2026.12.8", "boards": []}], "dev": {"version": "dev-old"}}
    index = release.update_index(old, tmp_path, "dev-abc1234", "2026-12-24", dev=True)
    assert index["releases"] == old["releases"]
    assert index["dev"]["version"] == "dev-abc1234" and index["dev"]["boards"][0]["manifest"] == "dev/b/manifest.json"
    assert release.update_index(index, tmp_path, "2026.12.9", "2026-12-25")["dev"] == index["dev"]


def test_index_command_creates_a_missing_file(tmp_path):
    (tmp_path / "b").mkdir()
    (tmp_path / "b" / "board.json").write_text(json.dumps(
        {"board": "b", "slug": "b", "title": "B", "host_chip": "esp32s3", "idf_version": "v6.1.1"}))
    index = tmp_path / "index.json"
    assert release.main(["--out", str(tmp_path), "--index", str(index), "--version", "2026.12.9"]) == 0
    assert json.loads(index.read_text())["releases"][0]["boards"][0]["manifest"] == "2026.12.9/b/manifest.json"
