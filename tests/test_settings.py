import pytest

from app.settings import load_settings


def test_settings_allow_only_local_mongodb_hosts(monkeypatch):
    monkeypatch.setenv("CHRONOSMATCH_MONGODB_URI", "mongodb://127.0.0.1:27017")
    monkeypatch.setenv("CHRONOSMATCH_MONGODB_DATABASE", "chronosmatch_test_safe")

    settings = load_settings()

    assert settings.mongodb_uri == "mongodb://127.0.0.1:27017"
    assert settings.mongodb_database == "chronosmatch_test_safe"

    monkeypatch.setenv("CHRONOSMATCH_MONGODB_URI", "mongodb://example.com:27017")
    with pytest.raises(ValueError, match="localhost"):
        load_settings()


@pytest.mark.parametrize("database", ["admin", "config", "local", "has space", "unsafe/name"])
def test_settings_reject_system_or_unsafe_database_names(monkeypatch, database):
    monkeypatch.setenv("CHRONOSMATCH_MONGODB_DATABASE", database)
    with pytest.raises(ValueError, match="safe application database"):
        load_settings()
