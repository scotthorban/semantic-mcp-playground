## Semantic Query Server Sub-Project

![](semantic-query-server/docs/img/python.svg)
![](semantic-query-server/docs/img/unittest.svg)
![](semantic-query-server/docs/img/coverage.svg)
![](semantic-query-server/docs/img/ruff.svg)
![](semantic-query-server/docs/img/ty.svg)
![](semantic-query-server/docs/img/release.svg)

### 1. Description

FastMCP-based Model Context Protocol server that accepts natural language questions about the gold-layer dimensional
model and returns query results. The server uses LLM providers (Claude, GPT-4, or Ollama) to translate natural language
into SQL, validates the generated queries for safety, and executes them against the gold schema.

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

The MCP server is configured entirely through environment variables. Configuration is split into three logical groups:
database connection, LLM provider, and semantic layer definition.

#### Database Configuration

| Variable      | Default     | Description                                     |
|---------------|-------------|-------------------------------------------------|
| `DB_HOST`     | `localhost` | Postgres host                                   |
| `DB_PORT`     | `5432`      | Postgres port                                   |
| `DB_USER`     | `mcp_user`  | Postgres user (read-only access to gold schema) |
| `DB_PASSWORD` | `postgres`  | Postgres password                               |
| `DB_DATABASE` | `postgres`  | Postgres database name                          |

#### LLM Provider Configuration

| Variable              | Default              | Description                                                                        |
|-----------------------|----------------------|------------------------------------------------------------------------------------|
| `LLM_PROVIDER`        | _required_           | LLM provider: `anthropic`, `openai`, or `ollama`                                   |
| `LLM_API_KEY`         | _required_           | API key for Anthropic or OpenAI (not used for Ollama)                              |
| `LLM_MODEL`           | _required_           | Model identifier (e.g., `claude-3-5-sonnet-20241022`, `gpt-4o`, `llama3.2:latest`) |
| `LLM_BASE_URL`        | _(provider default)_ | Custom base URL (required for Ollama, e.g., `http://localhost:11434`)              |
| `LLM_TIMEOUT_SECONDS` | `30`                 | Per-request HTTP timeout                                                           |
| `LLM_MAX_RETRIES`     | `3`                  | Max retry attempts for transient failures, with exponential backoff                |

#### Semantic Layer Configuration

| Variable              | Default               | Description                            |
|-----------------------|-----------------------|----------------------------------------|
| `SEMANTIC_LAYER_PATH` | `semantic_layer.yaml` | Path to semantic layer YAML definition |

### 4. Usage

#### Using Claude (Anthropic)

```shell
export LLM_PROVIDER=anthropic
export LLM_API_KEY=sk-ant-...
export LLM_MODEL=claude-3-5-sonnet-20241022

# Start the MCP server
uv run python -m semantic_query.server
```

#### Using GPT-4 (OpenAI)

```shell
export LLM_PROVIDER=openai
export LLM_API_KEY=sk-...
export LLM_MODEL=gpt-4o

# Start the MCP server
uv run python -m semantic_query.server
```

#### Using Ollama (Local)

```shell
export LLM_PROVIDER=ollama
export LLM_BASE_URL=http://localhost:11434
export LLM_MODEL=llama3.2:latest
# No API key required for local Ollama

# Start the MCP server
uv run python -m semantic_query.server
```

#### Docker Compose

When run via `docker compose up --build semantic-query-server` at the repository root, the semantic query server service
starts after the Flyway migrations complete. You must provide LLM configuration via environment variables or a `.env`
file at the repository root:

```shell
# .env file at repository root
LLM_PROVIDER=anthropic
LLM_API_KEY=sk-ant-...
LLM_MODEL=claude-3-5-sonnet-20241022

docker compose up --build semantic-query-server
```

### 5. MCP Tools

The server exposes two MCP tools:

#### `query_database`

Accepts a natural language question and returns query results.

**Input:**

- `question` (string): Natural language question about the gold schema (e.g., "How many airports are in Europe?")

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
  "row_count": 42
}
```

**Output (error):**

```json
{
  "error": "Descriptive error message",
  "sql": "SELECT ..."
}
```

#### `get_schema`

Returns the semantic layer schema definition as JSON.

**Output:**

```json
{
  "entities": [
    ...
  ],
  "relationships": [
    ...
  ],
  "measures": [
    ...
  ]
}
```

### 6. Example Natural Language Questions

The MCP server can answer questions about continents, countries, and airports in the gold schema:

- "How many countries are in each continent?"
- "What are the top 5 most populous countries?"
- "How many airports does the United States have?"
- "Which continents have more than 1 billion people?"
- "Show me all airports in France."
- "What is the total area of all continents?"

### 7. Semantic Layer

The semantic layer is defined in `semantic_layer.yaml` and describes:

- **Entities**: Tables in the gold schema with columns and descriptions
- **Relationships**: Foreign key relationships between entities (many-to-one, many-to-many)
- **Measures**: Pre-defined aggregate formulas (counts, sums, averages)

The semantic layer is loaded at startup and provided to the LLM as context when generating SQL queries. It can be
updated without code changes to add new entities, relationships, or measures.

### 8. SQL Validation

All LLM-generated SQL is validated before execution to ensure safety:

- **Statement counting**: Only single SELECT statements are allowed (no semicolon-separated batches)
- **DDL blocking**: CREATE, ALTER, DROP, TRUNCATE are forbidden
- **Forbidden DML blocking**: INSERT, UPDATE, DELETE, MERGE are forbidden (only SELECT allowed)
- **Procedural blocking**: DO, CALL, EXECUTE are forbidden
- **Syntactic validation**: SQL must parse correctly (via `sqlparse`)

Invalid SQL is rejected with a descriptive error message before execution.

### 9. Development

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

### 10. Architecture

The package follows a modular, testable design:

- `config.py` — Pydantic settings models for database, LLM, and semantic layer configuration
- `semantic_layer.py` — Pydantic models for YAML semantic layer definition, parsing, and validation
- `sql_validator.py` — Multi-layered SQL validation (keyword blocking, statement counting, syntax checking)
- `db.py` — SQLAlchemy Core connection pooling and read-only query execution
- `llm_client.py` — Unified LLM client interface with retry/backoff for Anthropic, OpenAI, and Ollama
- `prompts.py` — Text-to-SQL prompt templates with structured output format
- `server.py` — FastMCP application with `query_database` and `get_schema` tools

All modules use keyword arguments for function calls, complete type annotations, Google-style docstrings, and
comprehensive unit/integration tests with 80% coverage threshold.
