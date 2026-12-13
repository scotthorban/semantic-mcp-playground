## Semantic Layer Server Sub-Project

![](semantic_layer_server/docs/img/python.svg)
![](semantic_layer_server/docs/img/unittest.svg)
![](semantic_layer_server/docs/img/coverage.svg)
![](semantic_layer_server/docs/img/ruff.svg)
![](semantic_layer_server/docs/img/ty.svg)
![](semantic_layer_server/docs/img/release.svg)

### 1. Description

FastMCP-based Model Context Protocol server that validates and executes SQL queries against the gold-layer dimensional
model. MCP clients (like Kiro, Claude Desktop, or other AI assistants) use their own LLM to generate SQL based on the
semantic layer context provided by the server, then submit it for validation and execution.

This architecture allows users to bring their own LLM provider and eliminates the need for the server operator to
manage LLM API keys or pay for LLM API usage.

### 2. Installation

```shell
# Install dependencies using uv
uv sync --all-extras

# Install pre-commit hooks
uv run task install-hooks

# View other uv tasks
uv run task --list
```

### 3. Configuration

The MCP server is configured entirely through environment variables. Configuration is split into two logical groups:
database connection and semantic layer definition.

#### Database Configuration

| Variable      | Default     | Description                                     |
|---------------|-------------|-------------------------------------------------|
| `DB_HOST`     | `localhost` | Postgres host                                   |
| `DB_PORT`     | `5432`      | Postgres port                                   |
| `DB_USER`     | `mcp_user`  | Postgres user (read-only access to gold schema) |
| `DB_PASSWORD` | `postgres`  | Postgres password                               |
| `DB_DATABASE` | `postgres`  | Postgres database name                          |

#### Semantic Layer Configuration

| Variable              | Default               | Description                            |
|-----------------------|-----------------------|----------------------------------------|
| `SEMANTIC_LAYER_PATH` | `semantic_layer.yaml` | Path to semantic layer YAML definition |

### 4. Usage

#### Running Locally

```shell
# Start the MCP server
uv run python -m semantic_layer.server
```

#### Docker Compose

When run via `docker compose up --build ` at the repository root, the semantic query server service
starts after the Flyway migrations complete:

```shell
docker compose up --build 
```

### 5. Client Workflow

The follows a bring-your-own-LLM (BYOLLM) architecture. MCP clients use their own LLM to perform
text-to-SQL translation, then submit the SQL to the server for validation and execution.

#### Workflow Steps

1. **Client calls `get_schema()`** to retrieve the semantic layer (entities, columns, relationships, measures)
2. **Client's LLM generates SQL** using the semantic layer context and the user's natural language question
3. **Client calls `execute_sql(sql="...")`** with the generated SQL
4. **Server validates the SQL** (no DDL, no data modification, single SELECT only)
5. **Server executes the SQL** and returns results or validation errors

#### Example with Kiro

```python
# Kiro (or another MCP client) workflow:

# Step 1: Get semantic layer context
schema = get_schema()
# Returns: {"version": "1.0", "entities": [...]}

# Step 2: User asks "How many continents are there?"
# Kiro's LLM (e.g., Claude Sonnet 4.5) generates SQL based on schema context:
# "SELECT COUNT(*) AS count FROM gold.continent"

# Step 3: Submit SQL for execution
result = execute_sql(sql="SELECT COUNT(*) AS count FROM gold.continent")
# Returns: {"results": [{"count": 7}], "sql": "...", "row_count": 1, "execution_time_seconds": 0.023}
```

This architecture has several benefits:

- **Zero LLM costs** for the server operator
- **No API key management** required by the server
- **User brings their own LLM** (Kiro, Claude Desktop, ChatGPT, etc.)
- **SQL quality depends on client's LLM** capabilities (more powerful models generate better SQL)

### 6. MCP Tools

The server exposes two MCP tools:

#### `execute_sql`

Validates and executes SQL provided by MCP clients.

**Input:**

- `sql` (string): SQL SELECT query to execute (must be a single SELECT statement)

**Output (success):**

```json
{
  "results": [
    {
      "column": "value",
      ...
    },
    ...
  ],
  "sql": "SELECT ...",
  "row_count": 42,
  "execution_time_seconds": 0.023
}
```

**Output (error):**

```json
{
  "error": "Descriptive error message",
  "sql": "SELECT ...",
  "validation_errors": [
    "DROP",
    "TRUNCATE"
  ]
}
```

#### `get_schema`

Returns the semantic layer schema definition as JSON for the client's LLM to use when generating SQL.

**Output:**

```json
{
  "version": "1.0",
  "entities": [
    {
      "name": "continent",
      "table_name": "gold.continent",
      "description": "...",
      "primary_key": [
        "continent_id"
      ],
      "columns": [
        ...
      ],
      "relationships": [
        ...
      ],
      "measures": [
        ...
      ]
    }
  ]
}
```

### 7. Example Queries

MCP clients can query continents, countries, and airports in the gold schema. Here are examples of SQL queries that
clients might generate:

- **Count countries per continent:** `SELECT continent_id, COUNT(*) FROM gold.country_continent GROUP BY continent_id`
- **Top 5 most populous countries:**`SELECT country_name, population FROM gold.country ORDER BY population DESC LIMIT 5`
- **US airports:** `SELECT COUNT(*) FROM gold.airport WHERE country_code = 'US'`
- **Continents with >1B population:** `SELECT continent_id FROM gold.continent WHERE population > 1000000000`
- **Airports in France:** `SELECT airport_name FROM gold.airport WHERE country_code = 'FR'`
- **Total continental area:** `SELECT SUM(area_km2) FROM gold.continent`

The semantic layer is defined in `semantic_layer.yaml` and describes:

- **Entities**: Tables in the gold schema with columns and descriptions
- **Relationships**: Foreign key relationships between entities (many-to-one, many-to-many)
- **Measures**: Pre-defined aggregate formulas (counts, sums, averages)

The semantic layer is loaded at startup and provided to the LLM as context when generating SQL queries. It can be
updated without code changes to add new entities, relationships, or measures.

### 8. Semantic Layer

### 9. SQL Validation

All SQL submitted by MCP clients is validated before execution to ensure safety:

- **Statement counting**: Only single SELECT statements are allowed (no semicolon-separated batches)
- **DDL blocking**: CREATE, ALTER, DROP, TRUNCATE are forbidden
- **Forbidden DML blocking**: INSERT, UPDATE, DELETE, MERGE are forbidden (only SELECT allowed)
- **Procedural blocking**: DO, CALL, EXECUTE are forbidden
- **Syntactic validation**: SQL must parse correctly (via `sqlparse`)

Invalid SQL is rejected with a descriptive error message before execution.

### 10. Development

```shell
# Run unit tests
uv run task unit

# Run unit tests with coverage
uv run task coverage

# Lint code
uv run task lint

# Format code
uv run task format

# Type check
uv run task check-types

# Run all tests and checks (CI equivalent)
uv run task tests
```

### 11. Architecture

The package follows a modular, testable design:

- `config.py` — Pydantic settings models for database and semantic layer configuration
- `semantic_layer.py` — Pydantic models for YAML semantic layer definition, parsing, and validation
- `sql_validator.py` — Multi-layered SQL validation (keyword blocking, statement counting, syntax checking)
- `db.py` — SQLAlchemy Core connection pooling and read-only query execution
- `server.py` — FastMCP application with `execute_sql` and `get_schema` tools

All modules use keyword arguments for function calls, complete type annotations, Google-style docstrings, and
comprehensive unit/integration tests with 80% coverage threshold.
