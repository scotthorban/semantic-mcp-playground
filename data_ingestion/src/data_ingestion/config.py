"""Environment-driven configuration for the database connection and the Wikidata SPARQL client.

Settings are intentionally split into two independent groups:

* `DbSettings` describes *where* bronze-layer rows get written. It only knows about Postgres
  connection details, so pointing the fetchers at a different (e.g. externally hosted) database
  is just a matter of overriding environment variables, no code changes required.
* `WikidataSettings` describes *how* to talk to the Wikidata SPARQL endpoint (timeouts, retries,
  the required User-Agent header), independent of where the results end up being stored.
"""

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class DbSettings(BaseSettings):
    """Postgres connection settings, read from `DB_*` environment variables.

    The default user is `data_ingestion_user`, a role with read-write access to the bronze layer
    only (least-privilege). Override `DB_USER` and `DB_PASSWORD` to use a different role, e.g.
    `postgres` for administrative tasks outside the normal ingestion pipeline.

    Attributes:
        host: Hostname or IP address of the Postgres server.
        port: Port the Postgres server is listening on.
        user: Username to authenticate with.
        password: Password to authenticate with.
        database: Name of the database to connect to.
    """

    model_config = SettingsConfigDict(env_prefix="DB_", extra="ignore")

    host: str = "localhost"
    port: int = 5432
    user: str = "data_ingestion_user"
    password: SecretStr = SecretStr(secret_value="data_ingestion_user")  # noqa: S106
    database: str = "postgres"

    @property
    def sqlalchemy_url(self) -> str:
        """Build a SQLAlchemy connection URL for the `psycopg` (v3) driver from these settings."""
        return (
            f"postgresql+psycopg://{self.user}:{self.password.get_secret_value()}"
            f"@{self.host}:{self.port}/{self.database}"
        )


class WikidataSettings(BaseSettings):
    """Settings controlling how the Wikidata SPARQL endpoint is queried, read from `WIKIDATA_*` env vars.

    Attributes:
        endpoint_url: URL of the Wikidata SPARQL query service.
        user_agent: User-Agent header sent with every request, per Wikidata's usage policy
            (see https://meta.wikimedia.org/wiki/User-Agent_policy).
        timeout_seconds: Per-request timeout, in seconds.
        retry_attempts: Maximum number of attempts (including the first) made per query.
        retry_backoff_seconds: Base delay, in seconds, used for exponential backoff between retries.
    """

    model_config = SettingsConfigDict(env_prefix="WIKIDATA_", extra="ignore")

    endpoint_url: str = "https://query.wikidata.org/sparql"
    user_agent: str = (
        "semantic-mcp-playground-data-ingestion/0.1 (https://github.com/scotthorban/semantic-mcp-playground)"
    )
    timeout_seconds: float = 30.0
    retry_attempts: int = 3
    retry_backoff_seconds: float = 1.0
