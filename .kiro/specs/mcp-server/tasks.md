# Implementation Plan: MCP Server for Natural Language Querying

## Overview

Implement a FastMCP-based Model Context Protocol server that accepts natural language questions about the gold-layer dimensional model and returns query results. The implementation follows the established patterns from `data_ingestion`: Python 3.14.6, uv package management, SQLAlchemy Core, Pydantic settings, keyword-argument function calls, and comprehensive testing with ruff/ty/pytest.

The implementation progresses from foundational infrastructure (project structure, configuration, semantic layer parsing) through core components (LLM client, SQL validator, database connection) to MCP server integration and testing.

## Tasks

- [x] 1. Set up project structure and development tooling
  - Create `mcp/` directory with Python package structure following `data_ingestion` conventions
  - Initialize `pyproject.toml` with uv, dependencies (fastmcp, pydantic, pydantic-settings, sqlalchemy, psycopg[binary], sqlparse, pyyaml, tenacity, anthropic, openai, requests), dev dependencies (taskipy, pytest, pytest-cov, hypothesis, requests-mock, ruff, ty, pre-commit, detect-secrets, anybadge)
  - Set Python version to >=3.14.6 in `.python-version` and `pyproject.toml`
  - Configure taskipy tasks: `unit`, `coverage`, `check-lint`, `lint`, `check-format`, `format`, `check-types`, `badge`, `tests`
  - Set up ruff with `select = ["ALL"]` and ignore patterns matching `data_ingestion`
  - Set up ty for strict type checking
  - Configure pytest with coverage threshold 80%
  - Create `src/semantic_query/__init__.py`, `src/semantic_query/py.typed`
  - Create `tests/unit/__init__.py` directory structure
  - Create `.dockerignore`, `.pre-commit-config.yaml`, `.secrets.baseline.json`
  - Create `mcp/AGENTS.md` with AI assistant instructions
  - Create `mcp/README.md` with human-oriented documentation
  - _Requirements: 10.1, 10.2, 10.3, 10.4, 10.5, 10.6, 10.7, 10.9, 10.10, 10.11_

- [x] 2. Implement configuration management
  - [x] 2.1 Create `src/semantic_query/config.py` with Pydantic settings models
    - Implement `DbSettings` with `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_DATABASE` fields (match `data_ingestion/config.py` pattern exactly)
    - Implement `LlmSettings` with `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL`, `LLM_TIMEOUT_SECONDS` (default 30), `LLM_MAX_RETRIES` (default 3) fields
    - Implement `SemanticLayerSettings` with `SEMANTIC_LAYER_PATH` field (default: `semantic_layer.yaml`)
    - Use `pydantic-settings` with `env_prefix` and `.env` file support
    - Add `sqlalchemy_url` property to `DbSettings` for SQLAlchemy engine creation
    - Add complete type annotations and Google-style docstrings
    - _Requirements: 3.1, 6.1, 9.4, 9.5_
  
  - [x] 2.2 Write unit tests for configuration models
    - Test `DbSettings` loads from environment variables
    - Test `DbSettings.sqlalchemy_url` property generates correct connection string
    - Test `LlmSettings` validates `LLM_PROVIDER` enum values
    - Test `LlmSettings` defaults for timeout and max retries
    - Test `SemanticLayerSettings` default path resolution
    - Test `.env` file loading
    - _Requirements: 3.1, 6.1_

- [x] 3. Implement semantic layer parsing and validation
  - [x] 3.1 Create `src/semantic_query/semantic_layer.py` with Pydantic models
    - Implement `ColumnDef` model with `name`, `type`, `description`, `nullable` fields
    - Implement `RelationshipDef` model with `target_entity`, `cardinality`, `join_columns`, `description` fields
    - Implement `MeasureDef` model with `name`, `formula`, `aggregation`, `description` fields
    - Implement `EntityDef` model with `table_name`, `primary_key`, `description`, `columns`, `relationships`, `measures` fields
    - Implement `SemanticLayer` model with `version`, `entities` fields
    - Add complete type annotations and validation rules
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 2.4_
  
  - [x] 3.2 Implement YAML parser and validator functions
    - Implement `load_semantic_layer(path: Path) -> SemanticLayer` that loads and parses YAML file
    - Implement `validate_relationships(semantic_layer: SemanticLayer) -> None` that verifies foreign key columns exist
    - Implement `format_semantic_layer(semantic_layer: SemanticLayer) -> str` for pretty-printing
    - Implement `serialize_semantic_layer(semantic_layer: SemanticLayer) -> str` for round-trip YAML serialization
    - Add error handling for missing files, malformed YAML, validation failures
    - Use keyword arguments for all function calls
    - _Requirements: 2.1, 2.2, 2.3, 2.5, 2.6, 2.7, 2.8_
  
  - [x] `*` 3.3 Write unit tests for semantic layer parsing
    - Test valid YAML parsing with all entity types
    - Test missing file raises descriptive error
    - Test malformed YAML raises descriptive error with parse location
    - Test missing required fields validation
    - Test relationship validation rejects nonexistent foreign keys
    - Test edge cases: empty entities list, entities with no relationships, entities with no measures
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 12.1_
  
  - [x] `*` 3.4 Write property test for YAML round-trip preservation
    - **Property 1: Semantic Layer YAML Round-Trip Preservation**
    - **Validates: Requirements 2.8**
    - Use hypothesis to generate random `SemanticLayer` models with varying entity/column/relationship counts
    - Verify: serialize → parse → serialize → parse produces equivalent models
    - Configure hypothesis for 100 iterations
    - _Requirements: 2.7, 2.8, 12.5_

- [x] 4. Implement SQL validation
  - [x] 4.1 Create `src/semantic_query/sql_validator.py` with validation logic
    - Implement `ValidationResult` dataclass with `valid`, `error_message`, `forbidden_keywords` fields
    - Implement `validate_sql(sql: str) -> ValidationResult` function
    - Add keyword blocking layer: regex detection for DDL (CREATE, ALTER, DROP, TRUNCATE), forbidden DML (INSERT, UPDATE, DELETE, MERGE), procedural (DO, CALL, EXECUTE)
    - Add statement counting layer: use `sqlparse.split()` to detect multiple statements
    - Add syntactic validation layer: use `sqlparse.parse()` to verify structure
    - Return descriptive error messages with specific validation failure reasons
    - Use keyword arguments
    - _Requirements: 8.2, 8.3, 8.4, 8.5, 8.6, 8.7_
  
  - [x] `*` 4.2 Write unit tests for SQL validator with examples
    - Test valid SELECT statements pass validation
    - Test SQL with comments passes validation
    - Test SQL with string literals containing keywords passes validation
    - Test rejection returns correct error message and forbidden keywords list
    - _Requirements: 8.1, 8.7, 12.2_
  
  - [x] `*` 4.3 Write property test for multiple statement rejection
    - **Property 2: SQL Validator Rejects Multiple Statements**
    - **Validates: Requirements 8.2**
    - Use hypothesis to generate SQL strings with 2-10 SELECT statements separated by semicolons
    - Verify all are rejected with appropriate error message
    - Also test single statements without semicolons pass validation
    - _Requirements: 8.2, 12.2_
  
  - [x] `*` 4.4 Write property test for DDL keyword rejection
    - **Property 3: SQL Validator Rejects DDL Keywords**
    - **Validates: Requirements 8.3**
    - Use hypothesis to generate SQL strings with DDL keywords in various positions and case variations
    - Verify all variations are rejected
    - _Requirements: 8.3, 12.2_
  
  - [x] `*` 4.5 Write property test for forbidden DML keyword rejection
    - **Property 4: SQL Validator Rejects Forbidden DML Keywords**
    - **Validates: Requirements 8.4**
    - Use hypothesis to generate SQL strings with INSERT/UPDATE/DELETE/MERGE keywords
    - Verify rejection while confirming valid SELECT statements pass
    - _Requirements: 8.4, 12.2_
  
  - [x] `*` 4.6 Write property test for procedural keyword rejection
    - **Property 5: SQL Validator Rejects Procedural Keywords**
    - **Validates: Requirements 8.5**
    - Use hypothesis to generate SQL strings with DO/CALL/EXECUTE keywords
    - Verify rejection regardless of statement context
    - _Requirements: 8.5, 12.2_
  
  - [x] `*` 4.7 Write property test for syntax error detection
    - **Property 6: SQL Validator Detects Syntactic Invalidity**
    - **Validates: Requirements 8.6**
    - Use hypothesis to generate SQL strings with common syntax errors (mismatched parentheses, invalid operators, truncated statements)
    - Verify rejection with syntax error messages
    - _Requirements: 8.6, 12.2_

- [x] 5. Checkpoint - Verify foundation components
  - Run `uv run task tests` to verify project structure, configuration, semantic layer, and SQL validator
  - Ensure all tests pass and coverage meets 80% threshold
  - Ensure lint, format, and type checks pass
  - Fix any issues before proceeding
  - Ensure all tests pass, ask the user if questions arise.

- [x] 6. Implement database connection management
  - [x] 6.1 Create `src/semantic_query/db.py` with SQLAlchemy connection pooling
    - Implement `create_query_engine(settings: DbSettings | None = None) -> Engine` function
    - Configure connection pool: `pool_size=5`, `max_overflow=10`, `pool_pre_ping=True`, `pool_recycle=3600`
    - Implement `execute_readonly_query(engine: Engine, sql: str) -> list[dict[str, Any]]` function
    - Add error handling for connection failures, query failures
    - Use SQLAlchemy Core (no ORM)
    - Use keyword arguments for all function calls
    - Add complete type annotations and Google-style docstrings
    - _Requirements: 3.1, 3.2, 3.3, 3.6_
  
  - [x] 6.2 Add connection retry logic with tenacity
    - Implement retry decorator for `create_query_engine` with exponential backoff
    - Retry on connection errors up to 3 times
    - Use tenacity patterns from `data_ingestion/sparql_client.py`
    - _Requirements: 3.4, 3.5_
  
  - [x] `*` 6.3 Write unit tests for database connection
    - Test engine creation with custom settings
    - Test engine creation with default settings from environment
    - Test connection pool configuration values
    - Test `execute_readonly_query` with mocked engine
    - Test query execution converts result rows to dictionaries
    - Test error propagation from database
    - Test retry logic with mocked connection failures
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5_

- [x] 7. Implement LLM API client
  - [x] 7.1 Create `src/mcp/prompts.py` with text-to-SQL prompt templates
    - Implement prompt template string with placeholders for `{semantic_layer_context}` and `{question}`
    - Follow prompt engineering principles: schema context first, explicit SELECT-only constraint, structured output format
    - Add docstring explaining prompt template structure
    - _Requirements: 4.2, 4.3_
  
  - [x] 7.2 Create `src/mcp/llm_client.py` with unified LLM interface
    - Implement `LlmClient` Protocol with `generate_sql(question: str, semantic_layer_context: str, prompt_template: str) -> str` method
    - Define custom exceptions: `LlmApiError`, `LlmTimeoutError`, `LlmRateLimitError`, `LlmAuthError`, `LlmResponseError`
    - Implement `AnthropicClient` using `anthropic` SDK
    - Implement `OpenAiClient` using `openai` SDK
    - Implement `OllamaClient` using `requests` for HTTP API
    - Add retry logic with tenacity: retry on timeouts, connection errors, HTTP 429/500/502/503/504
    - Configure exponential backoff with max 3 attempts (use `LlmSettings.max_retries`)
    - Add timeout handling (use `LlmSettings.timeout_seconds`)
    - Use keyword arguments for all function calls
    - Add complete type annotations and Google-style docstrings
    - _Requirements: 4.3, 4.4, 6.1, 6.2, 6.3, 6.4, 6.6, 6.7, 6.8, 11.3, 11.4_
  
  - [x] 7.3 Implement LLM client factory function
    - Implement `create_llm_client(settings: LlmSettings) -> LlmClient` that returns appropriate client based on `LLM_PROVIDER`
    - Validate `LLM_PROVIDER` enum value and raise descriptive error for invalid values
    - _Requirements: 6.1, 6.5_
  
  - [x] `*` 7.4 Write unit tests for LLM client with mocked APIs
    - Test `AnthropicClient` with mocked `anthropic` SDK responses
    - Test `OpenAiClient` with mocked `openai` SDK responses
    - Test `OllamaClient` with mocked `requests` responses using `requests-mock`
    - Test retry logic with mocked transient failures (timeout, 429, 500)
    - Test timeout handling raises `LlmTimeoutError`
    - Test authentication error handling raises `LlmAuthError`
    - Test rate limit error handling raises `LlmRateLimitError` with retry-after if available
    - Test invalid provider raises descriptive error in factory function
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 6.7, 6.8, 12.3_

- [x] 8. Create semantic layer YAML definition
  - [x] 8.1 Create `mcp/semantic_layer.yaml` with gold schema entities
    - Define `continent` entity with all columns from `gold.continent` table
    - Define `country` entity with all columns from `gold.country` table
    - Define `country_continent` bridge entity with all columns from `gold.country_continent` table
    - Define `airport` entity with all columns from `gold.airport` table
    - Add business-friendly descriptions for each entity and column
    - Define relationships: country→continent (many-to-many via country_continent), airport→country (many-to-one)
    - Add measures for each entity (continent_count, country_count, airport_count, total_area, total_population)
    - Follow YAML schema format from design document
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7_
  
  - [x] `*` 8.2 Write integration test to validate semantic_layer.yaml
    - Test loading semantic_layer.yaml succeeds
    - Test all entities parse correctly
    - Test all relationships validate (foreign key columns exist)
    - Test round-trip serialization produces valid YAML
    - _Requirements: 2.1, 2.5, 2.6, 2.7, 2.8_

- [x] 9. Implement FastMCP server with tools
  - [x] 9.1 Create `src/mcp/server.py` with FastMCP application
    - Create FastMCP app with name "semantic-query-server"
    - Implement startup validation: load semantic layer, validate LLM config, test database connection with `SELECT 1`
    - Implement shutdown handler: close database connection pool gracefully
    - Add logging for startup, shutdown, validation results at INFO level
    - Register SIGTERM/SIGINT handlers
    - Use keyword arguments for all function calls
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7_
  
  - [x] 9.2 Implement `query_database` MCP tool
    - Decorate function with `@mcp.tool()`
    - Accept `question: str` parameter
    - Load semantic layer and format for LLM context using `format_semantic_layer`
    - Load prompt template from `prompts.py`
    - Call LLM client to generate SQL
    - Validate generated SQL with `validate_sql`
    - Execute validated SQL with `execute_readonly_query`
    - Return dictionary with `results`, `sql`, `row_count` on success
    - Return dictionary with `error`, `sql` on validation or execution failure
    - Log natural language question, generated SQL, execution time at INFO level
    - Log errors at ERROR level
    - Add complete type annotations and Google-style docstrings
    - _Requirements: 4.1, 4.2, 4.3, 4.5, 4.6, 4.7, 4.8, 4.9, 4.10, 4.11, 8.1, 11.1, 11.2, 11.6_
  
  - [x] 9.3 Implement `get_schema` MCP tool
    - Decorate function with `@mcp.tool()`
    - Load semantic layer
    - Format as dictionary with `entities`, `relationships`, `measures` lists
    - Return JSON-serializable structure
    - Add complete type annotations and Google-style docstrings
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5_
  
  - [x] `*` 9.4 Write integration tests for MCP server
    - Create test database with sample gold schema data (2-3 continents, 5-10 countries, 10-20 airports)
    - Test `query_database` tool with mocked LLM responses (valid SELECT, forbidden keywords, syntax errors)
    - Test `query_database` tool executes real queries against test database
    - Test `query_database` tool returns correct result structure on success
    - Test `query_database` tool returns correct error structure on validation failure
    - Test `query_database` tool returns correct error structure on execution failure
    - Test `get_schema` tool returns correct schema structure
    - Test startup validation with valid configuration
    - Test startup validation with invalid semantic layer YAML
    - Test startup validation with invalid LLM configuration
    - Test startup validation with database connection failure
    - _Requirements: 4.1, 4.6, 4.7, 4.8, 4.9, 4.10, 5.1, 5.5, 7.1, 7.2, 7.3, 11.1, 11.2, 11.5, 12.4_

- [x] 10. Checkpoint - Verify MCP server integration
  - Run `uv run task tests` to verify all components integrate correctly
  - Manually test MCP server startup with valid configuration
  - Manually test `query_database` tool with sample questions
  - Manually test `get_schema` tool
  - Ensure all tests pass and coverage meets 80% threshold
  - Fix any integration issues
  - Ensure all tests pass, ask the user if questions arise.

- [x] 11. Create Docker integration
  - [x] 11.1 Create `mcp/Dockerfile` with multi-stage build
    - Builder stage: use `python:3.14.6-slim`, install uv, copy `pyproject.toml` and `uv.lock`, run `uv sync --frozen`
    - Runtime stage: use `python:3.14.6-slim`, create non-root `app` user (uid 1000), copy `.venv` from builder
    - Copy `src/` directory and `semantic_layer.yaml` into image
    - Set `PATH` to include `.venv/bin`
    - Set `USER app`
    - Set `CMD` to run `python -m mcp.server`
    - _Requirements: 9.1, 9.2, 9.7_
  
  - [x] 11.2 Add MCP service to `docker-compose.yaml`
    - Add `mcp` service with build context `./mcp`
    - Add `depends_on` for `flyway-init` with `condition: service_completed_successfully`
    - Pass `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_DATABASE` environment variables
    - Pass `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL` environment variables from shell environment
    - Expose port 8000
    - Add to `semantic-mcp-network` network
    - _Requirements: 9.3, 9.4, 9.5, 9.6_
  
  - [x] `*` 11.3 Write integration test for Docker Compose stack
    - Test `docker compose up --build mcp` succeeds
    - Test MCP service starts after `flyway-init` completes
    - Test MCP service logs indicate successful startup validation
    - Test MCP service can connect to postgres service
    - _Requirements: 9.1, 9.3, 9.4, 9.5_

- [x] 12. Add documentation and final polish
  - [x] 12.1 Update `mcp/README.md` with usage instructions
    - Document environment variables required for LLM configuration
    - Provide examples for Claude (Anthropic), GPT-4 (OpenAI), and local Ollama
    - Document Docker Compose usage
    - Document MCP tool interfaces and expected inputs/outputs
    - Add example natural language questions
    - _Requirements: 10.11_
  
  - [x] 12.2 Update `mcp/AGENTS.md` with AI assistant instructions
    - Document module responsibilities and design patterns
    - Document keyword argument convention
    - Document testing requirements and coverage gates
    - Document semantic layer update process
    - Reference design document and requirements document
    - _Requirements: 10.10_
  
  - [x] 12.3 Update root `AGENTS.md` to reference mcp sub-project
    - Add `mcp/` directory description to repository layout section
    - Add MCP service to service topology section
    - Document that MCP service depends on `flyway-init`
    - _Requirements: 10.10_
  
  - [x] 12.4 Update `CHANGELOG.md` with new feature
    - Add entry for MCP server feature under appropriate version
    - Describe natural language query capability
    - Describe semantic layer YAML configuration
    - Describe multi-LLM support (Claude, GPT-4, Ollama)
    - Follow Keep a Changelog format
    - _Requirements: 10.11_
  
  - [x] 12.5 Increment `VERSION` file
    - Bump minor version (e.g., 0.2.0 → 0.3.0) for new feature
    - Ensure version matches CHANGELOG.md heading
    - _Requirements: 10.9_

- [x] 13. Final checkpoint - Complete verification
  - Run full test suite: `uv run task tests` in `semantic-query-server/` directory
  - Verify 80% code coverage threshold met
  - Verify lint, format, and type checks pass
  - Build and test Docker image: `docker compose up --build semantic-query-server`
  - Test end-to-end: submit natural language question via MCP client and verify results
  - Test with multiple LLM providers (Claude, GPT-4, Ollama if available)
  - Test error scenarios: invalid SQL, database errors, LLM timeouts
  - Verify all acceptance criteria from requirements document are met
  - Ensure all tests pass, ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional property-based tests and can be skipped for faster MVP (though they provide strong correctness guarantees)
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation and early error detection
- Property tests validate universal correctness properties from the design document
- Unit tests validate specific examples and edge cases
- Integration tests validate end-to-end flows with real database and mocked LLM
- The implementation follows `data_ingestion` conventions: Python 3.14.6, uv, SQLAlchemy Core, keyword arguments, Google-style docstrings, ruff/ty/pytest
- The semantic layer YAML file is the single source of truth for schema definitions and can be updated without code changes
- LLM provider is configurable via environment variables, allowing switching between Claude, GPT-4, and Ollama without code changes
- SQL validation is multi-layered: keyword blocking, statement counting, syntactic structure validation

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1"] },
    { "id": 1, "tasks": ["2.1", "3.1", "7.1"] },
    { "id": 2, "tasks": ["2.2", "3.2", "4.1"] },
    { "id": 3, "tasks": ["3.3", "3.4", "4.2", "4.3", "4.4", "4.5", "4.6", "4.7", "6.1"] },
    { "id": 4, "tasks": ["6.2", "7.2"] },
    { "id": 5, "tasks": ["6.3", "7.3"] },
    { "id": 6, "tasks": ["7.4", "8.1"] },
    { "id": 7, "tasks": ["8.2", "9.1"] },
    { "id": 8, "tasks": ["9.2", "9.3"] },
    { "id": 9, "tasks": ["9.4"] },
    { "id": 10, "tasks": ["11.1", "11.2"] },
    { "id": 11, "tasks": ["11.3", "12.1", "12.2", "12.3", "12.4", "12.5"] }
  ]
}
```
