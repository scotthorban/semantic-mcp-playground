"""Unit tests for data_ingestion.config."""

import pytest

from data_ingestion.config import DbSettings, WikidataSettings


class TestDbSettings:
    """Tests for DbSettings."""

    def test_defaults(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """With no DB_* env vars set, DbSettings should fall back to local-dev-friendly defaults."""
        for key in ("DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD", "DB_DATABASE"):
            monkeypatch.delenv(key, raising=False)

        settings = DbSettings()

        assert settings.host == "localhost"
        assert settings.port == 5432
        assert settings.user == "data_ingestion_user"
        assert settings.password.get_secret_value() == "data_ingestion_user"
        assert settings.database == "postgres"

    def test_env_var_overrides(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """DB_* env vars should override the defaults."""
        monkeypatch.setenv("DB_HOST", "remote-db.example.com")
        monkeypatch.setenv("DB_PORT", "6543")
        monkeypatch.setenv("DB_USER", "ingestion_user")
        monkeypatch.setenv("DB_PASSWORD", "super-secret")
        monkeypatch.setenv("DB_DATABASE", "analytics")

        settings = DbSettings()

        assert settings.host == "remote-db.example.com"
        assert settings.port == 6543
        assert settings.user == "ingestion_user"
        assert settings.password.get_secret_value() == "super-secret"
        assert settings.database == "analytics"

    def test_sqlalchemy_url_assembles_connection_string(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """sqlalchemy_url should build a psycopg-driver connection string from the individual settings."""
        monkeypatch.setenv("DB_HOST", "db-host")
        monkeypatch.setenv("DB_PORT", "5432")
        monkeypatch.setenv("DB_USER", "my_user")
        monkeypatch.setenv("DB_PASSWORD", "my_pass")
        monkeypatch.setenv("DB_DATABASE", "my_db")

        settings = DbSettings()

        assert settings.sqlalchemy_url == "postgresql+psycopg://my_user:my_pass@db-host:5432/my_db"


class TestWikidataSettings:
    """Tests for WikidataSettings."""

    def test_defaults(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """With no WIKIDATA_* env vars set, settings should fall back to sensible defaults."""
        for key in (
            "WIKIDATA_ENDPOINT_URL",
            "WIKIDATA_USER_AGENT",
            "WIKIDATA_TIMEOUT_SECONDS",
            "WIKIDATA_RETRY_ATTEMPTS",
            "WIKIDATA_RETRY_BACKOFF_SECONDS",
        ):
            monkeypatch.delenv(key, raising=False)

        settings = WikidataSettings()

        assert settings.endpoint_url == "https://query.wikidata.org/sparql"
        assert "semantic-mcp-playground" in settings.user_agent
        assert settings.timeout_seconds == 30.0
        assert settings.retry_attempts == 3
        assert settings.retry_backoff_seconds == 1.0

    def test_env_var_overrides(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """WIKIDATA_* env vars should override the defaults."""
        monkeypatch.setenv("WIKIDATA_ENDPOINT_URL", "https://example.org/sparql")
        monkeypatch.setenv("WIKIDATA_USER_AGENT", "my-agent/1.0")
        monkeypatch.setenv("WIKIDATA_TIMEOUT_SECONDS", "5.5")
        monkeypatch.setenv("WIKIDATA_RETRY_ATTEMPTS", "7")
        monkeypatch.setenv("WIKIDATA_RETRY_BACKOFF_SECONDS", "2.5")

        settings = WikidataSettings()

        assert settings.endpoint_url == "https://example.org/sparql"
        assert settings.user_agent == "my-agent/1.0"
        assert settings.timeout_seconds == 5.5
        assert settings.retry_attempts == 7
        assert settings.retry_backoff_seconds == 2.5
