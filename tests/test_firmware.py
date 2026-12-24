import io
import json
import os
import stat
import sys
import tarfile
import zipfile

import pytest

from otbr_builder import firmware

PATCH = """\
diff --git a/examples/app/main.c b/examples/app/main.c
index 9b14c62..cb5bec1 100644
--- a/examples/app/main.c
+++ b/examples/app/main.c
@@ -1,2 +1,2 @@
 int a;
-int b;
+int c;
"""


def write(path, text="x", mtime=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    if mtime:
        os.utime(path, (mtime, mtime))
    return path


def test_put_writes_only_on_change(tmp_path):
    target = tmp_path / "f"
    assert firmware.put(target, "a\n") is True
    os.utime(target, (1000, 1000))
    assert firmware.put(target, "a\n") is False and int(target.stat().st_mtime) == 1000
    assert firmware.put(target, "b\n", 0o600) is True and target.read_text() == "b\n"
    assert not list(tmp_path.glob("*.tmp"))


def test_sync_tree_copies_changes_deletes_extras_and_keeps_build_outputs(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst"
    write(src / "examples/app/main.c", "new", 2000)
    write(src / "examples/app/sub/a.txt", "a", 2000)
    write(src / "README", "r", 2000)
    write(dst / "examples/app/main.c", "old", 1000)
    write(dst / "stale.txt")
    write(dst / "stale_dir/x.txt")
    write(dst / "examples/app/build/out.o", "object")
    write(dst / "examples/app/sdkconfig", "config")
    keep = ("examples/*/build", "examples/*/sdkconfig")
    firmware.sync_tree(src, dst, keep)
    assert (dst / "examples/app/main.c").read_text() == "new"
    assert (dst / "examples/app/sub/a.txt").read_text() == "a" and (dst / "README").is_file()
    assert not (dst / "stale.txt").exists() and not (dst / "stale_dir").exists()
    assert (dst / "examples/app/build/out.o").read_text() == "object"
    assert (dst / "examples/app/sdkconfig").read_text() == "config"


def test_sync_tree_leaves_unchanged_files_alone(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst"
    write(src / "f", "same", 2000)
    firmware.sync_tree(src, dst)
    os.utime(dst / "f", (2000, 2000))
    before = (dst / "f").stat().st_mtime_ns
    firmware.sync_tree(src, dst)
    assert (dst / "f").stat().st_mtime_ns == before


def test_sync_tree_replaces_a_file_with_a_directory(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst"
    write(src / "x/y.txt", "y")
    write(dst / "x", "was a file")
    firmware.sync_tree(src, dst)
    assert (dst / "x/y.txt").read_text() == "y"


def test_unzip_keeps_the_executable_bit(tmp_path):
    archive = tmp_path / "a.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("top/", "")
        script = zipfile.ZipInfo("top/install.sh")
        script.external_attr = (stat.S_IFREG | 0o755) << 16
        z.writestr(script, "#!/bin/sh\n")
        z.writestr("top/data.txt", "d")
    firmware.unzip(archive, tmp_path / "out")
    assert (tmp_path / "out/top/data.txt").read_text() == "d"
    if os.name != "nt":
        assert os.access(tmp_path / "out/top/install.sh", os.X_OK)
        assert not os.access(tmp_path / "out/top/data.txt", os.X_OK)


def test_untar_strips_the_top_directory(tmp_path):
    archive = tmp_path / "a.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        for name, data in (("repo-abc/README", b"r"), ("repo-abc/dir/f.c", b"c")):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    firmware.untar_stripped(archive.as_uri(), tmp_path / "out")
    assert (tmp_path / "out/README").read_bytes() == b"r" and (tmp_path / "out/dir/f.c").read_bytes() == b"c"


def test_apply_patch(tmp_path):
    pytest.importorskip("patch_ng")
    write(tmp_path / "tree/examples/app/main.c", "int a;\nint b;\n")
    patch = write(tmp_path / "p.patch", PATCH)
    firmware.apply_patch(patch, tmp_path / "tree")
    assert (tmp_path / "tree/examples/app/main.c").read_text() == "int a;\nint c;\n"
    write(tmp_path / "tree/examples/app/main.c", "something else\nentirely\n")
    with pytest.raises(firmware.BuildError):
        firmware.apply_patch(patch, tmp_path / "tree")  # does not match the sources


def test_set_rcp_baud(tmp_path):
    header = write(tmp_path / "main/esp_ot_config.h", ".baud_rate = 460800,\n")
    firmware.set_rcp_baud(tmp_path, 921600)
    assert header.read_text() == ".baud_rate = 921600,\n"
    write(header, "nothing to change here\n")
    with pytest.raises(firmware.BuildError, match="baud"):
        firmware.set_rcp_baud(tmp_path, 921600)


def test_fetch_sources_downloads_once_and_patches_once(tmp_path, monkeypatch):
    pytest.importorskip("patch_ng")
    sources, data = tmp_path / "sources", tmp_path / "data"
    write(sources / "esp-thread-br.ref", "abc123\n")
    write(sources / "esp-thread-br.patch", PATCH)
    calls = []

    def fake_untar(url, dest):
        calls.append(url)
        write(dest / "examples/app/main.c", "int a;\nint b;\n")

    monkeypatch.setattr(firmware, "untar_stripped", fake_untar)
    patched = firmware.fetch_sources(sources, data)
    assert (patched / "examples/app/main.c").read_text() == "int a;\nint c;\n"
    assert firmware.fetch_sources(sources, data) == patched and len(calls) == 1
    assert calls[0].endswith("/tar.gz/abc123")
    # A new patch makes a new patched tree and removes the old one.
    write(sources / "esp-thread-br.patch", PATCH.replace("int c", "int d"))
    newer = firmware.fetch_sources(sources, data)
    assert newer != patched and not patched.exists() and len(calls) == 1


def test_build_host_pins_the_files_that_change_rarely(tmp_path, monkeypatch):
    """The first configure writes version.txt and sdkconfig.builder; a repeat leaves them untouched."""
    sources, data, out = tmp_path / "sources", tmp_path / "data", tmp_path / "out"
    write(sources / "components/otbr_ota/CMakeLists.txt")
    write(out / "ota_token", "k" * 40)
    patched = tmp_path / "patched"
    write(patched / "examples/basic_thread_border_router/sdkconfig.defaults", "A=1\n")
    inputs = {"device": "x1", "idf_version": "v6.1.1", "host_chip": "esp32s3", "project_ver": "2026.12.6-v6.1.1",
              "host_sdkconfig": ['CONFIG_EXAMPLE_WIFI_SSID="home"']}
    commands = []

    class FakeIdf:
        def idf_py(self, *args, extra_env=None, **_):
            commands.append((args[4:], extra_env))  # after -C <dir> -D <defaults>

    rcp = tmp_path / "rcp" / "ot_rcp"
    br = firmware.build_host(FakeIdf(), inputs, out, False, sources, data, rcp, patched)
    assert (br / "version.txt").read_text() == "2026.12.6-v6.1.1\n"
    builder_cfg = (br / "sdkconfig.builder").read_text()
    assert builder_cfg.startswith('CONFIG_RCP_SRC_DIR="') and '"home"' in builder_cfg and "\\" not in builder_cfg
    assert [c[0][0] for c in commands] == ["set-target", "reconfigure", "build"]
    assert "SOURCE_DATE_EPOCH" in commands[0][1] and commands[2][1] is None
    assert (data / "work/x1-v6.1.1/secrets/ota_token").read_text() == "k" * 40


def test_publish_redacts_the_wifi_password_and_lists_the_flash_parts(tmp_path):
    br, out = tmp_path / "br", tmp_path / "out"
    build = br / "build"
    out.mkdir()
    write(build / "ota_with_rcp_image", "image")
    write(build / "bootloader/bootloader.bin", "b")
    write(build / "app.bin", "a")
    write(build / "flasher_args.json", json.dumps(
        {"flash_files": {"0x10000": "app.bin", "0x0": "bootloader/bootloader.bin"}}))
    write(br / "sdkconfig", 'CONFIG_A=1\nCONFIG_EXAMPLE_WIFI_PASSWORD="secret"\n')
    firmware.publish(br, out)
    assert "secret" not in (out / "sdkconfig").read_text() and "<redacted>" in (out / "sdkconfig").read_text()
    assert json.loads((out / "flash_parts.json").read_text()) == [
        {"path": "bootloader.bin", "offset": 0}, {"path": "app.bin", "offset": 0x10000}]
    assert (out / "ota_with_rcp_image").read_text() == "image"


def test_idf_chips_are_installed_once(tmp_path, monkeypatch):
    """A fresh Idf downloads and installs; with the marker files in place it only activates."""
    calls = []
    monkeypatch.setattr(firmware.Idf, "idf_tools", lambda self, *a, **k: calls.append(a) or "")
    monkeypatch.setattr(firmware.Idf, "activate", lambda self: None)
    monkeypatch.setattr(firmware.Idf, "python_env_ok", lambda self: True)
    idf = firmware.Idf(tmp_path / "idf", "v6.1.1", ["esp32s3", "esp32h2", "esp32s3"], tmp_path / "tools")
    write(idf.path / ".otbr-installed")
    idf.install()
    assert calls[0] == ("install", "--targets", "esp32s3,esp32h2") and calls[1] == ("install-python-env",)
    assert calls[-1] == ("install", "cmake", "ninja")
    calls.clear()
    idf.install()
    assert calls == [("install", "cmake", "ninja")]


def test_idf_does_not_see_the_builders_packages(tmp_path, monkeypatch):
    """PYTHONPATH (the builder's site-packages when installed) would shadow IDF's pinned packages."""
    monkeypatch.setenv("PYTHONPATH", "/opt/app-venv/lib/python3.12/site-packages")
    assert "PYTHONPATH" not in firmware.Idf(tmp_path / "idf", "v6.1.1", ["esp32s3"]).env


def test_idf_repairs_a_python_env_that_drifted(tmp_path, monkeypatch):
    """An environment that misses packages or has them outside IDF's constraints is reinstalled."""
    calls, checks = [], iter([False, False, True])
    monkeypatch.setattr(firmware.Idf, "idf_tools", lambda self, *a, **k: calls.append(a) or "")
    monkeypatch.setattr(firmware.Idf, "activate", lambda self: None)
    monkeypatch.setattr(firmware.Idf, "python_env_ok", lambda self: next(checks))
    idf = firmware.Idf(tmp_path / "idf", "v6.1.1", ["esp32s3"], tmp_path / "tools")
    write(idf.path / ".otbr-installed")
    write(idf.path / ".otbr-targets", "esp32s3\n")
    idf.install()
    assert calls == [("install", "cmake", "ninja"), ("install-python-env",), ("install-python-env", "--reinstall")]


def test_run_streams_output_without_download_progress(capsys):
    code = "print('start'); print('37%'); print('  38.5% '); print('end')"
    firmware.run([sys.executable, "-c", code], dict(os.environ))
    assert capsys.readouterr().out == "start\nend\n"
    with pytest.raises(firmware.BuildError, match="exited with 3"):
        firmware.run([sys.executable, "-c", "raise SystemExit(3)"], dict(os.environ))
    with pytest.raises(firmware.BuildError, match="could not run"):
        firmware.run(["/no/such/program"], dict(os.environ))


def test_main_needs_its_folders(capsys, monkeypatch):
    monkeypatch.delenv("OTBR_DATA", raising=False)
    monkeypatch.delenv("OTBR_IDF_ROOT", raising=False)
    with pytest.raises(SystemExit):
        firmware.main(["inputs.json", "out"])
    assert "--data" in capsys.readouterr().err
