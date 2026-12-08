"""Environment-driven configuration for database connection, LLM client, and semantic layer.

Settings are intentionally split into three independent groups:

* `DbSettings` describes *where* gold-layer data is read from. It only knows about Postgres
  connection details, so pointing the MCP server at a different database is just a matter of
  overriding environment variables, no code changes required.
* `LlmSettings` describes *how* to talk to LLM providers (API keys, model selection, timeouts,
  retries), independent of where queries are executed.
* `SemanticLayerSettings` describes *what* schema context is provided to the LLM (the semantic
  layer YAML file path), independent of database connection or LLM provider.
"""

from enum import StrEnum
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class LlmProvider(StrEnum):
    """Supported LLM providers for text-to-SQL generation."""

    ANTHROPIC = "anthropic"
    OPENAI = "openai"
    OLLAMA = "ollama"


class DbSettings(BaseSettings):
    """Postgres connection settings, read from `DB_*` environment variables.

    The default user is `mcp_user`, a role with read-only access to the gold layer only
    (least-privilege). Override `DB_USER` and `DB_PASSWORD` to use a different role, e.g.
    `postgres` for administrative tasks outside the normal query pipeline.

    Attributes:
        host: Hostname or IP address of the Postgres server.
        port: Port the Postgres server is listening on.
        user: Username to authenticate with.
        password: Password to authenticate with.
        database: Name of the database to connect to.
    """

    model_config = SettingsConfigDict(env_prefix="DB_", extra="ignore")

    host: str = "localhost"
    port: int = Field(default=5432, ge=1, le=65535)
    user: str = "mcp_user"
    password: SecretStr = SecretStr(secret_value="mcp_user")  # noqa: S106
    database: str = "postgres"

    @property
    def sqlalchemy_url(self) -> str:
        """Build a SQLAlchemy connection URL for the `psycopg` (v3) driver from these settings."""
        return (
            f"postgresql+psycopg://{self.user}:{self.password.get_secret_value()}"
            f"@{self.host}:{self.port}/{self.database}"
        )


class LlmSettings(BaseSettings):
    """Settings controlling LLM provider for text-to-SQL generation, read from `LLM_*` env vars.

    Attributes:
        provider: LLM provider to use (anthropic, openai, or ollama).
        api_key: API key for authenticating with the LLM provider (required for anthropic/openai,
            ignored for ollama).
        model: Model identifier to use for SQL generation (e.g., "claude-3-5-sonnet-20241022",
            "gpt-4", "llama3.3").
        base_url: Base URL for the LLM API (required for ollama, e.g., "http://localhost:11434",
            optional for openai/anthropic to override default endpoints).
        timeout_seconds: Per-request timeout, in seconds.
        max_retries: Maximum number of retry attempts (including the first) made per query.
    """

    model_config = SettingsConfigDict(env_prefix="LLM_", extra="ignore")

    provider: LlmProvider
    api_key: SecretStr | None = None
    model: str
    base_url: str | None = None
    timeout_seconds: float = 30.0
    max_retries: int = 3


class SemanticLayerSettings(BaseSettings):
    """Settings for semantic layer configuration, read from `SEMANTIC_LAYER_*` env vars.

    Attributes:
        path: Path to the semantic layer YAML file, relative to the project root or absolute.
    """

    model_config = SettingsConfigDict(env_prefix="SEMANTIC_LAYER_", extra="ignore")

    path: Path = Path("semantic_layer.yaml")
