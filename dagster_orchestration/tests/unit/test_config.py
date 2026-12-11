"""Unit tests for configuration module."""

import os
from unittest.mock import patch

from dagster_orchestration.config import (
    DagsterSettings,
    DataIngestionSettings,
    DbSettings,
    DbtSettings,
)


class TestDbSettings:
    """Test DbSettings configuration class."""

    def test_default_values(self) -> None:
        """Test that default values are set correctly."""
        settings = DbSettings()
        assert settings.host == "postgres"
        assert settings.port == 5432
        assert settings.user == "dagster_user"
        assert settings.password == "dagster_user"
        assert settings.database == "postgres"

    def test_environment_variable_override(self) -> None:
        """Test that environment variables override defaults."""
        with patch.dict(
            os.environ,
            {
                "DB_HOST": "customhost",
                "DB_PORT": "5433",
                "DB_USER": "customuser",
                "DB_PASSWORD": "custompass",
                "DB_DATABASE": "customdb",
            },
        ):
            settings = DbSettings()
            assert settings.host == "customhost"
            assert settings.port == 5433
            assert settings.user == "customuser"
            assert settings.password == "custompass"
            assert settings.database == "customdb"

    def test_connection_string(self) -> None:
        """Test connection string builder produces valid PostgreSQL URL."""
        settings = DbSettings()
        connection_string = settings.connection_string()
        expected = "postgresql://dagster_user:dagster_user@postgres:5432/postgres"
        assert connection_string == expected

    def test_connection_string_with_custom_values(self) -> None:
        """Test connection string with custom values."""
        with patch.dict(
            os.environ,
            {
                "DB_HOST": "localhost",
                "DB_PORT": "5433",
                "DB_USER": "testuser",
                "DB_PASSWORD": "testpass",
                "DB_DATABASE": "testdb",
            },
        ):
            settings = DbSettings()
            connection_string = settings.connection_string()
            expected = "postgresql://testuser:testpass@localhost:5433/testdb"
            assert connection_string == expected


class TestDagsterSettings:
    """Test DagsterSettings configuration class."""

    def test_default_values(self) -> None:
        """Test that default values are set correctly."""
        settings = DagsterSettings()
        assert settings.host == "postgres"
        assert settings.port == 5432
        assert settings.user == "dagster_user"
        assert settings.password == "dagster_user"
        assert settings.db == "postgres"

    def test_environment_variable_override(self) -> None:
        """Test that environment variables override defaults."""
        with patch.dict(
            os.environ,
            {
                "DAGSTER_POSTGRES_HOST": "customhost",
                "DAGSTER_POSTGRES_PORT": "5433",
                "DAGSTER_POSTGRES_USER": "customuser",
                "DAGSTER_POSTGRES_PASSWORD": "custompass",
                "DAGSTER_POSTGRES_DB": "customdb",
            },
        ):
            settings = DagsterSettings()
            assert settings.host == "customhost"
            assert settings.port == 5433
            assert settings.user == "customuser"
            assert settings.password == "custompass"
            assert settings.db == "customdb"

    def test_connection_string(self) -> None:
        """Test connection string builder produces valid PostgreSQL URL."""
        settings = DagsterSettings()
        connection_string = settings.connection_string()
        expected = "postgresql://dagster_user:dagster_user@postgres:5432/postgres"
        assert connection_string == expected


class TestDataIngestionSettings:
    """Test DataIngestionSettings configuration class."""

    def test_default_values(self) -> None:
        """Test that default values are set correctly."""
        settings = DataIngestionSettings()
        assert settings.host == "postgres"
        assert settings.port == 5432
        assert settings.user == "data_ingestion_user"
        assert settings.password == "data_ingestion_user"
        assert settings.database == "postgres"

    def test_environment_variable_override(self) -> None:
        """Test that environment variables override defaults."""
        with patch.dict(
            os.environ,
            {
                "DATA_INGESTION_DB_HOST": "customhost",
                "DATA_INGESTION_DB_PORT": "5433",
                "DATA_INGESTION_DB_USER": "customuser",
                "DATA_INGESTION_DB_PASSWORD": "custompass",
                "DATA_INGESTION_DB_DATABASE": "customdb",
            },
        ):
            settings = DataIngestionSettings()
            assert settings.host == "customhost"
            assert settings.port == 5433
            assert settings.user == "customuser"
            assert settings.password == "custompass"
            assert settings.database == "customdb"

    def test_env_dict(self) -> None:
        """Test env_dict produces correct environment variable dictionary."""
        settings = DataIngestionSettings()
        env_dict = settings.env_dict()

        # Base environment variables should always be present
        expected = {
            "DB_HOST": "postgres",
            "DB_PORT": "5432",
            "DB_USER": "data_ingestion_user",
            "DB_PASSWORD": "data_ingestion_user",
            "DB_DATABASE": "postgres",
        }

        # PYTHONPATH should be included if it's set in the environment
        if "PYTHONPATH" in os.environ:
            expected["PYTHONPATH"] = os.environ["PYTHONPATH"]

        assert env_dict == expected

    def test_env_dict_with_pythonpath(self) -> None:
        """Test env_dict includes PYTHONPATH when set in environment."""
        with patch.dict(os.environ, {"PYTHONPATH": "/custom/python/path"}):
            settings = DataIngestionSettings()
            env_dict = settings.env_dict()

            assert "PYTHONPATH" in env_dict
            assert env_dict["PYTHONPATH"] == "/custom/python/path"

    def test_env_dict_without_pythonpath(self) -> None:
        """Test env_dict excludes PYTHONPATH when not set in environment."""
        # Create a copy of environ without PYTHONPATH
        clean_environ = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        with patch.dict(os.environ, clean_environ, clear=True):
            settings = DataIngestionSettings()
            env_dict = settings.env_dict()

            assert "PYTHONPATH" not in env_dict


class TestDbtSettings:
    """Test DbtSettings configuration class."""

    def test_default_values(self) -> None:
        """Test that default values are set correctly."""
        settings = DbtSettings()
        assert settings.project_dir == "/dbt"
        assert settings.profiles_dir == "/dbt"
        assert settings.target == "local"
        assert settings.db_host == "postgres"
        assert settings.db_port == 5432
        assert settings.db_user == "dbt_user"
        assert settings.db_password == "dbt_user"
        assert settings.db_database == "postgres"

    def test_environment_variable_override(self) -> None:
        """Test that environment variables override defaults."""
        with patch.dict(
            os.environ,
            {
                "DBT_PROJECT_DIR": "/custom/dbt",
                "DBT_PROFILES_DIR": "/custom/profiles",
                "DBT_TARGET": "prod",
                "DBT_DB_HOST": "customhost",
                "DBT_DB_PORT": "5433",
                "DBT_DB_USER": "customuser",
                "DBT_DB_PASSWORD": "custompass",
                "DBT_DB_DATABASE": "customdb",
            },
        ):
            settings = DbtSettings()
            assert settings.project_dir == "/custom/dbt"
            assert settings.profiles_dir == "/custom/profiles"
            assert settings.target == "prod"
            assert settings.db_host == "customhost"
            assert settings.db_port == 5433
            assert settings.db_user == "customuser"
            assert settings.db_password == "custompass"
            assert settings.db_database == "customdb"

    def test_env_dict(self) -> None:
        """Test env_dict produces correct environment variable dictionary."""
        settings = DbtSettings()
        env_dict = settings.env_dict()
        assert env_dict == {
            "DBT_PROFILES_DIR": "/dbt",
            "DBT_TARGET": "local",
            "DB_HOST": "postgres",
            "DB_PORT": "5432",
            "DB_USER": "dbt_user",
            "DB_PASSWORD": "dbt_user",
            "DB_DATABASE": "postgres",
        }
