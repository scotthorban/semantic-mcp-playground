"""FastMCP server for SQL execution against the gold schema.

This module implements a Model Context Protocol (MCP) server that validates and executes SQL
queries against the gold schema. MCP clients use their own LLM to generate SQL based on the
semantic layer context provided by the server.

The server provides two tools:
- `execute_sql`: validates and executes SQL provided by MCP clients
- `get_schema`: returns the semantic layer schema as JSON

Startup validation ensures the semantic layer loads correctly and the database connection is
healthy before accepting requests. Shutdown handlers ensure graceful cleanup of database
connections and resources.
"""

import logging
import signal
import sys
import time
from pathlib import Path
from typing import Any

from fastmcp import FastMCP
from sqlalchemy import Engine
from sqlalchemy.exc import DBAPIError

from semantic_query.config import DbSettings, SemanticLayerSettings
from semantic_query.db import create_query_engine, execute_readonly_query
from semantic_query.semantic_layer import (
    SemanticLayer,
    load_semantic_layer,
    validate_relationships,
)
from semantic_query.sql_validator import validate_sql

logger = logging.getLogger(__name__)

# Global state for database engine and semantic layer (initialized at startup)
_engine: Engine | None = None
_semantic_layer: SemanticLayer | None = None

# Create FastMCP application
mcp = FastMCP(name="")


def _initialize_server() -> None:
    """Initialize server components: load semantic layer and create database engine.

    This function runs at server startup and performs validation to ensure all required
    configuration is present and all services are reachable before accepting requests.

    Raises:
        SystemExit: If initialization fails (semantic layer invalid or database unreachable).
            The server will not start.
    """
    global _engine, _semantic_layer  # noqa: PLW0603

    logger.info("Starting semantic query server initialization...")

    # Load and validate semantic layer
    try:
        semantic_layer_settings = SemanticLayerSettings()
        semantic_layer_path = Path(semantic_layer_settings.path)

        if not semantic_layer_path.is_absolute():
            # Resolve relative paths against the current working directory
            semantic_layer_path = Path.cwd() / semantic_layer_path

        logger.info("Loading semantic layer from %s", semantic_layer_path)
        _semantic_layer = load_semantic_layer(path=semantic_layer_path)
        validate_relationships(semantic_layer=_semantic_layer)
        logger.info(
            "Semantic layer loaded successfully: %d entities (%s)",
            len(_semantic_layer.entities),
            ", ".join(_semantic_layer.entities.keys()),
        )
    except Exception:
        logger.exception("Failed to load semantic layer")
        sys.exit(1)

    # Create database engine and test connection
    try:
        db_settings = DbSettings()
        logger.info(
            "Creating database connection to %s:%d/%s",
            db_settings.host,
            db_settings.port,
            db_settings.database,
        )
        _engine = create_query_engine(settings=db_settings)

        # Test connection with a simple query
        test_result = execute_readonly_query(engine=_engine, sql="SELECT 1 AS health_check")
        if test_result[0]["health_check"] != 1:
            msg = f"Database health check returned unexpected result: {test_result}"
            logger.error(msg)
            raise ValueError(msg)

        logger.info("Database connection established and validated successfully")
    except Exception:
        logger.exception("Failed to establish database connection")
        sys.exit(1)

    logger.info("Server initialization complete. Ready to accept requests.")


def _shutdown_server() -> None:
    """Shutdown server components: close database connection pool gracefully.

    This function runs at server shutdown (SIGTERM, SIGINT, or normal exit) to ensure resources
    are released cleanly.
    """
    global _engine  # noqa: PLW0603

    logger.info("Shutting down semantic query server...")

    if _engine is not None:
        logger.info("Closing database connection pool")
        _engine.dispose()
        _engine = None

    logger.info("Server shutdown complete")


def _register_signal_handlers() -> None:
    """Register SIGTERM and SIGINT handlers for graceful shutdown."""

    def signal_handler(signum: int, _frame: Any) -> None:  # noqa: ANN401
        """Handle shutdown signals.

        Parameters:
            signum: Signal number (SIGTERM=15, SIGINT=2)
            _frame: Current stack frame (unused)
        """
        signal_name = signal.Signals(signum).name
        logger.info("Received %s, initiating graceful shutdown", signal_name)
        _shutdown_server()
        sys.exit(0)

    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)


@mcp.tool()
def execute_sql(sql: str) -> dict[str, Any]:
    """Execute a validated SQL query against the gold schema.

    Validates the provided SQL for safety (no DDL, no data modification, single SELECT only), and
    executes it against the database. Returns results as JSON-serializable dictionaries or error
    details if validation or execution fails.

    Parameters:
        sql: SQL SELECT query to execute (must be a single SELECT statement)

    Returns:
        A dictionary with one of two structures:

        Success structure:
        - `results`: list of result row dictionaries with column names as keys
        - `sql`: the SQL query that was executed
        - `row_count`: number of rows returned
        - `execution_time_seconds`: query execution time in seconds

        Error structure:
        - `error`: descriptive error message
        - `sql`: the SQL query provided (included for debugging)
        - `validation_errors`: list of validation errors (if validation failed)

    Examples:
        >>> execute_sql(sql="SELECT COUNT(*) AS count FROM gold.continent")
        {
            "results": [{"count": 7}],
            "sql": "SELECT COUNT(*) AS count FROM gold.continent",
            "row_count": 1,
            "execution_time_seconds": 0.023
        }

        >>> execute_sql(sql="DROP TABLE gold.continent")
        {
            "error": "SQL validation failed: SQL contains forbidden DDL keywords: DROP",
            "sql": "DROP TABLE gold.continent",
            "validation_errors": ["DROP"]
        }
    """
    if _semantic_layer is None or _engine is None:
        return {
            "error": "Server not initialized. Semantic layer or database engine is unavailable.",
        }

    logger.info("Received SQL query for execution: %s", sql)

    start_time = time.time()

    try:
        # Validate SQL
        validation_result = validate_sql(sql=sql)
        if not validation_result.valid:
            logger.error(
                "SQL validation failed: %s (forbidden keywords: %s)",
                validation_result.error_message,
                validation_result.forbidden_keywords,
            )
            return {
                "error": f"SQL validation failed: {validation_result.error_message}",
                "sql": sql,
                "validation_errors": validation_result.forbidden_keywords,
            }

        # Execute validated SQL
        logger.info("Executing validated SQL query")
        results = execute_readonly_query(engine=_engine, sql=sql)

        execution_time = time.time() - start_time
        logger.info(
            "Query executed successfully: %d rows returned in %.3fs",
            len(results),
            execution_time,
        )

        return {
            "results": results,
            "sql": sql,
            "row_count": len(results),
            "execution_time_seconds": round(execution_time, 3),
        }

    except DBAPIError as e:
        logger.exception("Database error")
        return {
            "error": f"Database error: {e!s}",
            "sql": sql,
        }

    except Exception as e:
        logger.exception("Unexpected error processing query")
        return {
            "error": f"Unexpected error: {e!s}",
            "sql": sql,
        }


@mcp.tool()
def get_schema() -> dict[str, Any]:
    """Retrieve the semantic layer schema definition.

    Returns the semantic layer as a JSON-serializable dictionary with entities, relationships, and
    measures. This tool allows clients to explore the available data model before querying.

    Returns:
        A dictionary with the following structure:
        - `version`: semantic layer schema version
        - `entities`: list of entity definitions, each with:
            - `name`: entity name
            - `table_name`: fully qualified table name (e.g., "gold.continent")
            - `description`: business-friendly description
            - `primary_key`: list of primary key column names
            - `columns`: list of column definitions with name, type, description, nullable
            - `relationships`: list of relationships to other entities
            - `measures`: list of available measures for aggregation

    Examples:
        >>> schema = get_schema()
        >>> schema["version"]
        "1.0"
        >>> len(schema["entities"])
        4
        >>> schema["entities"][0]["name"]
        "continent"
    """
    if _semantic_layer is None:
        return {
            "error": "Server not initialized. Semantic layer is unavailable.",
        }

    logger.info("Retrieving semantic layer schema")

    try:
        # Convert semantic layer to JSON-serializable dictionary
        entities_list = []
        for entity_name, entity_def in _semantic_layer.entities.items():
            entities_list.append(
                {
                    "name": entity_name,
                    "table_name": entity_def.table_name,
                    "description": entity_def.description,
                    "primary_key": entity_def.primary_key,
                    "columns": [
                        {
                            "name": col.name,
                            "type": col.type,
                            "description": col.description,
                            "nullable": col.nullable,
                        }
                        for col in entity_def.columns
                    ],
                    "relationships": [
                        {
                            "target_entity": rel.target_entity,
                            "cardinality": rel.cardinality,
                            "join_columns": rel.join_columns,
                            "description": rel.description,
                            "via_bridge": rel.via_bridge,
                        }
                        for rel in entity_def.relationships
                    ],
                    "measures": [
                        {
                            "name": measure.name,
                            "formula": measure.formula,
                            "aggregation": measure.aggregation,
                            "description": measure.description,
                        }
                        for measure in entity_def.measures
                    ],
                }
            )

        result = {
            "version": _semantic_layer.version,
            "entities": entities_list,
        }

        logger.info("Returning schema with %d entities", len(entities_list))
        return result

    except Exception:
        logger.exception("Error retrieving schema")
        return {
            "error": "Error retrieving schema",
        }


def main() -> None:
    """Entry point for running the FastMCP server.

    Initializes the server, registers signal handlers, and starts the FastMCP application.
    """
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    # Register signal handlers for graceful shutdown
    _register_signal_handlers()

    # Initialize server components
    _initialize_server()

    # Run FastMCP server with SSE transport for Docker/HTTP (this blocks until shutdown)
    # Bind to 0.0.0.0 to accept connections from outside the container
    try:
        mcp.run(transport="sse", host="0.0.0.0", port=8000)  # noqa: S104
    finally:
        _shutdown_server()


if __name__ == "__main__":
    main()
