"""Unit tests for configuration models."""

import os
from pathlib import Path

import pytest
from pydantic import ValidationError

from semantic_query.config import DbSettings, LlmProvider, LlmSettings, SemanticLayerSettings


class TestDbSettings:
    """Test suite for DbSettings configuration model."""

    def test_loads_from_environment_variables(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("DB_HOST", "test-host")
        monkeypatch.setenv("DB_PORT", "5433")
        monkeypatch.setenv("DB_USER", "test-user")
        monkeypatch.setenv("DB_PASSWORD", "test-password")
        monkeypatch.setenv("DB_DATABASE", "test-database")

        settings = DbSettings()

        assert settings.host == "test-host"
        assert settings.port == 5433
        assert settings.user == "test-user"
        assert settings.password.get_secret_value() == "test-password"
        assert settings.database == "test-database"

    def test_uses_default_values_when_env_vars_not_set(self) -> None:
        # Create settings with clean environment (no DB_* vars)
        settings = DbSettings(
            _env_file=None,  # Disable .env file loading
        )

        assert settings.host == "localhost"
        assert settings.port == 5432
        assert settings.user == "mcp_user"
        assert settings.password.get_secret_value() == "mcp_user"
        assert settings.database == "postgres"

    def test_sqlalchemy_url_property_generates_correct_connection_string(self) -> None:
        settings = DbSettings(
            host="db-host",
            port=5433,
            user="db-user",
            password="db-pass",
            database="db-name",
            _env_file=None,
        )

        expected_url = "postgresql+psycopg://db-user:db-pass@db-host:5433/db-name"
        assert settings.sqlalchemy_url == expected_url

    def test_sqlalchemy_url_handles_special_characters_in_password(self) -> None:
        settings = DbSettings(
            host="localhost",
            port=5432,
            user="user",
            password="p@ss:word!",
            database="db",
            _env_file=None,
        )

        # Note: SQLAlchemy URL encoding is handled by SQLAlchemy itself when the URL is used
        # This test just verifies the string is constructed correctly
        assert "p@ss:word!" in settings.sqlalchemy_url

    def test_port_validation_rejects_invalid_values(self) -> None:
        with pytest.raises(ValidationError) as exc_info:
            DbSettings(
                host="localhost",
                port=-1,
                user="user",
                password="pass",
                database="db",
                _env_file=None,
            )

        # Pydantic should raise validation error for invalid port
        assert "port" in str(exc_info.value).lower()


class TestLlmSettings:
    """Test suite for LlmSettings configuration model."""

    def test_loads_from_environment_variables(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("LLM_PROVIDER", "anthropic")
        monkeypatch.setenv("LLM_API_KEY", "test-api-key")
        monkeypatch.setenv("LLM_MODEL", "claude-3-5-sonnet-20241022")
        monkeypatch.setenv("LLM_BASE_URL", "https://api.anthropic.com")
        monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "60.0")
        monkeypatch.setenv("LLM_MAX_RETRIES", "5")

        settings = LlmSettings()

        assert settings.provider == LlmProvider.ANTHROPIC
        assert settings.api_key is not None
        assert settings.api_key.get_secret_value() == "test-api-key"
        assert settings.model == "claude-3-5-sonnet-20241022"
        assert settings.base_url == "https://api.anthropic.com"
        assert settings.timeout_seconds == 60.0
        assert settings.max_retries == 5

    def test_validates_provider_enum_values(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("LLM_PROVIDER", "invalid-provider")
        monkeypatch.setenv("LLM_MODEL", "some-model")

        with pytest.raises(ValidationError) as exc_info:
            LlmSettings()

        error_str = str(exc_info.value)
        assert "provider" in error_str.lower()

    def test_accepts_valid_provider_enum_values(self, monkeypatch: pytest.MonkeyPatch) -> None:
        for provider in ["anthropic", "openai", "ollama"]:
            monkeypatch.setenv("LLM_PROVIDER", provider)
            monkeypatch.setenv("LLM_MODEL", "test-model")

            settings = LlmSettings()

            assert settings.provider.value == provider

    def test_defaults_for_timeout_and_max_retries(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("LLM_PROVIDER", "anthropic")
        monkeypatch.setenv("LLM_MODEL", "claude-3-5-sonnet-20241022")

        settings = LlmSettings()

        assert settings.timeout_seconds == 30.0
        assert settings.max_retries == 3

    def test_api_key_is_optional(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("LLM_PROVIDER", "ollama")
        monkeypatch.setenv("LLM_MODEL", "llama3.3")

        settings = LlmSettings()

        assert settings.api_key is None

    def test_base_url_is_optional(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("LLM_PROVIDER", "anthropic")
        monkeypatch.setenv("LLM_MODEL", "claude-3-5-sonnet-20241022")

        settings = LlmSettings()

        assert settings.base_url is None


class TestSemanticLayerSettings:
    """Test suite for SemanticLayerSettings configuration model."""

    def test_loads_from_environment_variables(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("SEMANTIC_LAYER_PATH", "/custom/path/semantic_layer.yaml")

        settings = SemanticLayerSettings()

        assert settings.path == Path("/custom/path/semantic_layer.yaml")

    def test_default_path_resolution(self) -> None:
        settings = SemanticLayerSettings(_env_file=None)

        assert settings.path == Path("semantic_layer.yaml")

    def test_path_is_converted_to_path_object(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("SEMANTIC_LAYER_PATH", "some/relative/path.yaml")

        settings = SemanticLayerSettings()

        assert isinstance(settings.path, Path)
        assert settings.path == Path("some/relative/path.yaml")


class TestEnvFileLoading:
    """Test suite for .env file loading across all settings models."""

    def test_db_settings_loads_from_env_file(self, tmp_path: Path) -> None:
        env_file = tmp_path / ".env"
        env_file.write_text(
            "DB_HOST=env-file-host\n"
            "DB_PORT=5434\n"
            "DB_USER=env-file-user\n"
            "DB_PASSWORD=env-file-password\n"
            "DB_DATABASE=env-file-database\n"
        )

        # Clear any existing DB_* environment variables
        for key in list(os.environ.keys()):
            if key.startswith("DB_"):
                del os.environ[key]

        settings = DbSettings(_env_file=str(env_file))

        assert settings.host == "env-file-host"
        assert settings.port == 5434
        assert settings.user == "env-file-user"
        assert settings.password.get_secret_value() == "env-file-password"
        assert settings.database == "env-file-database"

    def test_llm_settings_loads_from_env_file(self, tmp_path: Path) -> None:
        env_file = tmp_path / ".env"
        env_file.write_text("LLM_PROVIDER=openai\nLLM_API_KEY=env-file-key\nLLM_MODEL=gpt-4\n")

        # Clear any existing LLM_* environment variables
        for key in list(os.environ.keys()):
            if key.startswith("LLM_"):
                del os.environ[key]

        settings = LlmSettings(_env_file=str(env_file))

        assert settings.provider == LlmProvider.OPENAI
        assert settings.api_key is not None
        assert settings.api_key.get_secret_value() == "env-file-key"
        assert settings.model == "gpt-4"

    def test_semantic_layer_settings_loads_from_env_file(self, tmp_path: Path) -> None:
        env_file = tmp_path / ".env"
        env_file.write_text("SEMANTIC_LAYER_PATH=/env/file/path.yaml\n")

        # Clear any existing SEMANTIC_LAYER_* environment variables
        for key in list(os.environ.keys()):
            if key.startswith("SEMANTIC_LAYER_"):
                del os.environ[key]

        settings = SemanticLayerSettings(_env_file=str(env_file))

        assert settings.path == Path("/env/file/path.yaml")

    def test_environment_variables_override_env_file(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        env_file = tmp_path / ".env"
        env_file.write_text("DB_HOST=env-file-host\n")

        monkeypatch.setenv("DB_HOST", "override-host")

        settings = DbSettings(_env_file=str(env_file))

        # Environment variable should take precedence over .env file
        assert settings.host == "override-host"
