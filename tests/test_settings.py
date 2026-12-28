from pathlib import Path

from pytest import MonkeyPatch

from app.config.env import AppSettings
from app.config.settings import _database_from_url


def test_database_from_url_decodes_credentials_and_options() -> None:
    database_url = "postgresql://user:p%40ss%2Fword@db.example.com:5433/app_db?sslmode=require"
    expected_password = "p@ss/word"  # noqa: S105
    config = _database_from_url(database_url)

    assert config["ENGINE"] == "django.db.backends.postgresql"
    assert config["NAME"] == "app_db"
    assert config["USER"] == "user"
    assert config["PASSWORD"] == expected_password
    assert config["HOST"] == "db.example.com"
    assert config["PORT"] == "5433"
    assert config["OPTIONS"] == {"connect_timeout": 3, "sslmode": "require"}


def test_local_dev_defaults_to_docs_unless_explicitly_disabled(monkeypatch: MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DOCS_ENABLED", raising=False)
    monkeypatch.delenv("DOCS_DEV_DEFAULT", raising=False)
    assert AppSettings().docs_enabled is False
    monkeypatch.setenv("DOCS_DEV_DEFAULT", "true")
    assert AppSettings().docs_enabled is True
    (tmp_path / ".env").write_text("DOCS_ENABLED=false\n")
    assert AppSettings().docs_enabled is False
    monkeypatch.setenv("DOCS_ENABLED", "true")
    assert AppSettings().docs_enabled is True
