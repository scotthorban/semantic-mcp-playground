"""Integration tests for FastMCP server with mocked LLM and test database."""

import tempfile
from collections.abc import Generator
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import pytest
import yaml
from sqlalchemy import Engine, create_engine, text

from semantic_query.llm_client import LlmApiError, LlmAuthError, LlmTimeoutError
from semantic_query.server import (
    _initialize_server,
    _shutdown_server,
    get_schema,
    query_database,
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


@pytest.fixture
def mock_llm_client_success() -> Mock:
    """Mock LLM client that returns valid SQL."""
    mock_client = Mock()
    mock_client.generate_sql.return_value = "SELECT COUNT(*) AS count FROM test_table"
    return mock_client


@pytest.fixture
def mock_llm_client_forbidden_ddl() -> Mock:
    """Mock LLM client that returns SQL with forbidden DDL keywords."""
    mock_client = Mock()
    mock_client.generate_sql.return_value = "DROP TABLE test_table"
    return mock_client


@pytest.fixture
def mock_llm_client_forbidden_dml() -> Mock:
    """Mock LLM client that returns SQL with forbidden DML keywords."""
    mock_client = Mock()
    mock_client.generate_sql.return_value = "DELETE FROM test_table WHERE test_id = 1"
    return mock_client


@pytest.fixture
def mock_llm_client_syntax_error() -> Mock:
    """Mock LLM client that returns SQL with syntax errors."""
    mock_client = Mock()
    # Use a syntax error that SQLite will also reject
    mock_client.generate_sql.return_value = "SELCT * FROM test_table"
    return mock_client


@pytest.fixture
def mock_llm_client_multiple_statements() -> Mock:
    """Mock LLM client that returns multiple SQL statements."""
    mock_client = Mock()
    mock_client.generate_sql.return_value = "SELECT 1; SELECT 2"
    return mock_client


class TestServerInitialization:
    """Test suite for server initialization and shutdown."""

    def test_initialize_server_with_valid_config(
        self,
        temp_semantic_layer_file: Path,
        test_database_engine: Engine,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Test server initialization with valid semantic layer, LLM config, and database."""
        # Mock environment variables
        monkeypatch.setenv("SEMANTIC_LAYER_PATH", str(temp_semantic_layer_file))
        monkeypatch.setenv("LLM_PROVIDER", "anthropic")
        monkeypatch.setenv("LLM_API_KEY", "test-key")
        monkeypatch.setenv("LLM_MODEL", "claude-3-5-sonnet-20241022")
        monkeypatch.setenv("DB_HOST", "localhost")
        monkeypatch.setenv("DB_PORT", "5432")
        monkeypatch.setenv("DB_USER", "test_user")
        monkeypatch.setenv("DB_PASSWORD", "test_password")
        monkeypatch.setenv("DB_DATABASE", "test_db")

        # Import module to access global state
        import semantic_query.server as server_module

        # Mock create_query_engine to return test database
        with (
            patch("semantic_query.server.create_query_engine", return_value=test_database_engine),
            patch("semantic_query.server.create_llm_client", return_value=Mock()),
        ):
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
        monkeypatch.setenv("LLM_PROVIDER", "anthropic")
        monkeypatch.setenv("LLM_API_KEY", "test-key")
        monkeypatch.setenv("LLM_MODEL", "claude-3-5-sonnet-20241022")

        with pytest.raises(SystemExit) as exc_info:
            _initialize_server()

        assert exc_info.value.code == 1

    def test_initialize_server_with_invalid_llm_config(
        self,
        temp_semantic_layer_file: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Test server initialization fails with invalid LLM configuration."""
        monkeypatch.setenv("SEMANTIC_LAYER_PATH", str(temp_semantic_layer_file))
        # Missing LLM_PROVIDER will cause validation error
        monkeypatch.delenv("LLM_PROVIDER", raising=False)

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
        monkeypatch.setenv("LLM_PROVIDER", "anthropic")
        monkeypatch.setenv("LLM_API_KEY", "test-key")
        monkeypatch.setenv("LLM_MODEL", "claude-3-5-sonnet-20241022")

        # Mock create_query_engine to raise exception
        with (
            patch("semantic_query.server.create_query_engine", side_effect=Exception("Connection refused")),
            patch("semantic_query.server.create_llm_client", return_value=Mock()),
        ):
            with pytest.raises(SystemExit) as exc_info:
                _initialize_server()

            assert exc_info.value.code == 1

    def test_shutdown_server_closes_database_connection(
        self,
        test_database_engine: Engine,
    ) -> None:
        """Test server shutdown disposes of database engine."""
        # Set global engine
        import semantic_query.server as server_module

        server_module._engine = test_database_engine

        # Mock engine.dispose to verify it's called
        mock_dispose = MagicMock()
        test_database_engine.dispose = mock_dispose

        _shutdown_server()

        # Verify dispose was called
        mock_dispose.assert_called_once()

        # Verify global engine is None
        assert server_module._engine is None


class TestQueryDatabaseTool:
    """Test suite for query_database MCP tool."""

    def test_query_database_with_valid_sql(
        self,
        temp_semantic_layer_file: Path,
        test_database_engine: Engine,
        mock_llm_client_success: Mock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Test query_database with valid LLM-generated SQL returns results."""
        # Setup global state
        import semantic_query.server as server_module

        monkeypatch.setenv("SEMANTIC_LAYER_PATH", str(temp_semantic_layer_file))
        monkeypatch.setenv("LLM_PROVIDER", "anthropic")
        monkeypatch.setenv("LLM_API_KEY", "test-key")
        monkeypatch.setenv("LLM_MODEL", "claude-3-5-sonnet-20241022")

        with (
            patch("semantic_query.server.create_query_engine", return_value=test_database_engine),
            patch("semantic_query.server.create_llm_client", return_value=mock_llm_client_success),
        ):
            _initialize_server()

            # Execute query
            result = query_database(question="How many test records are there?")

            # Verify success structure
            assert "results" in result
            assert "sql" in result
            assert "row_count" in result
            assert "execution_time_seconds" in result
            assert "error" not in result

            # Verify results content
            assert result["row_count"] == 1
            assert result["results"][0]["count"] == 3
            assert "SELECT COUNT(*)" in result["sql"]

            # Cleanup
            _shutdown_server()
            server_module._semantic_layer = None

    def test_query_database_with_forbidden_ddl(
        self,
        temp_semantic_layer_file: Path,
        test_database_engine: Engine,
        mock_llm_client_forbidden_ddl: Mock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Test query_database rejects SQL with forbidden DDL keywords."""
        # Setup global state
        import semantic_query.server as server_module

        monkeypatch.setenv("SEMANTIC_LAYER_PATH", str(temp_semantic_layer_file))
        monkeypatch.setenv("LLM_PROVIDER", "anthropic")
        monkeypatch.setenv("LLM_API_KEY", "test-key")
        monkeypatch.setenv("LLM_MODEL", "claude-3-5-sonnet-20241022")

        with (
            patch("semantic_query.server.create_query_engine", return_value=test_database_engine),
            patch("semantic_query.server.create_llm_client", return_value=mock_llm_client_forbidden_ddl),
        ):
            _initialize_server()

            # Execute query
            result = query_database(question="Drop the test table")

            # Verify error structure
            assert "error" in result
            assert "sql" in result
            assert "validation_errors" in result
            assert "results" not in result

            # Verify error details
            assert "SQL validation failed" in result["error"]
            assert "DROP" in result["validation_errors"]
            assert "DROP TABLE" in result["sql"]

            # Cleanup
            _shutdown_server()
            server_module._semantic_layer = None

    def test_query_database_with_forbidden_dml(
        self,
        temp_semantic_layer_file: Path,
        test_database_engine: Engine,
        mock_llm_client_forbidden_dml: Mock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Test query_database rejects SQL with forbidden DML keywords."""
        # Setup global state
        import semantic_query.server as server_module

        monkeypatch.setenv("SEMANTIC_LAYER_PATH", str(temp_semantic_layer_file))
        monkeypatch.setenv("LLM_PROVIDER", "anthropic")
        monkeypatch.setenv("LLM_API_KEY", "test-key")
        monkeypatch.setenv("LLM_MODEL", "claude-3-5-sonnet-20241022")

        with (
            patch("semantic_query.server.create_query_engine", return_value=test_database_engine),
            patch("semantic_query.server.create_llm_client", return_value=mock_llm_client_forbidden_dml),
        ):
            _initialize_server()

            # Execute query
            result = query_database(question="Delete test record 1")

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

    def test_query_database_with_syntax_error(
        self,
        temp_semantic_layer_file: Path,
        test_database_engine: Engine,
        mock_llm_client_syntax_error: Mock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Test query_database rejects SQL with syntax errors."""
        # Setup global state
        import semantic_query.server as server_module

        monkeypatch.setenv("SEMANTIC_LAYER_PATH", str(temp_semantic_layer_file))
        monkeypatch.setenv("LLM_PROVIDER", "anthropic")
        monkeypatch.setenv("LLM_API_KEY", "test-key")
        monkeypatch.setenv("LLM_MODEL", "claude-3-5-sonnet-20241022")

        with (
            patch("semantic_query.server.create_query_engine", return_value=test_database_engine),
            patch("semantic_query.server.create_llm_client", return_value=mock_llm_client_syntax_error),
        ):
            _initialize_server()

            # Execute query
            result = query_database(question="Invalid SQL query")

            # Verify error structure
            assert "error" in result
            # Note: sqlparse doesn't catch all syntax errors (e.g., misspelled keywords),
            # so the database may execute and return an error instead
            assert "SQL validation failed" in result["error"] or "Database error" in result["error"]

            # Cleanup
            _shutdown_server()
            server_module._semantic_layer = None

    def test_query_database_with_multiple_statements(
        self,
        temp_semantic_layer_file: Path,
        test_database_engine: Engine,
        mock_llm_client_multiple_statements: Mock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Test query_database rejects SQL with multiple statements."""
        # Setup global state
        import semantic_query.server as server_module

        monkeypatch.setenv("SEMANTIC_LAYER_PATH", str(temp_semantic_layer_file))
        monkeypatch.setenv("LLM_PROVIDER", "anthropic")
        monkeypatch.setenv("LLM_API_KEY", "test-key")
        monkeypatch.setenv("LLM_MODEL", "claude-3-5-sonnet-20241022")

        with (
            patch("semantic_query.server.create_query_engine", return_value=test_database_engine),
            patch("semantic_query.server.create_llm_client", return_value=mock_llm_client_multiple_statements),
        ):
            _initialize_server()

            # Execute query
            result = query_database(question="Multiple queries")

            # Verify error structure
            assert "error" in result
            assert "SQL validation failed" in result["error"]
            assert "multiple statements" in result["error"]

            # Cleanup
            _shutdown_server()
            server_module._semantic_layer = None

    def test_query_database_with_llm_api_error(
        self,
        temp_semantic_layer_file: Path,
        test_database_engine: Engine,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Test query_database handles LLM API errors gracefully."""
        # Setup global state
        import semantic_query.server as server_module

        monkeypatch.setenv("SEMANTIC_LAYER_PATH", str(temp_semantic_layer_file))
        monkeypatch.setenv("LLM_PROVIDER", "anthropic")
        monkeypatch.setenv("LLM_API_KEY", "test-key")
        monkeypatch.setenv("LLM_MODEL", "claude-3-5-sonnet-20241022")

        # Mock LLM client to raise LlmApiError
        mock_client = Mock()
        mock_client.generate_sql.side_effect = LlmApiError("API error")

        with (
            patch("semantic_query.server.create_query_engine", return_value=test_database_engine),
            patch("semantic_query.server.create_llm_client", return_value=mock_client),
        ):
            _initialize_server()

            # Execute query
            result = query_database(question="Test question")

            # Verify error structure
            assert "error" in result
            assert "LLM API error" in result["error"]

            # Cleanup
            _shutdown_server()
            server_module._semantic_layer = None

    def test_query_database_with_llm_timeout_error(
        self,
        temp_semantic_layer_file: Path,
        test_database_engine: Engine,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Test query_database handles LLM timeout errors gracefully."""
        # Setup global state
        import semantic_query.server as server_module

        monkeypatch.setenv("SEMANTIC_LAYER_PATH", str(temp_semantic_layer_file))
        monkeypatch.setenv("LLM_PROVIDER", "anthropic")
        monkeypatch.setenv("LLM_API_KEY", "test-key")
        monkeypatch.setenv("LLM_MODEL", "claude-3-5-sonnet-20241022")

        # Mock LLM client to raise LlmTimeoutError
        mock_client = Mock()
        mock_client.generate_sql.side_effect = LlmTimeoutError("Request timed out")

        with (
            patch("semantic_query.server.create_query_engine", return_value=test_database_engine),
            patch("semantic_query.server.create_llm_client", return_value=mock_client),
        ):
            _initialize_server()

            # Execute query
            result = query_database(question="Test question")

            # Verify error structure
            assert "error" in result
            assert "LLM API error" in result["error"]

            # Cleanup
            _shutdown_server()
            server_module._semantic_layer = None

    def test_query_database_with_llm_auth_error(
        self,
        temp_semantic_layer_file: Path,
        test_database_engine: Engine,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Test query_database handles LLM authentication errors gracefully."""
        # Setup global state
        import semantic_query.server as server_module

        monkeypatch.setenv("SEMANTIC_LAYER_PATH", str(temp_semantic_layer_file))
        monkeypatch.setenv("LLM_PROVIDER", "anthropic")
        monkeypatch.setenv("LLM_API_KEY", "invalid-key")
        monkeypatch.setenv("LLM_MODEL", "claude-3-5-sonnet-20241022")

        # Mock LLM client to raise LlmAuthError
        mock_client = Mock()
        mock_client.generate_sql.side_effect = LlmAuthError("Authentication failed")

        with (
            patch("semantic_query.server.create_query_engine", return_value=test_database_engine),
            patch("semantic_query.server.create_llm_client", return_value=mock_client),
        ):
            _initialize_server()

            # Execute query
            result = query_database(question="Test question")

            # Verify error structure
            assert "error" in result
            assert "LLM API error" in result["error"]

            # Cleanup
            _shutdown_server()
            server_module._semantic_layer = None

    def test_query_database_with_database_error(
        self,
        temp_semantic_layer_file: Path,
        test_database_engine: Engine,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Test query_database handles database execution errors gracefully."""
        # Setup global state
        import semantic_query.server as server_module

        monkeypatch.setenv("SEMANTIC_LAYER_PATH", str(temp_semantic_layer_file))
        monkeypatch.setenv("LLM_PROVIDER", "anthropic")
        monkeypatch.setenv("LLM_API_KEY", "test-key")
        monkeypatch.setenv("LLM_MODEL", "claude-3-5-sonnet-20241022")

        # Mock LLM client to return SQL for non-existent table
        mock_client = Mock()
        mock_client.generate_sql.return_value = "SELECT * FROM nonexistent_table"

        with (
            patch("semantic_query.server.create_query_engine", return_value=test_database_engine),
            patch("semantic_query.server.create_llm_client", return_value=mock_client),
        ):
            _initialize_server()

            # Execute query
            result = query_database(question="Query nonexistent table")

            # Verify error structure
            assert "error" in result
            assert "Database error" in result["error"]
            assert "sql" in result

            # Cleanup
            _shutdown_server()
            server_module._semantic_layer = None

    def test_query_database_before_initialization(self) -> None:
        """Test query_database returns error when server is not initialized."""
        # Ensure global state is None
        import semantic_query.server as server_module

        server_module._semantic_layer = None
        server_module._engine = None

        result = query_database(question="Test question")

        assert "error" in result
        assert "not initialized" in result["error"]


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
        import semantic_query.server as server_module

        monkeypatch.setenv("SEMANTIC_LAYER_PATH", str(temp_semantic_layer_file))
        monkeypatch.setenv("LLM_PROVIDER", "anthropic")
        monkeypatch.setenv("LLM_API_KEY", "test-key")
        monkeypatch.setenv("LLM_MODEL", "claude-3-5-sonnet-20241022")

        with (
            patch("semantic_query.server.create_query_engine", return_value=test_database_engine),
            patch("semantic_query.server.create_llm_client", return_value=Mock()),
        ):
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
        import semantic_query.server as server_module

        server_module._semantic_layer = None

        result = get_schema()

        assert "error" in result
        assert "not initialized" in result["error"]
