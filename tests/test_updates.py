import pytest

from otbr_builder import updates


@pytest.fixture
def check(tmp_path, monkeypatch):
    monkeypatch.setattr(updates, "CACHE", tmp_path / "builder_release.json")
    monkeypatch.setattr(updates, "ENABLED", True)
    monkeypatch.setattr(updates, "VERSION", "2026.12.1")
    calls = []

    def set_latest(tag):
        def fetch():
            calls.append(tag)
            if isinstance(tag, Exception):
                raise tag
            return {"tag": tag, "url": f"https://example/{tag}", "published": None, "notes": ""}
        monkeypatch.setattr(updates, "_fetch", fetch)
    return set_latest, calls


def test_parse():
    assert updates.parse("v2026.12.1") == (2026, 12, 1)
    assert updates.parse("2027.01.10") > updates.parse("2026.12.9")
    assert updates.parse("dev") is None


def test_newer_release_is_an_update(check):
    set_latest, _ = check
    set_latest("v2026.12.2")
    s = updates.status()
    assert s["update_available"] and s["latest"] == "2026.12.2" and s["url"] == "https://example/v2026.12.2"


def test_same_or_older_release_is_not(check):
    set_latest, _ = check
    set_latest("v2026.12.1")
    assert not updates.status(force=True)["update_available"]
    set_latest("v2026.11.4")
    assert not updates.status(force=True)["update_available"]


def test_result_is_cached_until_forced(check):
    set_latest, calls = check
    set_latest("v2026.12.1")
    updates.status()
    set_latest("v2026.12.2")
    assert not updates.status()["update_available"] and len(calls) == 1
    assert updates.status(force=True)["update_available"] and len(calls) == 2


def test_offline_keeps_last_answer(check):
    set_latest, _ = check
    set_latest("v2026.12.2")
    updates.status()
    set_latest(OSError("offline"))
    s = updates.status(force=True)
    assert s["update_available"] and s["error"] == "offline"


def test_dev_build_never_offers_updates(check, monkeypatch):
    set_latest, _ = check
    monkeypatch.setattr(updates, "VERSION", "dev")
    set_latest("v2026.12.2")
    assert not updates.status()["update_available"]


def test_disabled(check, monkeypatch):
    set_latest, calls = check
    monkeypatch.setattr(updates, "ENABLED", False)
    assert updates.status() == {"enabled": False, "current": "2026.12.1", "update_available": False}
    assert not calls
