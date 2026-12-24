from otbr_builder import app, idf_releases, migrate, paths, store, updates


def test_configure_moves_every_module_that_derives_from_the_folders(tmp_path, monkeypatch):
    for module, name in ((paths, "CONFIG"), (paths, "DATA"), (paths, "IDF_ROOT"), (store, "CONFIG"),
                         (updates, "CACHE"), (idf_releases, "CACHE"), (idf_releases, "IDF_ROOT"),
                         (migrate, "BUILDS"), (migrate, "OLD_CONFIG"), (migrate, "OLD_ACTIVE_PUSH"),
                         (app, "BUILDS"), (app, "ACTIVE_PUSH_FILE")):
        monkeypatch.setattr(module, name, getattr(module, name))  # restored after the test
    paths.configure(config=tmp_path / "cfg", data=tmp_path / "data", idf_root=tmp_path / "idf")
    assert store.config_dir() == tmp_path / "cfg" and (tmp_path / "cfg").is_dir()
    assert app.BUILDS == tmp_path / "data" / "builds"
    assert app.ACTIVE_PUSH_FILE == tmp_path / "data" / "active_pushes.json"
    assert updates.CACHE == tmp_path / "data" / "builder_release.json"
    assert idf_releases.CACHE == tmp_path / "data" / "idf_releases.json"
    assert idf_releases.IDF_ROOT == tmp_path / "idf"
    assert migrate.BUILDS == tmp_path / "data" / "builds"
    assert migrate.OLD_CONFIG == tmp_path / "data" / "config.json"


def test_configure_changes_only_what_it_is_given(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "CONFIG", paths.CONFIG)
    monkeypatch.setattr(paths, "DATA", paths.DATA)
    before = paths.DATA
    paths.configure(config=tmp_path)
    assert paths.CONFIG == tmp_path and paths.DATA == before
