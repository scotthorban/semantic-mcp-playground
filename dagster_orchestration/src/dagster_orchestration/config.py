"""Configuration settings for Dagster orchestration service.

This module provides Pydantic settings classes for environment-driven configuration
of database connections, Dagster storage, data ingestion, and dbt execution.
"""

import os

from pydantic_settings import BaseSettings, SettingsConfigDict


class DbSettings(BaseSettings):
    """Database connection settings.

    Environment variables: DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_DATABASE
    """

    model_config = SettingsConfigDict(env_prefix="DB_")

    host: str = "postgres"
    port: int = 5432
    user: str = "dagster_user"
    password: str = "dagster_user"  # noqa: S105
    database: str = "postgres"

    def connection_string(self) -> str:
        """Build PostgreSQL connection string for SQLAlchemy.

        Returns:
            PostgreSQL connection URL in format: postgresql://user:password@host:port/database
        """
        return f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.database}"


class DagsterSettings(BaseSettings):
    """Dagster-specific settings for Postgres metadata storage.

    Environment variables: DAGSTER_POSTGRES_HOST, DAGSTER_POSTGRES_PORT,
                          DAGSTER_POSTGRES_USER, DAGSTER_POSTGRES_PASSWORD,
                          DAGSTER_POSTGRES_DB
    """

    model_config = SettingsConfigDict(env_prefix="DAGSTER_POSTGRES_")

    host: str = "postgres"
    port: int = 5432
    user: str = "dagster_user"
    password: str = "dagster_user"  # noqa: S105
    db: str = "postgres"

    def connection_string(self) -> str:
        """Build PostgreSQL connection string for Dagster storage.

        Returns:
            PostgreSQL connection URL in format: postgresql://user:password@host:port/database
        """
        return f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.db}"


class DataIngestionSettings(BaseSettings):
    """Settings for data ingestion fetcher execution.

    These settings are injected as environment variables when executing
    data_ingestion fetcher scripts via subprocess.

    Environment variables: DATA_INGESTION_DB_HOST, DATA_INGESTION_DB_PORT,
                          DATA_INGESTION_DB_USER, DATA_INGESTION_DB_PASSWORD,
                          DATA_INGESTION_DB_DATABASE
    """

    model_config = SettingsConfigDict(env_prefix="DATA_INGESTION_DB_")

    host: str = "postgres"
    port: int = 5432
    user: str = "data_ingestion_user"
    password: str = "data_ingestion_user"  # noqa: S105
    database: str = "postgres"

    def env_dict(self) -> dict[str, str]:
        """Build environment variable dictionary for subprocess execution.

        Returns:
            Dictionary with DB_* environment variables for data_ingestion package,
            plus PYTHONPATH from current environment to ensure data_ingestion module
            can be imported when mounted as a volume
        """
        env = {
            "DB_HOST": self.host,
            "DB_PORT": str(self.port),
            "DB_USER": self.user,
            "DB_PASSWORD": self.password,
            "DB_DATABASE": self.database,
        }
        # Inherit PYTHONPATH from current environment if set
        # (required for data_ingestion module resolution from volume mount)
        if "PYTHONPATH" in os.environ:
            env["PYTHONPATH"] = os.environ["PYTHONPATH"]
        return env


class DbtSettings(BaseSettings):
    """Settings for dbt execution.

    Environment variables: DBT_PROJECT_DIR, DBT_PROFILES_DIR, DBT_TARGET,
                          DBT_DB_HOST, DBT_DB_PORT, DBT_DB_USER,
                          DBT_DB_PASSWORD, DBT_DB_DATABASE
    """

    model_config = SettingsConfigDict(env_prefix="DBT_")

    project_dir: str = "/dbt"
    profiles_dir: str = "/dbt"
    target: str = "local"
    db_host: str = "postgres"
    db_port: int = 5432
    db_user: str = "dbt_user"
    db_password: str = "dbt_user"  # noqa: S105
    db_database: str = "postgres"

    def env_dict(self) -> dict[str, str]:
        """Build environment variable dictionary for dbt execution.

        Returns:
            Dictionary with DB_* and DBT_* environment variables for dbt
        """
        return {
            "DBT_PROFILES_DIR": self.profiles_dir,
            "DBT_TARGET": self.target,
            "DB_HOST": self.db_host,
            "DB_PORT": str(self.db_port),
            "DB_USER": self.db_user,
            "DB_PASSWORD": self.db_password,
            "DB_DATABASE": self.db_database,
        }
