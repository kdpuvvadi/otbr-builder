import pytest

from otbr_builder import app, cli, paths


@pytest.fixture(autouse=True)
def restore_paths(monkeypatch):
    for name in ("CONFIG", "DATA", "IDF_ROOT"):
        monkeypatch.setattr(paths, name, getattr(paths, name))
    for module, name in ((app, "BUILDS"), (app, "ACTIVE_PUSH_FILE")):
        monkeypatch.setattr(module, name, getattr(module, name))


def test_version(capsys):
    assert cli.main(["version"]) == 0
    assert capsys.readouterr().out.strip() == paths.VERSION
    with pytest.raises(SystemExit) as stop:
        cli.main(["--version"])
    assert stop.value.code == 0 and paths.VERSION in capsys.readouterr().out


def test_no_command_prints_help(capsys):
    assert cli.main([]) == 2
    assert "dashboard" in capsys.readouterr().out


def test_dashboard_points_the_paths_at_its_arguments_and_starts(tmp_path, monkeypatch, capsys):
    started = {}
    monkeypatch.setattr(app, "main", lambda host, port: started.update(host=host, port=port))
    code = cli.main(["dashboard", str(tmp_path / "cfg"), "--data", str(tmp_path / "data"),
                     "--idf-root", str(tmp_path / "idf"), "--port", "9000", "--host", "127.0.0.1"])
    assert code == 0 and started == {"host": "127.0.0.1", "port": 9000}
    assert paths.CONFIG == tmp_path / "cfg" and (tmp_path / "cfg").is_dir()
    assert paths.DATA == tmp_path / "data" and paths.IDF_ROOT == tmp_path / "idf"
    assert app.BUILDS == tmp_path / "data" / "builds"
    assert "http://127.0.0.1:9000" in capsys.readouterr().out


def test_dashboard_needs_a_config_folder(capsys):
    with pytest.raises(SystemExit):
        cli.main(["dashboard"])
    assert "CONFIG_DIR" in capsys.readouterr().err


def test_home_can_be_moved_with_the_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("OTBR_HOME", str(tmp_path))
    assert paths.home() == tmp_path
    monkeypatch.delenv("OTBR_HOME")
    assert paths.home().name == "esp-otbr-builder"


def test_the_packaged_sources_are_where_the_build_expects_them():
    for name in ("esp-thread-br.ref", "esp-thread-br.patch", "idf.yaml"):
        assert (paths.SOURCES / name).is_file()
    assert (paths.SOURCES / "components" / "otbr_ota" / "CMakeLists.txt").is_file()
