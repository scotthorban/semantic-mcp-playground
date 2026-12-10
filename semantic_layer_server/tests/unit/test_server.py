"""Integration tests for FastMCP server with test database."""

import tempfile
from collections.abc import Generator
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import yaml
from sqlalchemy import Engine, create_engine, text

from semantic_layer.server import (
    _initialize_server,
    _shutdown_server,
    execute_sql,
    get_schema,
)


@pytest.fixture
def test_semantic_layer_yaml() -> dict:
    """Minimal valid semantic layer YAML structure for testing."""
    return {
        "version": "1.0",
        "entities": {
            "test_entity": {
                "table_name": "gold.test_table",
                "primary_key": ["test_id"],
                "description": "Test entity for integration tests",
                "columns": [
                    {
                        "name": "test_id",
                        "type": "BIGINT",
                        "description": "Primary key",
                        "nullable": False,
                    },
                    {
                        "name": "test_name",
                        "type": "TEXT",
                        "description": "Test name column",
                        "nullable": False,
                    },
                ],
                "relationships": [],
                "measures": [
                    {
                        "name": "test_count",
                        "formula": "COUNT(*)",
                        "aggregation": "count",
                        "description": "Count of test records",
                    }
                ],
            }
        },
    }


@pytest.fixture
def temp_semantic_layer_file(test_semantic_layer_yaml: dict) -> Generator[Path, None, None]:
    """Create a temporary semantic layer YAML file for testing."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        yaml.dump(data=test_semantic_layer_yaml, stream=f)
        temp_path = Path(f.name)

    yield temp_path

    # Cleanup
    if temp_path.exists():
        temp_path.unlink()


@pytest.fixture
def test_database_engine() -> Generator[Engine, None, None]:
    """Create an in-memory SQLite database engine for testing.

    Note: SQLite is used instead of Postgres for unit tests to avoid external dependencies.
    The SQL validator and execution logic are database-agnostic for simple SELECT queries.
    """
    engine = create_engine(url="sqlite:///:memory:")

    # Create test table matching the semantic layer
    with engine.connect() as conn:
        conn.execute(
            statement=text(
                """
                CREATE TABLE test_table (
                    test_id INTEGER PRIMARY KEY,
                    test_name TEXT NOT NULL
                )
                """
            )
        )
        conn.execute(
            statement=text(
                """
                INSERT INTO test_table (test_id, test_name)
                VALUES
                    (1, 'Test Record 1'),
                    (2, 'Test Record 2'),
                    (3, 'Test Record 3')
                """
            )
        )
        conn.commit()

    yield engine

    engine.dispose()


class TestServerInitialization:
    """Test suite for server initialization and shutdown."""

    def test_initialize_server_with_valid_config(
        self,
        temp_semantic_layer_file: Path,
        test_database_engine: Engine,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Test server initialization with valid semantic layer and database."""
        # Mock environment variables
        monkeypatch.setenv("SEMANTIC_LAYER_PATH", str(temp_semantic_layer_file))
        monkeypatch.setenv("DB_HOST", "localhost")
        monkeypatch.setenv("DB_PORT", "5432")
        monkeypatch.setenv("DB_USER", "test_user")
        monkeypatch.setenv("DB_PASSWORD", "test_password")
        monkeypatch.setenv("DB_DATABASE", "test_db")

        # Import module to access global state
        import semantic_layer.server as server_module

        # Mock create_query_engine to return test database
        with patch("semantic_layer.server.create_query_engine", return_value=test_database_engine):
            _initialize_server()

            # Verify global state was set
            assert server_module._semantic_layer is not None
            assert server_module._engine is not None
            assert len(server_module._semantic_layer.entities) == 1
            assert "test_entity" in server_module._semantic_layer.entities

            # Cleanup
            _shutdown_server()
            server_module._semantic_layer = None

    def test_initialize_server_with_invalid_semantic_layer(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Test server initialization fails with invalid semantic layer."""
        # Point to non-existent file
        monkeypatch.setenv("SEMANTIC_LAYER_PATH", "/nonexistent/path.yaml")

        with pytest.raises(SystemExit) as exc_info:
            _initialize_server()

        assert exc_info.value.code == 1

    def test_initialize_server_with_database_connection_failure(
        self,
        temp_semantic_layer_file: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Test server initialization fails with database connection failure."""
        monkeypatch.setenv("SEMANTIC_LAYER_PATH", str(temp_semantic_layer_file))

        # Mock create_query_engine to raise exception
        with patch("semantic_layer.server.create_query_engine", side_effect=Exception("Connection refused")):
            with pytest.raises(SystemExit) as exc_info:
                _initialize_server()

            assert exc_info.value.code == 1

    def test_shutdown_server_closes_database_connection(
        self,
        test_database_engine: Engine,
    ) -> None:
        """Test server shutdown disposes of database engine."""
        # Set global engine
        import semantic_layer.server as server_module

        server_module._engine = test_database_engine

        # Mock engine.dispose to verify it's called
        mock_dispose = MagicMock()
        test_database_engine.dispose = mock_dispose

        _shutdown_server()

        # Verify dispose was called
        mock_dispose.assert_called_once()

        # Verify global engine is None
        assert server_module._engine is None


class TestExecuteSqlTool:
    """Test suite for execute_sql MCP tool."""

    def test_execute_sql_with_valid_query(
        self,
        temp_semantic_layer_file: Path,
        test_database_engine: Engine,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Test execute_sql with valid SQL returns results."""
        # Setup global state
        import semantic_layer.server as server_module

        monkeypatch.setenv("SEMANTIC_LAYER_PATH", str(temp_semantic_layer_file))

        with patch("semantic_layer.server.create_query_engine", return_value=test_database_engine):
            _initialize_server()

            # Execute query
            result = execute_sql(sql="SELECT COUNT(*) AS count FROM test_table")

            # Verify success structure
            assert "results" in result
            assert "sql" in result
            assert "row_count" in result
            assert "execution_time_seconds" in result
            assert "error" not in result

            # Verify results content
            assert result["row_count"] == 1
            assert result["results"][0]["count"] == 3
            assert result["sql"] == "SELECT COUNT(*) AS count FROM test_table"

            # Cleanup
            _shutdown_server()
            server_module._semantic_layer = None

    def test_execute_sql_with_forbidden_ddl(
        self,
        temp_semantic_layer_file: Path,
        test_database_engine: Engine,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Test execute_sql rejects SQL with forbidden DDL keywords."""
        # Setup global state
        import semantic_layer.server as server_module

        monkeypatch.setenv("SEMANTIC_LAYER_PATH", str(temp_semantic_layer_file))

        with patch("semantic_layer.server.create_query_engine", return_value=test_database_engine):
            _initialize_server()

            # Execute query
            result = execute_sql(sql="DROP TABLE test_table")

            # Verify error structure
            assert "error" in result
            assert "sql" in result
            assert "validation_errors" in result
            assert "results" not in result

            # Verify error details
            assert "SQL validation failed" in result["error"]
            assert "DROP" in result["validation_errors"]
            assert result["sql"] == "DROP TABLE test_table"

            # Cleanup
            _shutdown_server()
            server_module._semantic_layer = None

    def test_execute_sql_with_forbidden_dml(
        self,
        temp_semantic_layer_file: Path,
        test_database_engine: Engine,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Test execute_sql rejects SQL with forbidden DML keywords."""
        # Setup global state
        import semantic_layer.server as server_module

        monkeypatch.setenv("SEMANTIC_LAYER_PATH", str(temp_semantic_layer_file))

        with patch("semantic_layer.server.create_query_engine", return_value=test_database_engine):
            _initialize_server()

            # Execute query
            result = execute_sql(sql="DELETE FROM test_table WHERE test_id = 1")

            # Verify error structure
            assert "error" in result
            assert "sql" in result
            assert "validation_errors" in result

            # Verify error details
            assert "SQL validation failed" in result["error"]
            assert "DELETE" in result["validation_errors"]

            # Cleanup
            _shutdown_server()
            server_module._semantic_layer = None

    def test_execute_sql_with_multiple_statements(
        self,
        temp_semantic_layer_file: Path,
        test_database_engine: Engine,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Test execute_sql rejects SQL with multiple statements."""
        # Setup global state
        import semantic_layer.server as server_module

        monkeypatch.setenv("SEMANTIC_LAYER_PATH", str(temp_semantic_layer_file))

        with patch("semantic_layer.server.create_query_engine", return_value=test_database_engine):
            _initialize_server()

            # Execute query
            result = execute_sql(sql="SELECT 1; SELECT 2")

            # Verify error structure
            assert "error" in result
            assert "SQL validation failed" in result["error"]
            assert "multiple statements" in result["error"]

            # Cleanup
            _shutdown_server()
            server_module._semantic_layer = None

    def test_execute_sql_with_database_error(
        self,
        temp_semantic_layer_file: Path,
        test_database_engine: Engine,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Test execute_sql handles database execution errors gracefully."""
        # Setup global state
        import semantic_layer.server as server_module

        monkeypatch.setenv("SEMANTIC_LAYER_PATH", str(temp_semantic_layer_file))

        with patch("semantic_layer.server.create_query_engine", return_value=test_database_engine):
            _initialize_server()

            # Execute query for non-existent table
            result = execute_sql(sql="SELECT * FROM nonexistent_table")

            # Verify error structure
            assert "error" in result
            assert "Database error" in result["error"]
            assert "sql" in result

            # Cleanup
            _shutdown_server()
            server_module._semantic_layer = None

    def test_execute_sql_before_initialization(self) -> None:
        """Test execute_sql returns error when server is not initialized."""
        # Ensure global state is None
        import semantic_layer.server as server_module

        server_module._semantic_layer = None
        server_module._engine = None

        result = execute_sql(sql="SELECT 1")

        assert "error" in result
        assert "not initialized" in result["error"]

    def test_execute_sql_with_select_query_returns_multiple_rows(
        self,
        temp_semantic_layer_file: Path,
        test_database_engine: Engine,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Test execute_sql returns all rows for SELECT query."""
        # Setup global state
        import semantic_layer.server as server_module

        monkeypatch.setenv("SEMANTIC_LAYER_PATH", str(temp_semantic_layer_file))

        with patch("semantic_layer.server.create_query_engine", return_value=test_database_engine):
            _initialize_server()

            # Execute query
            result = execute_sql(sql="SELECT test_id, test_name FROM test_table ORDER BY test_id")

            # Verify success structure
            assert "results" in result
            assert "sql" in result
            assert "row_count" in result
            assert result["row_count"] == 3

            # Verify all rows returned
            assert len(result["results"]) == 3
            assert result["results"][0]["test_id"] == 1
            assert result["results"][0]["test_name"] == "Test Record 1"
            assert result["results"][2]["test_id"] == 3
            assert result["results"][2]["test_name"] == "Test Record 3"

            # Cleanup
            _shutdown_server()
            server_module._semantic_layer = None


class TestGetSchemaTool:
    """Test suite for get_schema MCP tool."""

    def test_get_schema_returns_semantic_layer(
        self,
        temp_semantic_layer_file: Path,
        test_database_engine: Engine,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Test get_schema returns semantic layer as JSON-serializable dictionary."""
        # Setup global state
        import semantic_layer.server as server_module

        monkeypatch.setenv("SEMANTIC_LAYER_PATH", str(temp_semantic_layer_file))

        with patch("semantic_layer.server.create_query_engine", return_value=test_database_engine):
            _initialize_server()

            # Get schema
            result = get_schema()

            # Verify structure
            assert "version" in result
            assert "entities" in result
            assert result["version"] == "1.0"
            assert len(result["entities"]) == 1

            # Verify entity structure
            entity = result["entities"][0]
            assert entity["name"] == "test_entity"
            assert entity["table_name"] == "gold.test_table"
            assert entity["description"] == "Test entity for integration tests"
            assert entity["primary_key"] == ["test_id"]
            assert len(entity["columns"]) == 2
            assert len(entity["measures"]) == 1

            # Verify column structure
            column = entity["columns"][0]
            assert "name" in column
            assert "type" in column
            assert "description" in column
            assert "nullable" in column

            # Verify measure structure
            measure = entity["measures"][0]
            assert "name" in measure
            assert "formula" in measure
            assert "aggregation" in measure
            assert "description" in measure

            # Cleanup
            _shutdown_server()
            server_module._semantic_layer = None

    def test_get_schema_before_initialization(self) -> None:
        """Test get_schema returns error when server is not initialized."""
        # Ensure global state is None
        import semantic_layer.server as server_module

        server_module._semantic_layer = None

        result = get_schema()

        assert "error" in result
        assert "not initialized" in result["error"]
