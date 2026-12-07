# Requirements Document

## Introduction

This document specifies the requirements for a FastMCP-based Model Context Protocol server that provides natural language query capabilities over the gold-layer dimensional model in the semantic-mcp-playground database. The server uses a YAML-based semantic layer to translate natural language questions into valid PostgreSQL queries and return results.

The MCP Server bridges the gap between human-readable business questions ("Which countries are in Europe?", "How many airports does France have?") and the underlying gold schema's dimensional model (continent, country, country_continent bridge, airport fact table).

## Glossary

- **MCP_Server**: The FastMCP-based service that exposes tools for natural language querying
- **Semantic_Layer**: A YAML file describing the gold schema's entities, relationships, columns, measures, and business-friendly descriptions
- **LLM_API**: An external language model API (Claude, GPT-4, or Ollama) used to generate SQL from natural language
- **Gold_Schema**: The `gold` schema in Postgres containing dimension tables (continent, country) and fact tables (airport) with a bridge table (country_continent)
- **Text_to_SQL**: The process of converting a natural language question into a valid PostgreSQL query
- **Query_Tool**: The MCP tool that accepts natural language questions and returns query results
- **Schema_Tool**: The MCP tool that returns semantic layer schema information
- **Database_Connection**: The SQLAlchemy connection to the Postgres database using `DB_*` environment variables

## Requirements

### Requirement 1: Semantic Layer Definition

**User Story:** As a developer, I want a YAML semantic layer definition, so that the LLM has structured context about the gold schema to generate accurate SQL.

#### Acceptance Criteria

1. THE Semantic_Layer SHALL define all entities from the gold schema (continent, country, country_continent, airport)
2. FOR EACH entity, THE Semantic_Layer SHALL specify the table name, primary key columns, and business description
3. FOR EACH entity, THE Semantic_Layer SHALL list all column names with business-friendly descriptions and data types
4. THE Semantic_Layer SHALL define relationships between entities (country→continent via country_continent bridge, airport→country via foreign key)
5. THE Semantic_Layer SHALL specify relationship cardinality (many-to-many for country↔continent, many-to-one for airport→country)
6. WHERE measures or calculated fields are defined, THE Semantic_Layer SHALL specify the calculation formula and aggregation type
7. THE Semantic_Layer SHALL be stored as a YAML file readable by the MCP_Server at startup

### Requirement 2: YAML Parser and Validator

**User Story:** As a developer, I want to parse and validate the semantic layer YAML, so that the MCP_Server fails fast on malformed semantic layer definitions.

#### Acceptance Criteria

1. WHEN the MCP_Server starts, THE YAML_Parser SHALL load the semantic layer file from a configured path
2. IF the semantic layer file does not exist, THEN THE YAML_Parser SHALL raise a descriptive error
3. IF the semantic layer YAML is malformed, THEN THE YAML_Parser SHALL raise a descriptive error with the parse failure location
4. THE YAML_Parser SHALL deserialize the semantic layer into a typed Pydantic model
5. THE Semantic_Layer_Validator SHALL verify that all required fields are present (entities, columns, relationships)
6. THE Semantic_Layer_Validator SHALL verify that referenced foreign key columns exist in both source and target entities
7. FOR ALL valid semantic layer files, THE Pretty_Printer SHALL format the semantic layer back into valid YAML
8. FOR ALL valid semantic layer Pydantic models, parsing the YAML then printing it then parsing again SHALL produce an equivalent model (round-trip property)

### Requirement 3: Database Connection Management

**User Story:** As a developer, I want the MCP_Server to connect to Postgres using environment variables, so that database credentials are externalized and consistent with other sub-projects.

#### Acceptance Criteria

1. THE Database_Connection SHALL read connection parameters from `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_DATABASE` environment variables
2. THE Database_Connection SHALL use SQLAlchemy Core (not ORM) for query execution
3. THE Database_Connection SHALL use a connection pool with configurable min/max connections
4. WHEN a database connection fails, THE Database_Connection SHALL retry up to 3 times with exponential backoff
5. IF all connection retries fail, THEN THE MCP_Server SHALL log the error and raise an exception
6. THE Database_Connection SHALL execute queries against the `gold` schema by default

### Requirement 4: Natural Language Query Tool

**User Story:** As a user, I want to ask natural language questions about airports, countries, and continents, so that I can explore the data without writing SQL.

#### Acceptance Criteria

1. THE Query_Tool SHALL accept a natural language question as a string parameter
2. WHEN the Query_Tool receives a question, THE Query_Tool SHALL construct a prompt containing the question and the semantic layer definition
3. THE Query_Tool SHALL send the prompt to the configured LLM_API
4. THE LLM_API_Client SHALL support multiple providers (Claude via Anthropic API, GPT-4 via OpenAI API, local models via Ollama API)
5. THE Query_Tool SHALL extract the generated SQL query from the LLM_API response
6. THE Query_Tool SHALL validate that the generated SQL only contains SELECT statements (no INSERT, UPDATE, DELETE, DROP, ALTER, CREATE)
7. IF the generated SQL contains forbidden statements, THEN THE Query_Tool SHALL return an error without executing the query
8. THE Query_Tool SHALL execute the validated SQL against the Database_Connection
9. THE Query_Tool SHALL return query results as a JSON-serializable structure (list of dictionaries with column names as keys)
10. IF SQL execution fails, THEN THE Query_Tool SHALL return the SQL error message and the generated SQL for debugging
11. THE Query_Tool SHALL log the natural language question, generated SQL, and execution time for observability

### Requirement 5: Schema Information Tool

**User Story:** As a user, I want to retrieve semantic layer schema information, so that I can understand what entities and relationships are available to query.

#### Acceptance Criteria

1. THE Schema_Tool SHALL return the complete semantic layer definition as a JSON structure
2. THE Schema_Tool SHALL include entity names, descriptions, and column lists in the response
3. THE Schema_Tool SHALL include relationship definitions with cardinality in the response
4. WHERE measures are defined, THE Schema_Tool SHALL include measure names, formulas, and aggregation types in the response
5. THE Schema_Tool SHALL format the response in a human-readable structure suitable for display in an MCP client

### Requirement 6: LLM API Client Configuration

**User Story:** As a developer, I want to configure which LLM API to use, so that I can switch between Claude, GPT-4, and local Ollama models without code changes.

#### Acceptance Criteria

1. THE LLM_API_Client SHALL read configuration from `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL` environment variables
2. WHEN `LLM_PROVIDER` is "anthropic", THE LLM_API_Client SHALL use the Anthropic SDK with the configured API key and model
3. WHEN `LLM_PROVIDER` is "openai", THE LLM_API_Client SHALL use the OpenAI SDK with the configured API key and model
4. WHEN `LLM_PROVIDER` is "ollama", THE LLM_API_Client SHALL use the Ollama API at the configured base URL with the configured model
5. IF `LLM_PROVIDER` is not recognized, THEN THE LLM_API_Client SHALL raise a descriptive error at startup
6. THE LLM_API_Client SHALL retry failed API calls up to 3 times with exponential backoff for transient errors (timeouts, 429, 500-level responses)
7. THE LLM_API_Client SHALL set a configurable timeout (default 30 seconds) for all API calls
8. IF an API call exceeds the timeout, THEN THE LLM_API_Client SHALL raise a timeout error

### Requirement 7: FastMCP Server Lifecycle

**User Story:** As a developer, I want the MCP_Server to start up cleanly and handle errors gracefully, so that it integrates reliably into the Docker Compose stack.

#### Acceptance Criteria

1. WHEN the MCP_Server starts, THE MCP_Server SHALL load and validate the Semantic_Layer
2. WHEN the MCP_Server starts, THE MCP_Server SHALL validate the LLM_API_Client configuration
3. WHEN the MCP_Server starts, THE MCP_Server SHALL establish a Database_Connection and verify connectivity with a simple query
4. IF any startup validation fails, THEN THE MCP_Server SHALL log a descriptive error and exit with a non-zero exit code
5. WHEN the MCP_Server receives a shutdown signal (SIGTERM, SIGINT), THE MCP_Server SHALL close the Database_Connection gracefully
6. THE MCP_Server SHALL log startup, shutdown, and tool invocation events at INFO level
7. THE MCP_Server SHALL log errors and exceptions at ERROR level with full stack traces

### Requirement 8: SQL Injection Prevention

**User Story:** As a security-conscious developer, I want the MCP_Server to prevent SQL injection, so that malicious or accidental prompt injection cannot compromise the database.

#### Acceptance Criteria

1. THE Query_Tool SHALL only execute queries generated by the LLM_API (not user-supplied SQL directly)
2. THE SQL_Validator SHALL reject any SQL containing multiple statements separated by semicolons
3. THE SQL_Validator SHALL reject any SQL containing DDL keywords (CREATE, ALTER, DROP, TRUNCATE)
4. THE SQL_Validator SHALL reject any SQL containing DML keywords other than SELECT (INSERT, UPDATE, DELETE, MERGE)
5. THE SQL_Validator SHALL reject any SQL containing procedural keywords (DO, CALL, EXECUTE)
6. THE SQL_Validator SHALL use a SQL parser (sqlparse or similar) to validate syntax before execution
7. IF the SQL_Validator detects forbidden patterns, THEN THE Query_Tool SHALL return an error without executing the query

### Requirement 9: Docker Integration

**User Story:** As a developer, I want the MCP_Server to run as a Docker Compose service, so that it integrates with the existing stack and shares the same database instance.

#### Acceptance Criteria

1. THE MCP_Docker_Image SHALL use a multi-stage build (builder stage with `uv sync --frozen`, runtime stage with non-root user)
2. THE MCP_Docker_Image SHALL copy the semantic layer YAML file into the image at build time
3. THE MCP_Service SHALL depend on `flyway-init` completing successfully (not just `postgres` being healthy)
4. THE MCP_Service SHALL receive `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_DATABASE` environment variables from docker-compose.yaml
5. THE MCP_Service SHALL receive `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL` environment variables from docker-compose.yaml
6. THE MCP_Service SHALL expose the FastMCP server on a configurable port (default 8000)
7. THE MCP_Service SHALL use the same Python version requirement as data_ingestion (>=3.14.6)

### Requirement 10: Python Package Structure

**User Story:** As a developer, I want the mcp sub-project to follow the same conventions as data_ingestion, so that the codebase is consistent and maintainable.

#### Acceptance Criteria

1. THE MCP_Package SHALL be managed with `uv` (not pip or poetry)
2. THE MCP_Package SHALL use Python >=3.14.6
3. THE MCP_Package SHALL use `ruff` for linting and formatting with `select = ["ALL"]` and the same ignore patterns as data_ingestion
4. THE MCP_Package SHALL use `ty` for type checking with strict settings
5. THE MCP_Package SHALL use `pytest` for unit tests with 80% coverage gate
6. THE MCP_Package SHALL use `taskipy` for task running (`unit`, `coverage`, `check-lint`, `lint`, `check-format`, `format`, `check-types`, `badge`, `tests`)
7. THE MCP_Package SHALL use Google-style docstrings
8. THE MCP_Package SHALL use keyword arguments for function calls (not positional arguments) except where impossible
9. THE MCP_Package SHALL have a fixed `version = "0.1.0"` in pyproject.toml (repo version lives in `../VERSION`)
10. THE MCP_Package SHALL include an `mcp/AGENTS.md` file documenting project-specific conventions for AI assistants
11. THE MCP_Package SHALL include an `mcp/README.md` file explaining the purpose for human readers

### Requirement 11: Error Handling and User Feedback

**User Story:** As a user, I want clear error messages when queries fail, so that I can understand what went wrong and how to fix it.

#### Acceptance Criteria

1. WHEN the LLM_API generates invalid SQL, THE Query_Tool SHALL return an error message containing the generated SQL and the validation failure reason
2. WHEN SQL execution fails with a database error, THE Query_Tool SHALL return an error message containing the SQL error text and the generated SQL
3. WHEN the LLM_API call times out, THE Query_Tool SHALL return an error message indicating the timeout and suggesting retry
4. WHEN the LLM_API rate limit is exceeded, THE Query_Tool SHALL return an error message indicating rate limiting and the retry-after duration if available
5. WHEN the natural language question is ambiguous and the LLM_API requests clarification, THE Query_Tool SHALL return the clarification request to the user
6. THE Query_Tool SHALL not expose database credentials, internal paths, or sensitive configuration in error messages

### Requirement 12: Testing Strategy

**User Story:** As a developer, I want comprehensive tests for the MCP_Server, so that I can verify correctness and prevent regressions.

#### Acceptance Criteria

1. THE Test_Suite SHALL include unit tests for the YAML_Parser with valid and malformed YAML files
2. THE Test_Suite SHALL include unit tests for the SQL_Validator with allowed and forbidden SQL patterns
3. THE Test_Suite SHALL include unit tests for the LLM_API_Client with mocked API responses for each provider (anthropic, openai, ollama)
4. THE Test_Suite SHALL include integration tests for the Query_Tool with a test database containing sample gold schema data
5. THE Test_Suite SHALL include tests for the round-trip property of the YAML parser (parse → print → parse)
6. THE Test_Suite SHALL achieve at least 80% code coverage
7. THE Test_Suite SHALL run in CI on every pull request via `uv run task tests`

