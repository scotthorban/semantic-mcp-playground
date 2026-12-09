"""Unit tests for database connection management."""

from unittest.mock import MagicMock, Mock, patch

import pytest
from sqlalchemy import Row
from sqlalchemy.exc import DBAPIError, OperationalError

from semantic_query.config import DbSettings
from semantic_query.db import MAX_OVERFLOW, POOL_RECYCLE_SECONDS, POOL_SIZE, create_query_engine, execute_readonly_query


@pytest.fixture
def db_settings():
    """Shared DbSettings instance for tests."""
    return DbSettings()


@pytest.fixture
def custom_db_settings():
    """Custom DbSettings instance for tests."""
    return DbSettings(
        host="custom-host",
        port=5433,
        user="custom_user",
        password="custom_password",  # type: ignore[arg-type]
        database="custom_db",
    )


class TestCreateQueryEngine:
    """Test suite for create_query_engine function."""

    def test_creates_engine_with_default_settings(self) -> None:
        """Test engine creation uses DbSettings from environment if no settings provided."""
        with patch("semantic_query.db.create_engine") as mock_create_engine:
            mock_engine = Mock()
            mock_create_engine.return_value = mock_engine

            with patch("semantic_query.db.DbSettings") as mock_settings_class:
                mock_settings = Mock()
                mock_settings.sqlalchemy_url = "postgresql+psycopg://test:test@localhost:5432/testdb"
                mock_settings_class.return_value = mock_settings

                engine = create_query_engine()

                assert engine == mock_engine
                mock_settings_class.assert_called_once()
                mock_create_engine.assert_called_once_with(
                    url="postgresql+psycopg://test:test@localhost:5432/testdb",
                    pool_size=POOL_SIZE,
                    max_overflow=MAX_OVERFLOW,
                    pool_pre_ping=True,
                    pool_recycle=POOL_RECYCLE_SECONDS,
                )

    def test_creates_engine_with_custom_settings(self, custom_db_settings: DbSettings) -> None:
        """Test engine creation uses provided DbSettings instance."""
        with patch("semantic_query.db.create_engine") as mock_create_engine:
            mock_engine = Mock()
            mock_create_engine.return_value = mock_engine

            engine = create_query_engine(settings=custom_db_settings)

            assert engine == mock_engine
            mock_create_engine.assert_called_once()
            call_kwargs = mock_create_engine.call_args.kwargs
            assert "custom-host" in call_kwargs["url"]
            assert "5433" in call_kwargs["url"]
            assert "custom_user" in call_kwargs["url"]
            assert "custom_password" in call_kwargs["url"]
            assert "custom_db" in call_kwargs["url"]
            assert call_kwargs["pool_size"] == POOL_SIZE
            assert call_kwargs["max_overflow"] == MAX_OVERFLOW
            assert call_kwargs["pool_pre_ping"] is True
            assert call_kwargs["pool_recycle"] == POOL_RECYCLE_SECONDS

    def test_connection_pool_configuration_values(self, db_settings: DbSettings) -> None:
        """Test connection pool is configured with correct values."""
        with patch("semantic_query.db.create_engine") as mock_create_engine:
            mock_engine = Mock()
            mock_create_engine.return_value = mock_engine

            create_query_engine(settings=db_settings)

            call_kwargs = mock_create_engine.call_args.kwargs
            assert call_kwargs["pool_size"] == 5
            assert call_kwargs["max_overflow"] == 10
            assert call_kwargs["pool_pre_ping"] is True
            assert call_kwargs["pool_recycle"] == 3600

    def test_retries_on_operational_error(self, db_settings: DbSettings) -> None:
        """Test connection creation retries on OperationalError."""
        with patch("semantic_query.db.create_engine") as mock_create_engine:
            mock_engine = Mock()
            # Fail twice, then succeed
            mock_create_engine.side_effect = [
                OperationalError(statement="", params={}, orig=Exception("Connection refused")),
                OperationalError(statement="", params={}, orig=Exception("Connection refused")),
                mock_engine,
            ]

            engine = create_query_engine(settings=db_settings)

            assert engine == mock_engine
            assert mock_create_engine.call_count == 3

    def test_retries_on_dbapi_error(self, db_settings: DbSettings) -> None:
        """Test connection creation retries on DBAPIError."""
        with patch("semantic_query.db.create_engine") as mock_create_engine:
            mock_engine = Mock()
            # Fail once, then succeed
            mock_create_engine.side_effect = [
                DBAPIError(statement="", params={}, orig=Exception("Database error")),
                mock_engine,
            ]

            engine = create_query_engine(settings=db_settings)

            assert engine == mock_engine
            assert mock_create_engine.call_count == 2

    def test_raises_after_max_retries(self, db_settings: DbSettings) -> None:
        """Test connection creation raises exception after exhausting retries."""

        with patch("semantic_query.db.create_engine") as mock_create_engine:
            # Fail on all 3 attempts
            mock_create_engine.side_effect = OperationalError(
                statement="",
                params={},
                orig=Exception("Connection refused"),
            )

            with pytest.raises(OperationalError, match="Connection refused"):
                create_query_engine(settings=db_settings)

            assert mock_create_engine.call_count == 3


@pytest.fixture
def mock_engine_with_connection():
    """Create a mock engine with a mock connection."""
    mock_engine = MagicMock()
    mock_connection = MagicMock()
    mock_engine.connect.return_value.__enter__.return_value = mock_connection
    return mock_engine, mock_connection


@pytest.fixture
def mock_row_result():
    """Create mock Row objects for testing result conversion."""
    mock_row1 = Mock(spec=Row)
    mock_row1._mapping = {"continent_id": 1, "continent_name": "Africa", "area": 30370000}
    mock_row2 = Mock(spec=Row)
    mock_row2._mapping = {"continent_id": 2, "continent_name": "Asia", "area": 44579000}
    return [mock_row1, mock_row2]


class TestExecuteReadonlyQuery:
    """Test suite for execute_readonly_query function."""

    def test_executes_query_and_returns_results_as_dicts(
        self,
        mock_engine_with_connection: tuple[MagicMock, MagicMock],
        mock_row_result: list[Mock],
    ) -> None:
        """Test query execution converts result rows to dictionaries."""
        mock_engine, mock_connection = mock_engine_with_connection

        mock_result = Mock()
        mock_result.__iter__ = Mock(return_value=iter(mock_row_result))
        mock_connection.execute.return_value = mock_result

        sql = "SELECT continent_id, continent_name, area FROM gold.continent ORDER BY continent_id"
        results = execute_readonly_query(engine=mock_engine, sql=sql)

        assert len(results) == 2
        assert results[0] == {"continent_id": 1, "continent_name": "Africa", "area": 30370000}
        assert results[1] == {"continent_id": 2, "continent_name": "Asia", "area": 44579000}

    def test_returns_empty_list_for_no_results(
        self,
        mock_engine_with_connection: tuple[MagicMock, MagicMock],
    ) -> None:
        """Test query with no results returns empty list."""
        mock_engine, mock_connection = mock_engine_with_connection

        mock_result = Mock()
        mock_result.__iter__ = Mock(return_value=iter([]))
        mock_connection.execute.return_value = mock_result

        sql = "SELECT * FROM gold.continent WHERE continent_id = 999"
        results = execute_readonly_query(engine=mock_engine, sql=sql)

        assert results == []

    def test_propagates_dbapi_error_from_database(
        self,
        mock_engine_with_connection: tuple[MagicMock, MagicMock],
    ) -> None:
        """Test database errors are propagated to caller."""
        mock_engine, mock_connection = mock_engine_with_connection

        mock_connection.execute.side_effect = DBAPIError(
            statement="SELECT * FROM nonexistent_table",
            params={},
            orig=Exception('relation "nonexistent_table" does not exist'),
        )

        sql = "SELECT * FROM nonexistent_table"

        with pytest.raises(DBAPIError, match="nonexistent_table"):
            execute_readonly_query(engine=mock_engine, sql=sql)

    def test_uses_text_clause_for_query_execution(
        self,
        mock_engine_with_connection: tuple[MagicMock, MagicMock],
    ) -> None:
        """Test queries are executed using SQLAlchemy text() for safety."""
        mock_engine, mock_connection = mock_engine_with_connection

        mock_result = Mock()
        mock_result.__iter__ = Mock(return_value=iter([]))
        mock_connection.execute.return_value = mock_result

        with patch("semantic_query.db.text") as mock_text:
            mock_text_clause = Mock()
            mock_text.return_value = mock_text_clause

            sql = "SELECT 1"
            execute_readonly_query(engine=mock_engine, sql=sql)

            # Verify text() was called with the SQL string
            mock_text.assert_called_once_with(text=sql)
            # Verify execute was called with the TextClause
            mock_connection.execute.assert_called_once_with(statement=mock_text_clause)

    def test_converts_various_data_types(
        self,
        mock_engine_with_connection: tuple[MagicMock, MagicMock],
    ) -> None:
        """Test result conversion handles various PostgreSQL data types."""
        mock_engine, mock_connection = mock_engine_with_connection

        # Mock row with various data types
        mock_row = Mock(spec=Row)
        mock_row._mapping = {
            "id": 42,
            "name": "Test",
            "value": 3.14,
            "active": True,
            "optional": None,
        }

        mock_result = Mock()
        mock_result.__iter__ = Mock(return_value=iter([mock_row]))
        mock_connection.execute.return_value = mock_result

        sql = "SELECT id, name, value, active, optional FROM test_table"
        results = execute_readonly_query(engine=mock_engine, sql=sql)

        assert len(results) == 1
        assert results[0]["id"] == 42
        assert results[0]["name"] == "Test"
        assert results[0]["value"] == 3.14
        assert results[0]["active"] is True
        assert results[0]["optional"] is None
