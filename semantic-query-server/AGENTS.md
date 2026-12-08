# AGENTS.md — semantic-query-server

Instructions for AI assistants working in this sub-project. Scope: `semantic-query-server/` only. For
human-oriented documentation see `semantic-query-server/README.md`. For how this sub-project fits into the wider
repo see `../AGENTS.md`.

## Purpose

A FastMCP-based Model Context Protocol server that accepts natural language questions about the
gold-layer dimensional model and returns query results. The server translates natural language to
SQL using LLM providers (Claude via Anthropic, GPT-4 via OpenAI, or local models via Ollama),
validates generated SQL for safety (no DDL, no data modification, single SELECT only), and
executes read-only queries against the Postgres gold schema.

The service runs as the `mcp_user` database role, which has read-only access to the `gold` schema
only (least-privilege). It cannot write to any schema or access bronze/silver layers. See
`../AGENTS.md` for the full database role model.

## Architecture

The package follows a modular, testable design with clear separation of concerns. Read these in
dependency order:

- `src/semantic_query/config.py` — `DbSettings` (`DB_*` env vars), `LlmSettings` (`LLM_*` env vars), and
  `SemanticLayerSettings` (`SEMANTIC_LAYER_PATH` env var), all `pydantic-settings`. Kept as three
  independent classes on purpose: *where data is read from*, *how questions are translated*, and
  *what schema context is provided* are orthogonal concerns. Don't merge them.
- `src/semantic_query/semantic_layer.py` — Pydantic models for the semantic layer YAML file format
  (`ColumnDef`, `RelationshipDef`, `MeasureDef`, `EntityDef`, `SemanticLayer`). Includes parsing
  (`load_semantic_layer`), validation (`validate_relationships`), formatting
  (`format_semantic_layer`), and serialization (`serialize_semantic_layer`). The semantic layer
  is the single source of truth for entity/column/relationship descriptions provided to the LLM.
- `src/semantic_query/sql_validator.py` — Multi-layered SQL validation. `validate_sql()` returns a
  `ValidationResult` with `valid`, `error_message`, and `forbidden_keywords` fields. Validation
  layers run in sequence: keyword blocking (DDL, forbidden DML, procedural), statement counting
  (single SELECT only), and syntactic validation (via `sqlparse`). Rejects before execution.
- `src/semantic_query/db.py` — SQLAlchemy Core only, no ORM. `create_query_engine()` builds an `Engine` with
  connection pooling (`pool_size=5`, `max_overflow=10`, `pool_pre_ping=True`, `pool_recycle=3600`)
  and retry logic (via `tenacity`, matching `data_ingestion/sparql_client.py` pattern).
  `execute_readonly_query()` runs a validated SQL string and returns result rows as
  `list[dict[str, Any]]`.
- `src/semantic_query/prompts.py` — Text-to-SQL prompt templates with placeholders for
  `{semantic_layer_context}` and `{question}`. Prompt structure: schema context first, explicit
  SELECT-only constraint, structured output format. This is the only place prompt text lives.
- `src/semantic_query/llm_client.py` — Unified `LlmClient` Protocol with `generate_sql()` method.
  Implementations: `AnthropicClient` (uses `anthropic` SDK), `OpenAiClient` (uses `openai` SDK),
  `OllamaClient` (uses `requests` for HTTP API). All include retry logic with `tenacity`:
  exponential backoff on timeouts, connection errors, HTTP 429/500/502/503/504, up to
  `LLM_MAX_RETRIES` attempts. `create_llm_client()` factory function selects implementation based
  on `LLM_PROVIDER` enum.
- `src/semantic_query/server.py` — FastMCP application with two tools: `query_database` (accepts natural
  language question, generates SQL via LLM, validates, executes, returns results or error) and
  `get_schema` (returns semantic layer as JSON). Includes startup validation (load semantic layer,
  validate LLM config, test database connection with `SELECT 1`) and shutdown handler (close
  connection pool gracefully). Registers SIGTERM/SIGINT handlers.
- `semantic_layer.yaml` — The semantic layer definition at project root (in `semantic-query-server/`), loaded via
  `SEMANTIC_LAYER_PATH` setting. Describes entities, columns, relationships, and measures for the
  gold schema. Can be updated without code changes to add new entities or relationships.

### Adding a new gold entity to the semantic layer

Follow the existing pattern:

1. Add the entity definition to `semantic_layer.yaml` with columns, descriptions, relationships,
   and measures.
2. Ensure the corresponding table exists in the gold schema (via Flyway migration in
   `../flyway/init/` — see `../flyway/AGENTS.md`).
3. Run the MCP server startup validation to ensure the semantic layer parses and validates
   correctly.
4. Test with natural language questions about the new entity via the `query_database` tool.

No code changes are required — the semantic layer is loaded at startup and provided to the LLM as
context.

### Logging

Use Python's standard `logging` module with `logging.getLogger(__name__)` in each module. Log at
INFO level for successful operations (startup, queries, results), ERROR level for failures
(validation errors, database errors, LLM errors). The MCP server logs natural language questions,
generated SQL, and execution time at INFO level for observability.

Note: The `common-py` package is included as a dependency (for badge generation via
`common_py.utils.generate_badges`). If structured logging becomes needed, `common_py.logger.get_logger`
is available, matching the pattern used in `data_ingestion`.

## Standards and conventions

- **Python version**: `>=3.14.6`. Managed with `uv`; always use `uv sync` / `uv run`, not `pip`
  or a manually activated venv.
- **Versioning**: do not change the `version` in `pyproject.toml`. It stays at `0.1.0`. Releases
  are versioned at repo level in `../VERSION`, which is bumped in each PR (see `../AGENTS.md`).
- **No ORM**: use SQLAlchemy Core via `db.py`'s `create_query_engine()`/`execute_readonly_query()`
  helpers for any database access rather than hand-rolling connection logic or introducing ORM
  models.
- **Config is env-driven**: never hard-code DB host/credentials, LLM API keys, or semantic layer
  paths in code; add new settings as fields on `DbSettings`/`LlmSettings`/`SemanticLayerSettings`
  instead.
- **Docstrings**: Google-style, required on public modules/functions/classes (ruff's `D` rules are
  enabled except `D100`/`D104`). Match the style already used throughout
  (`Parameters:`/`Returns:`/`Raises:`).
- **Keyword arguments**: prefer calling functions with keyword arguments (`foo(a=b)`) over
  positional arguments (`foo(b)`) wherever possible, including for a function's first/only
  argument. Only use a positional argument where the function genuinely won't work otherwise
  (e.g. `*args`-style signatures, or third-party APIs that are positional-only). This applies to
  calls into this package's own code and to calls into third-party/stdlib APIs that accept
  keywords.
- **Linting/formatting**: `ruff` with `select = ["ALL"]` minus the ignores listed in
  `pyproject.toml`. Line length 120, double quotes, trailing commas kept. Run `uv run task lint` /
  `uv run task format` before considering a change done; don't hand-tune style that ruff would
  otherwise fix.
- **Type checking**: `ty` (`uv run task check-types`). Keep functions fully type-annotated — the
  existing code has no untyped public signatures.
- **Tests**: `pytest` under `tests/unit/`, one test module per source module (`test_<module>.py`).
  Coverage gate is 80% (`--cov-fail-under=80`); run via `uv run task unit` / `uv run task
  coverage`. `requests-mock` is the established way to stub HTTP calls to LLM APIs — don't hit
  real Anthropic/OpenAI/Ollama endpoints from unit tests. Integration tests under `tests/unit/`
  may use a real test database with sample gold schema data for end-to-end validation.
- **Test-file lint exceptions**: `tests/**` has relaxed ruff rules (`D`, magic values, asserts,
  private-member access all allowed) — keep new tests consistent with that, don't add docstrings
  to test functions purely to satisfy a lint rule disabled for tests.
- **Commits**: conventional-commit messages are enforced by a pre-commit hook
  (`conventional-pre-commit`). Use `type(scope): subject` form (`feat:`, `fix:`, `chore:`, etc.).
- **Secrets**: `detect-secrets` runs in pre-commit against `.secrets.baseline.json` (tests
  excluded). If a scan flags a new true secret, do not commit it; if it's a false positive, update
  the baseline via `uv run task audit-secrets`, don't hand-edit the baseline JSON. Never commit
  real LLM API keys or database passwords to version control.
- **Task runner**: prefer `uv run task <name>` over invoking the underlying tool directly (see
  `pyproject.toml`'s `[tool.taskipy.tasks]` for the full list: `unit`, `coverage`, `check-lint`,
  `lint`, `check-format`, `format`, `check-types`, `badge`, and the aggregate `tests` task). CI
  runs `uv run task tests` on every pull request and before each release, so keep that task
  passing.
- **Docker image**: multi-stage build (`builder` resolves deps with `uv sync --frozen`, runtime
  stage copies only the built `.venv` and runs as a non-root `app` user). The `CMD` runs
  `python -m semantic_query.server` to start the FastMCP server. Don't hardcode configuration in the
  Dockerfile; all config comes from environment variables passed by `docker-compose.yaml` or
  `docker run`.
- **README badges** (`docs/img/*.svg`) are generated by `uv run task badge` from test/coverage/
  lint/type-check reports — don't hand-edit the SVGs.

## Design patterns

- **LLM client abstraction**: the `LlmClient` Protocol defines a single `generate_sql()` method.
  All provider-specific implementations (`AnthropicClient`, `OpenAiClient`, `OllamaClient`) follow
  this interface. Adding a new LLM provider means implementing the Protocol and updating the
  factory function's provider enum, not changing call sites. Use the factory function
  (`create_llm_client()`) to instantiate clients, not direct constructor calls.
- **Validation before execution**: the `query_database` tool always calls `validate_sql()` before
  `execute_readonly_query()`. Never bypass validation — it's the security boundary between
  LLM-generated SQL and the database.
- **Pydantic for config and schema**: use Pydantic models for configuration (`DbSettings`,
  `LlmSettings`, `SemanticLayerSettings`), semantic layer definitions (`SemanticLayer`,
  `EntityDef`, etc.), and validation results (`ValidationResult`). Pydantic provides automatic
  validation, type coercion, and descriptive error messages.
- **Retry with tenacity**: use `tenacity` for retry/backoff on transient failures (network
  timeouts, rate limits, server errors). Configure `@retry` decorators with
  `stop=stop_after_attempt(settings.max_retries)`, `wait=wait_exponential()`, and
  `retry=retry_if_exception_type(...)`. Match the pattern from `data_ingestion/sparql_client.py`.
- **FastMCP tools return dictionaries**: the `query_database` and `get_schema` tools return
  plain dictionaries (JSON-serializable), not Pydantic models or SQLAlchemy result objects.
  Convert results to `list[dict[str, Any]]` before returning.

## Relationship to other sub-projects

- **flyway**: creates the gold schema tables that the MCP server queries. The semantic layer YAML
  must reference tables and columns that Flyway has created. If you add a new gold entity, add the
  Flyway migration first, then update `semantic_layer.yaml`.
- **data_ingestion**: populates bronze. The MCP server never reads bronze.
- **dbt**: transforms bronze to silver to gold. The MCP server reads the final gold layer only. If
  dbt adds a new gold table or column, update `semantic_layer.yaml` to expose it to the LLM.

The MCP server depends on `flyway-init` completing successfully (enforced via `depends_on` in
`docker-compose.yaml`), not just on `postgres` being healthy, to ensure the gold schema exists
before the server starts.
