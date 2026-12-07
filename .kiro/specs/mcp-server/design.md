# Design Document: MCP Server for Natural Language Querying

## Overview

The MCP server provides natural language query capabilities over the gold-layer dimensional model in the
semantic-mcp-playground database. It exposes Model Context Protocol (MCP) tools that accept business questions ("Which
countries are in Europe?", "How many airports does France have?") and return structured query results.

The server uses a YAML-based semantic layer to translate natural language into valid PostgreSQL queries. An external LLM
API (Claude, GPT-4, or Ollama) generates SQL from the natural language question combined with semantic layer context.
The generated SQL is validated before execution to prevent SQL injection and destructive operations.

This design follows the established patterns from `data_ingestion`: environment-driven configuration, SQLAlchemy Core
(no ORM), keyword-argument function calls, and identical tooling (`uv`, `ruff`, `ty`, `pytest`, `taskipy`).

## Architecture

```mermaid
graph TB
    subgraph "MCP Client (Claude Desktop, Cursor, etc.)"
        Client[MCP Client]
    end

    subgraph "MCP Server Process"
        FastMCP[FastMCP Framework]
        QueryTool[Query Tool]
        SchemaTool[Schema Tool]
        SemanticLayer[Semantic Layer Loader]
        LLMClient[LLM API Client]
        SQLValidator[SQL Validator]
        DBConnection[Database Connection Pool]
    end

    subgraph "External Services"
        LLM[LLM API: Claude/GPT-4/Ollama]
        Postgres[(PostgreSQL gold schema)]
    end

    Client -->|MCP Protocol| FastMCP
    FastMCP -->|Tool Invocation| QueryTool
    FastMCP -->|Tool Invocation| SchemaTool
    QueryTool -->|Load Schema| SemanticLayer
    QueryTool -->|Generate SQL| LLMClient
    QueryTool -->|Validate SQL| SQLValidator
    QueryTool -->|Execute Query| DBConnection
    SchemaTool -->|Load Schema| SemanticLayer
    LLMClient -->|API Call| LLM
    DBConnection -->|SQL Query| Postgres
    style FastMCP fill: #e1f5ff
    style QueryTool fill: #fff4e1
    style SchemaTool fill: #fff4e1
    style SemanticLayer fill: #e8f5e9
    style LLMClient fill: #fce4ec
    style SQLValidator fill: #fce4ec
    style DBConnection fill: #f3e5f5
```

**Key Design Decisions:**

1. **FastMCP Framework:** ([gofastmcp.com](https://gofastmcp.com/tutorials/create-mcp-server)) Lightweight Python
   framework that simplifies MCP server implementation. Tools are defined with decorated functions, and FastMCP handles
   protocol serialization automatically.

2. **Semantic Layer as YAML:** Business-friendly schema descriptions live in a version-controlled YAML file, separate
   from code. This allows schema evolution without code changes and provides clear documentation for LLM context.

3. **LLM-Generated SQL:**
   ([alienroad.com text-to-SQL best practices](https://alienroad.com/text-to-sql-generation-with-llms-best-practices/))
   The LLM receives the natural language question and the full semantic layer definition, then generates SQL. This
   approach leverages the LLM's understanding of SQL semantics rather than building a custom query builder.

4. **Multi-Layered SQL Validation:** Keyword-based blocking catches obvious dangerous operations (DDL, DML except
   SELECT), while `sqlparse` provides syntactic structure validation. Note: `sqlparse` is non-validating
   ([sqlparse.readthedocs.io](https://sqlparse.readthedocs.io/en/stable/intro.html)) and no longer actively maintained,
   but remains suitable for basic structural checks. For production use, consider supplementing with additional
   validation layers.

5. **SQLAlchemy Core Only:** Matches `data_ingestion` convention. No ORM overhead for read-only query execution.

## Components and Interfaces

### Directory Structure

```
mcp/
├── .dockerignore
├── .pre-commit-config.yaml
├── .python-version              # 3.14.6
├── .secrets.baseline.json
├── AGENTS.md                    # AI assistant instructions
├── Dockerfile                   # Multi-stage build
├── README.md                    # Human-oriented docs
├── pyproject.toml               # uv project config
├── uv.lock
├── semantic_layer.yaml          # YAML semantic layer definition
├── src/
│   └── mcp/
│       ├── __init__.py
│       ├── py.typed
│       ├── config.py            # Pydantic settings (DB_*, LLM_*, SEMANTIC_LAYER_PATH)
│       ├── server.py            # FastMCP app with tool definitions
│       ├── semantic_layer.py    # YAML parser, validator, Pydantic models
│       ├── llm_client.py        # LLM API client (Anthropic, OpenAI, Ollama)
│       ├── sql_validator.py     # Keyword blocking + sqlparse validation
│       ├── db.py                # SQLAlchemy engine, connection pooling
│       └── prompts.py           # Text-to-SQL prompt templates
└── tests/
    └── unit/
        ├── __init__.py
        ├── test_semantic_layer.py
        ├── test_sql_validator.py
        ├── test_llm_client.py
        ├── test_db.py
        └── test_server.py       # Integration tests with test database
```

### Module Responsibilities

#### `config.py`

Pydantic settings models for environment-driven configuration:

- `DbSettings`: `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_DATABASE` (reuses exact pattern from
  `data_ingestion/config.py`)
- `LlmSettings`: `LLM_PROVIDER` (anthropic|openai|ollama), `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL` (for Ollama),
  `LLM_TIMEOUT_SECONDS` (default 30), `LLM_MAX_RETRIES` (default 3)
- `SemanticLayerSettings`: `SEMANTIC_LAYER_PATH` (default: `semantic_layer.yaml` relative to package root)

All settings use `pydantic-settings` with `env_prefix` and `.env` file support.

#### `semantic_layer.py`

YAML semantic layer parser and validator:

**Pydantic Models:**

```python
class ColumnDef(BaseModel):
    name: str
    type: str  # PostgreSQL type (TEXT, BIGINT, NUMERIC, etc.)
    description: str  # Business-friendly description
    nullable: bool = False


class RelationshipDef(BaseModel):
    target_entity: str
    cardinality: str  # "one-to-many", "many-to-many", "many-to-one"
    join_columns: dict[str, str]  # source_col -> target_col mapping
    description: str


class MeasureDef(BaseModel):
    name: str
    formula: str  # SQL expression (e.g., "COUNT(*)", "SUM(area_km2)")
    aggregation: str  # "sum", "count", "avg", etc.
    description: str


class EntityDef(BaseModel):
    table_name: str  # e.g., "gold.continent"
    primary_key: list[str]  # Column names
    description: str
    columns: list[ColumnDef]
    relationships: list[RelationshipDef] = []
    measures: list[MeasureDef] = []


class SemanticLayer(BaseModel):
    version: str  # Semantic layer schema version
    entities: dict[str, EntityDef]  # entity_name -> EntityDef
```

**Key Functions:**

- `load_semantic_layer(path: Path) -> SemanticLayer`: Load and parse YAML, validate with Pydantic
- `validate_relationships(semantic_layer: SemanticLayer) -> None`: Verify foreign key columns exist in both source and
  target entities
- `format_semantic_layer(semantic_layer: SemanticLayer) -> str`: Pretty-print for LLM context
- `serialize_semantic_layer(semantic_layer: SemanticLayer) -> str`: Round-trip YAML serialization

**Validation Rules:**

1. All referenced foreign key columns must exist in both source and target entities
2. Entity names must be unique
3. Column names within an entity must be unique
4. `table_name` must follow PostgreSQL schema.table format
5. Primary key columns must exist in the entity's column list

#### `llm_client.py`

Unified interface to multiple LLM providers:

**Interface:**

```python
class LlmClient(Protocol):
    def generate_sql(
            self,
            question: str,
            semantic_layer_context: str,
            prompt_template: str
    ) -> str:
        """Generate SQL from natural language question.
        
        Parameters:
            question: Natural language question from user
            semantic_layer_context: Formatted semantic layer definition
            prompt_template: Text-to-SQL prompt template
            
        Returns:
            Generated SQL query string
            
        Raises:
            LlmApiError: On API failures (timeout, rate limit, etc.)
        """
```

**Implementations:**

- `AnthropicClient`: Uses `anthropic` SDK with retry logic
- `OpenAiClient`: Uses `openai` SDK with retry logic
- `OllamaClient`: Uses `requests` for local Ollama API

**Retry Strategy:**
([tenacity pattern from data_ingestion/sparql_client.py](https://github.com/scotthorban/semantic-mcp-playground/blob/main/data_ingestion/src/data_ingestion/sparql_client.py))

- Retry on: timeouts, connection errors, HTTP 429/500/502/503/504
- Exponential backoff with configurable base delay
- Max 3 attempts (configurable via `LlmSettings.max_retries`)

**Error Handling:**

- Timeout errors: raise `LlmTimeoutError` with retry suggestion
- Rate limit errors: raise `LlmRateLimitError` with retry-after duration if available
- Authentication errors: raise `LlmAuthError` (non-retryable)
- Invalid responses: raise `LlmResponseError` with details

#### `sql_validator.py`

Multi-layered SQL validation to prevent SQL injection and destructive operations:

**Validation Layers:**

1. **Keyword Blocking:**
   ([dpriver.com prompt engineering security limits](https://www.dpriver.com/blog/prompt-engineering-cannot-secure-llm-generated-sql/))
    - Block DDL: `CREATE`, `ALTER`, `DROP`, `TRUNCATE`
    - Block DML except SELECT: `INSERT`, `UPDATE`, `DELETE`, `MERGE`
    - Block procedural: `DO`, `CALL`, `EXECUTE`, `COPY`
    - Case-insensitive regex matching on token boundaries

2. **Statement Counting:**
    - Use `sqlparse.split()` to detect multiple statements
    - Only single SELECT statements allowed

3. **Syntactic Structure Validation:**
    - Parse with `sqlparse.parse()` to verify syntactic validity
    - Check top-level statement type is `SELECT`
    - Note: `sqlparse` is intentionally non-validating and will parse invalid SQL, so this layer catches gross
      structural errors only

**Interface:**

```python
def validate_sql(sql: str) -> ValidationResult:
    """Validate generated SQL for safety and correctness.
    
    Parameters:
        sql: SQL string to validate
        
    Returns:
        ValidationResult with status (valid|invalid) and error details if invalid
    """


@dataclass
class ValidationResult:
    valid: bool
    error_message: str | None
    forbidden_keywords: list[str] | None
```

**Design Note:** Content rephrased for compliance — validation cannot prove correctness or cost-safety, only catch
obvious dangerous patterns. Consider supplementing with query cost estimation and schema-level authorization checks for
production use.

#### `db.py`

SQLAlchemy connection pooling for read-only queries:

**Configuration:** ([SQLAlchemy pooling docs](https://docs.sqlalchemy.org/en/21/core/pooling.html))

```python
def create_query_engine(settings: DbSettings | None = None) -> Engine:
    """Create SQLAlchemy Engine with connection pooling.
    
    Parameters:
        settings: Database connection settings (defaults to DbSettings() from env)
        
    Returns:
        SQLAlchemy Engine configured for read-only query workload
    """
    settings = settings or DbSettings()

    return create_engine(
        url=settings.sqlalchemy_url,
        pool_size=5,  # Reasonable for single-instance MCP server
        max_overflow=10,  # Allow bursts up to 15 total connections
        pool_pre_ping=True,  # Verify connections before checkout
        pool_recycle=3600,  # Recycle connections after 1 hour
        echo=False,  # No SQL logging (use logger instead)
    )
```

**Pool Sizing Rationale:**
([dev.to PostgreSQL pooling tradeoffs](https://dev.to/uaslimcreate/postgresql-connection-pooling-in-fastapi-pgbouncer-vs-sqlalchemy-queuepool-vs-renders-native-2hjo))

- MCP server is single-process with low concurrent query load (typically 1-2 active queries)
- `pool_size=5` provides enough headroom without holding excessive idle connections
- `max_overflow=10` handles burst scenarios (multiple MCP clients querying simultaneously)
- Postgres connection limits won't be exhausted (this service uses max 15 connections)

**Query Execution:**

```python
def execute_readonly_query(engine: Engine, sql: str) -> list[dict[str, Any]]:
    """Execute a validated SELECT query and return results.
    
    Parameters:
        engine: SQLAlchemy Engine
        sql: Validated SQL SELECT statement
        
    Returns:
        List of result rows as dictionaries (column_name -> value)
        
    Raises:
        DatabaseError: On query execution failures
    """
```

#### `prompts.py`

Text-to-SQL prompt templates:

**Template Structure:** ([arxiv.org text-to-SQL prompting research](https://arxiv.org/pdf/2305.12586))

```
You are a PostgreSQL query generator. Given a natural language question and a database schema description, generate a valid PostgreSQL SELECT query that answers the question.

## Schema Description

{semantic_layer_context}

## Instructions

1. Generate ONLY a SELECT query. Do not include any other SQL statements.
2. Use fully qualified table names (schema.table).
3. Use appropriate JOINs based on the relationships defined in the schema.
4. Return the SQL query without any markdown formatting or explanations.
5. If the question cannot be answered with the available schema, return an empty SELECT.

## Question

{question}

## SQL Query
```

**Key Prompt Engineering Principles:**

1. **Explicit constraints:** Clearly state SELECT-only requirement
2. **Schema context first:** Provide full semantic layer before the question
3. **Structured output:** Request raw SQL without markdown/formatting
4. **Error handling:** Instruct LLM on ambiguous questions
5. **No few-shot examples:** Keep prompt concise; examples would bloat context unnecessarily for this narrow domain

#### `server.py`

FastMCP application with tool definitions:

```python
from fastmcp import FastMCP

mcp = FastMCP(name="semantic-query-server")


@mcp.tool()
def query_database(question: str) -> dict[str, Any]:
    """Execute a natural language query against the gold layer.
    
    Parameters:
        question: Natural language question (e.g., "Which countries are in Europe?")
        
    Returns:
        Dictionary with:
        - results: List of result rows
        - sql: Generated SQL query (for transparency/debugging)
        - row_count: Number of rows returned
    
    On error, returns:
        - error: Error message
        - sql: Generated SQL if available
    """
    # 1. Load semantic layer
    # 2. Format semantic layer for LLM context
    # 3. Call LLM to generate SQL
    # 4. Validate SQL
    # 5. Execute query and return results


@mcp.tool()
def get_schema() -> dict[str, Any]:
    """Retrieve the semantic layer schema definition.
    
    Returns:
        Dictionary with:
        - entities: List of entities with descriptions
        - relationships: List of relationships with cardinality
        - measures: List of available measures
    """
    # Load and format semantic layer for display
```

**Startup Validation:**

- Load and validate semantic layer YAML
- Validate LLM configuration (provider, API key if required)
- Test database connection with simple query (`SELECT 1`)
- Log all validation results at INFO level

**Shutdown Handling:**

- Register SIGTERM/SIGINT handlers
- Close database connection pool gracefully
- Log shutdown event

## Data Models

### Semantic Layer YAML Schema

```yaml
version: "1.0"

entities:
  continent:
    table_name: "gold.continent"
    primary_key: [ "continent_id" ]
    description: "Geographic continents of the world"
    columns:
      - name: "continent_id"
        type: "BIGINT"
        description: "Unique Wikidata identifier for the continent"
        nullable: false
      - name: "continent_name"
        type: "TEXT"
        description: "Name of the continent (e.g., Europe, Africa)"
        nullable: false
      - name: "area_km2"
        type: "NUMERIC"
        description: "Total land area in square kilometers"
        nullable: true
      - name: "population"
        type: "NUMERIC"
        description: "Total population (rounded to significant figures)"
        nullable: true
      - name: "data_source"
        type: "TEXT"
        description: "Source system (e.g., wikidata)"
        nullable: false
      - name: "inserted_at"
        type: "TIMESTAMPTZ"
        description: "Timestamp when the row was inserted"
        nullable: false
    measures:
      - name: "total_area"
        formula: "SUM(area_km2)"
        aggregation: "sum"
        description: "Total land area across selected continents"
      - name: "total_population"
        formula: "SUM(population)"
        aggregation: "sum"
        description: "Total population across selected continents"
      - name: "continent_count"
        formula: "COUNT(*)"
        aggregation: "count"
        description: "Number of continents"

  country:
    table_name: "gold.country"
    primary_key: [ "country_id" ]
    description: "Countries of the world"
    columns:
      - name: "country_id"
        type: "BIGINT"
        description: "Unique Wikidata identifier for the country"
        nullable: false
      - name: "country_name"
        type: "TEXT"
        description: "Name of the country"
        nullable: false
      - name: "iso2"
        type: "TEXT"
        description: "ISO 3166-1 alpha-2 country code"
        nullable: false
      - name: "iso3"
        type: "TEXT"
        description: "ISO 3166-1 alpha-3 country code"
        nullable: true
      - name: "area_km2"
        type: "NUMERIC"
        description: "Total land area in square kilometers"
        nullable: true
      - name: "population"
        type: "NUMERIC"
        description: "Total population"
        nullable: true
      - name: "data_source"
        type: "TEXT"
        description: "Source system (e.g., wikidata)"
        nullable: false
      - name: "inserted_at"
        type: "TIMESTAMPTZ"
        description: "Timestamp when the row was inserted"
        nullable: false
    relationships:
      - target_entity: "continent"
        cardinality: "many-to-many"
        join_columns:
          country_id: "country_id"
        description: "Countries can span multiple continents (e.g., Russia, Turkey)"
        via_bridge: "country_continent"
    measures:
      - name: "country_count"
        formula: "COUNT(*)"
        aggregation: "count"
        description: "Number of countries"

  country_continent:
    table_name: "gold.country_continent"
    primary_key: [ "country_id", "continent_id" ]
    description: "Bridge table resolving many-to-many relationship between countries and continents"
    columns:
      - name: "country_id"
        type: "BIGINT"
        description: "Foreign key to country"
        nullable: false
      - name: "continent_id"
        type: "BIGINT"
        description: "Foreign key to continent"
        nullable: false
      - name: "data_source"
        type: "TEXT"
        description: "Source system (e.g., wikidata)"
        nullable: false
      - name: "inserted_at"
        type: "TIMESTAMPTZ"
        description: "Timestamp when the row was inserted"
        nullable: false
    relationships:
      - target_entity: "country"
        cardinality: "many-to-one"
        join_columns:
          country_id: "country_id"
        description: "Bridge to country dimension"
      - target_entity: "continent"
        cardinality: "many-to-one"
        join_columns:
          continent_id: "continent_id"
        description: "Bridge to continent dimension"

  airport:
    table_name: "gold.airport"
    primary_key: [ "airport_id" ]
    description: "Airports with geographic coordinates and country association"
    columns:
      - name: "airport_id"
        type: "BIGINT"
        description: "Unique Wikidata identifier for the airport"
        nullable: false
      - name: "airport_name"
        type: "TEXT"
        description: "Name of the airport"
        nullable: false
      - name: "iata_code"
        type: "TEXT"
        description: "IATA 3-letter airport code (e.g., LAX, JFK)"
        nullable: true
      - name: "longitude"
        type: "NUMERIC(9,6)"
        description: "Geographic longitude in decimal degrees"
        nullable: false
      - name: "latitude"
        type: "NUMERIC(8,6)"
        description: "Geographic latitude in decimal degrees"
        nullable: false
      - name: "country_id"
        type: "BIGINT"
        description: "Foreign key to country dimension"
        nullable: false
      - name: "data_source"
        type: "TEXT"
        description: "Source system (e.g., wikidata)"
        nullable: false
      - name: "inserted_at"
        type: "TIMESTAMPTZ"
        description: "Timestamp when the row was inserted"
        nullable: false
    relationships:
      - target_entity: "country"
        cardinality: "many-to-one"
        join_columns:
          country_id: "country_id"
        description: "Airport belongs to one country"
    measures:
      - name: "airport_count"
        formula: "COUNT(*)"
        aggregation: "count"
        description: "Number of airports"
```

**Schema Evolution:** When the gold layer schema changes (new tables, new columns), update `semantic_layer.yaml` and
restart the MCP server. No code changes required unless new validation logic is needed.

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system—essentially, a
formal statement about what the system should do. Properties serve as the bridge between human-readable specifications
and machine-verifiable correctness guarantees.*

### Acceptance Criteria Testing Prework

Before writing correctness properties, I need to analyze each acceptance criterion from the requirements document to
determine its testability:

**Requirement 1: Semantic Layer Definition**

- 1.1-1.7: These are structural requirements for the YAML schema format
- Classification: These define the schema structure itself, not runtime behavior
- Testable via: Schema validation tests (unit tests with valid/invalid YAML examples)

**Requirement 2: YAML Parser and Validator**

- 2.1-2.4: YAML loading and error handling — testable as examples
- 2.5-2.6: Validation logic — testable as examples
- 2.7-2.8: Round-trip property — testable as PROPERTY
- Classification: Mix of examples and one property

**Requirement 3: Database Connection Management**

- 3.1-3.6: Infrastructure and configuration — testable as INTEGRATION tests
- Classification: Infrastructure verification, not pure logic properties

**Requirement 4: Natural Language Query Tool**

- 4.1-4.11: Integration between multiple components (LLM, validator, database)
- Classification: INTEGRATION tests with mocked LLM responses and test database

**Requirement 5: Schema Information Tool**

- 5.1-5.5: Data retrieval and formatting — testable as EXAMPLE tests
- Classification: Straightforward data transformation

**Requirement 6: LLM API Client Configuration**

- 6.1-6.8: Configuration and retry logic — testable as EXAMPLE tests with mocked APIs
- Classification: Infrastructure with specific scenarios

**Requirement 7: FastMCP Server Lifecycle**

- 7.1-7.7: Startup/shutdown behavior — testable as INTEGRATION smoke tests
- Classification: SMOKE tests for server lifecycle

**Requirement 8: SQL Injection Prevention**

- 8.1-8.7: Validation rules — testable as PROPERTY tests
- Classification: Universal properties about SQL validation

**Requirement 9: Docker Integration**

- 9.1-9.7: Infrastructure as Code — NOT suitable for PBT
- Classification: INTEGRATION tests with docker-compose

**Requirement 10: Python Package Structure**

- 10.1-10.11: Project conventions — not runtime behavior
- Classification: Linting/formatting checks, not properties

**Requirement 11: Error Handling and User Feedback**

- 11.1-11.6: Error message formatting — testable as EXAMPLE tests
- Classification: Specific error scenarios

**Requirement 12: Testing Strategy**

- 12.1-12.7: Meta-requirement about testing itself
- Classification: Not a testable property

Based on this analysis, **property-based testing IS appropriate** for Requirement 2 (round-trip parsing) and Requirement
8 (SQL validation logic). The rest are better tested with example-based unit tests, integration tests, or smoke tests.

### Property 1: Semantic Layer YAML Round-Trip Preservation

*For any* valid SemanticLayer Pydantic model, serializing to YAML then parsing back should produce a structurally
equivalent model.

**Validates: Requirements 2.8**

**Testing Approach:** Generate random SemanticLayer models with varying entity counts, column counts, relationships, and
measures. Serialize to YAML, deserialize, serialize again, and verify the two YAML strings are semantically equivalent
(may differ in formatting but parse to the same structure).

### Property 2: SQL Validator Rejects Multiple Statements

*For any* SQL string containing two or more semicolon-separated statements, the SQL validator shall reject it with an
appropriate error message.

**Validates: Requirements 8.2**

**Testing Approach:** Generate SQL strings with 2-10 SELECT statements separated by semicolons. Verify all are rejected.
Also test single statements without semicolons to ensure they pass.

### Property 3: SQL Validator Rejects DDL Keywords

*For any* SQL string containing DDL keywords (CREATE, ALTER, DROP, TRUNCATE) in any position or case variation, the SQL
validator shall reject it.

**Validates: Requirements 8.3**

**Testing Approach:** Generate SQL strings with DDL keywords in various positions (beginning, middle, end) and case
variations (uppercase, lowercase, mixed). Verify all variations are rejected.

### Property 4: SQL Validator Rejects Forbidden DML Keywords

*For any* SQL string containing DML keywords other than SELECT (INSERT, UPDATE, DELETE, MERGE), the SQL validator shall
reject it.

**Validates: Requirements 8.4**

**Testing Approach:** Generate SQL strings with forbidden DML keywords in various grammatical contexts. Verify rejection
while also confirming valid SELECT statements pass.

### Property 5: SQL Validator Rejects Procedural Keywords

*For any* SQL string containing procedural keywords (DO, CALL, EXECUTE), the SQL validator shall reject it regardless of
statement context.

**Validates: Requirements 8.5**

**Testing Approach:** Generate SQL strings with procedural keywords embedded in otherwise valid SELECT statements.
Verify rejection based on keyword presence alone.

### Property 6: SQL Validator Detects Syntactic Invalidity

*For any* syntactically malformed SQL string, the SQL validator shall reject it at the parsing layer before semantic
validation.

**Validates: Requirements 8.6**

**Testing Approach:** Generate SQL strings with common syntax errors (mismatched parentheses, invalid operators,
truncated statements). Verify rejection with syntax error messages.

## Error Handling

### Error Classification

**User Errors (Recoverable):**

- Ambiguous natural language question → Return clarification request from LLM
- Empty or nonsensical query result → Return empty result set with explanation
- Invalid semantic layer YAML on startup → Log descriptive error, exit non-zero

**LLM API Errors (Retryable):**

- Timeout → Retry up to 3 times with exponential backoff
- Rate limit (429) → Retry with backoff, include retry-after duration in error message
- Transient server errors (500/502/503/504) → Retry with backoff

**LLM API Errors (Non-Retryable):**

- Authentication failure (401) → Log error, exit on startup; return error on runtime
- Invalid model name → Log error, exit on startup
- Malformed API response → Log error, return descriptive message to user

**SQL Validation Errors (Non-Retryable):**

- Forbidden keywords detected → Return error with keyword list and generated SQL
- Multiple statements detected → Return error with statement count
- Syntax errors → Return error with sqlparse diagnostic

**Database Errors (Partially Retryable):**

- Connection timeout → Retry on initial connection; propagate error on query execution
- Query timeout → Propagate error with timeout duration
- Semantic errors (table not found, column not found) → Propagate error with SQL and database message

### Error Response Format

All tool invocations return a consistent error structure:

```python
{
    "error": "Human-readable error message",
    "error_type": "llm_timeout|sql_validation|database_error|configuration_error",
    "details": {
        "sql": "Generated SQL if available",
        "forbidden_keywords": ["CREATE", "DROP"] if applicable,
        "retry_after": 30 if rate limited
    }
}
```

### Security Considerations

**Never expose in error messages:**

- Database credentials or connection strings
- Internal file paths or configuration details
- LLM API keys
- Full stack traces (log these internally, return sanitized messages to user)

**Always include in error messages:**

- Generated SQL (for transparency and debugging)
- Validation failure reason (which keyword/rule was violated)
- Suggested actions (retry, rephrase question, check configuration)

## Testing Strategy

### Unit Tests

**Semantic Layer (`test_semantic_layer.py`):**

- Valid YAML parsing with all entity types
- Invalid YAML rejection (malformed syntax, missing required fields)
- Relationship validation (nonexistent foreign keys)
- Round-trip property test (100+ iterations)
- Edge cases: empty entities list, entities with no relationships, entities with no measures

**SQL Validator (`test_sql_validator.py`):**

- Property tests for each validation rule (100+ iterations per property)
    - Property 2: Multiple statements rejection
    - Property 3: DDL keyword rejection
    - Property 4: Forbidden DML rejection
    - Property 5: Procedural keyword rejection
    - Property 6: Syntax error detection
- Example tests: Valid SELECT statements pass through
- Edge cases: SQL with comments, SQL with string literals containing keywords

**LLM Client (`test_llm_client.py`):**

- Mocked API responses for each provider (Anthropic, OpenAI, Ollama)
- Retry logic with mocked transient failures
- Timeout handling
- Authentication error handling
- Rate limit error handling with retry-after

**Database Connection (`test_db.py`):**

- Engine creation with custom settings
- Connection pool behavior (checkout/checkin)
- Query execution with result row conversion
- Error propagation from database

### Integration Tests (`test_server.py`)

**Test Database Setup:**

- Use a test Postgres instance with sample gold schema data
- Seed with 2-3 continents, 5-10 countries, 10-20 airports
- Run migrations via Flyway to ensure schema consistency

**Query Tool Integration:**

- End-to-end: natural language → LLM (mocked) → validation → execution → results
- Mocked LLM responses: Valid SELECT, forbidden keywords, syntax errors
- Real database queries against test data
- Error propagation: LLM errors, validation errors, database errors

**Schema Tool Integration:**

- Verify semantic layer loading and formatting
- Verify JSON response structure

**Startup Validation:**

- Semantic layer YAML validation on startup
- Database connection test on startup
- LLM configuration validation on startup

### Property-Based Testing Configuration

**Test Framework:** `pytest` with `hypothesis` for property-based testing

**Property Test Configuration:**

```python
from hypothesis import given, settings, strategies as st


# Generate SemanticLayer models
@st.composite
def semantic_layer_strategy(draw):
    return SemanticLayer(
        version="1.0",
        entities={
            draw(st.text(min_size=1, max_size=20)): EntityDef(
                table_name=f"gold.{draw(st.text(min_size=1, max_size=20))}",
                primary_key=[draw(st.text(min_size=1, max_size=20))],
                description=draw(st.text(min_size=10, max_size=200)),
                columns=draw(st.lists(column_strategy(), min_size=1, max_size=10))
            )
            for _ in range(draw(st.integers(min_value=1, max_value=5)))
        }
    )


# Generate SQL with forbidden keywords
@st.composite
def sql_with_keywords_strategy(draw, keywords):
    keyword = draw(st.sampled_from(keywords))
    # Embed keyword in SQL-like string
    return f"SELECT * FROM table; {keyword} TABLE foo"


@settings(max_examples=100)
@given(semantic_layer=semantic_layer_strategy())
def test_round_trip_property(semantic_layer):
    yaml_str = serialize_semantic_layer(semantic_layer)
    parsed = load_semantic_layer_from_string(yaml_str)
    yaml_str_2 = serialize_semantic_layer(parsed)
    parsed_2 = load_semantic_layer_from_string(yaml_str_2)
    assert parsed == parsed_2
```

**Test Tagging:** Each property test includes a comment referencing its design property:

```python
# Feature: mcp-server, Property 1: Semantic Layer YAML Round-Trip Preservation
def test_round_trip_property(semantic_layer):
    ...
```

### Coverage Target

- **Unit tests:** 80% code coverage (enforced via `pytest-cov --cov-fail-under=80`)
- **Integration tests:** Cover all MCP tool invocations with both success and error paths
- **Property tests:** 100 iterations per property (configurable via `hypothesis` settings)

### Test Execution

```bash
# Unit tests only
uv run task unit

# Unit tests with coverage report
uv run task coverage

# All tests (unit + integration + property + lint + format + types + badges)
uv run task tests
```

## Configuration Management

### Environment Variables

All configuration is externalized via environment variables, following `data_ingestion` pattern:

**Database Connection:**

- `DB_HOST` (default: `localhost`)
- `DB_PORT` (default: `5432`)
- `DB_USER` (default: `postgres`)
- `DB_PASSWORD` (default: `postgres`)
- `DB_DATABASE` (default: `postgres`)

**LLM API:**

- `LLM_PROVIDER` (required: `anthropic|openai|ollama`)
- `LLM_API_KEY` (required for `anthropic`/`openai`, optional for `ollama`)
- `LLM_MODEL` (required: model name, e.g., `claude-3-5-sonnet-20241022`, `gpt-4`, `llama3.2`)
- `LLM_BASE_URL` (required for `ollama`, e.g., `http://localhost:11434`)
- `LLM_TIMEOUT_SECONDS` (default: `30`)
- `LLM_MAX_RETRIES` (default: `3`)

**Semantic Layer:**

- `SEMANTIC_LAYER_PATH` (default: `semantic_layer.yaml` relative to package root)

### Docker Compose Integration

```yaml
services:
  mcp:
    build:
      context: ./mcp
      dockerfile: Dockerfile
    depends_on:
      flyway-init:
        condition: service_completed_successfully
    environment:
      DB_HOST: postgres
      DB_PORT: 5432
      DB_USER: postgres
      DB_PASSWORD: postgres
      DB_DATABASE: postgres
      LLM_PROVIDER: ${LLM_PROVIDER}
      LLM_API_KEY: ${LLM_API_KEY}
      LLM_MODEL: ${LLM_MODEL}
      LLM_BASE_URL: ${LLM_BASE_URL:-}
    ports:
      - "8000:8000"
    networks:
      - semantic-mcp-network
```

**Usage:**

```bash
# Local Ollama
export LLM_PROVIDER=ollama
export LLM_MODEL=llama3.2
export LLM_BASE_URL=http://host.docker.internal:11434
docker compose up --build mcp

# Claude via Anthropic API
export LLM_PROVIDER=anthropic
export LLM_API_KEY=sk-ant-...
export LLM_MODEL=claude-3-5-sonnet-20241022
docker compose up --build mcp
```

### Dockerfile

Multi-stage build following `data_ingestion` pattern:

```dockerfile
# syntax=docker/dockerfile:1

# --- Builder stage: resolve dependencies ---
FROM python:3.14.6-slim AS builder

WORKDIR /app

# Install uv
RUN pip install --no-cache-dir uv

# Copy dependency files
COPY pyproject.toml uv.lock ./

# Resolve and sync dependencies (frozen lockfile)
RUN uv sync --frozen

# --- Runtime stage ---
FROM python:3.14.6-slim

WORKDIR /app

# Create non-root user
RUN useradd -m -u 1000 app && chown -R app:app /app

# Copy virtual environment from builder
COPY --from=builder --chown=app:app /app/.venv /app/.venv

# Copy application code and semantic layer
COPY --chown=app:app src/ /app/src/
COPY --chown=app:app semantic_layer.yaml /app/semantic_layer.yaml

USER app

ENV PATH="/app/.venv/bin:$PATH"

# FastMCP server entrypoint
CMD ["python", "-m", "mcp.server"]
```

**Key Decisions:**

- Non-root `app` user for security
- Frozen lockfile for reproducible builds
- Semantic layer YAML baked into image (can override with volume mount)
- Python 3.14.6 for consistency with `data_ingestion`

## Implementation Notes

### Python Version

- **Target:** Python >=3.14.6 (matches `data_ingestion`)
- **Rationale:** Consistency across sub-projects, latest type system features

### Dependencies

**Core:**

- `fastmcp`: MCP server framework
- `pydantic>=2.9.2`: Settings and semantic layer models
- `pydantic-settings>=2.6.1`: Environment-driven configuration
- `sqlalchemy>=2.0.36`: Database connection pooling (Core only, no ORM)
- `psycopg[binary]>=3.2.3`: PostgreSQL driver
- `sqlparse>=0.5.0`: SQL parsing (note: no longer actively maintained, but adequate for basic validation)
- `pyyaml>=6.0`: YAML parsing
- `tenacity>=9.0.0`: Retry logic (matches `data_ingestion`)
- `anthropic`: Anthropic API client (optional, only if using Claude)
- `openai`: OpenAI API client (optional, only if using GPT-4)
- `requests>=2.32.3`: HTTP client for Ollama API

**Dev:**

- `taskipy>=1.12.2`: Task runner
- `pre-commit>=3.6.0`: Git hooks
- `detect-secrets>=1.4.0`: Secret scanning
- `pytest>=8.0.0`: Test framework
- `pytest-cov>=4.1.0`: Coverage reporting
- `hypothesis>=6.0.0`: Property-based testing
- `requests-mock>=1.12.1`: HTTP mocking for LLM clients
- `ruff>=0.14.6`: Linting and formatting
- `ty>=0.0.56`: Type checking
- `anybadge>=1.14.0`: Badge generation

### Logging

- Use `common_py.logger.get_logger` (matches `data_ingestion` pattern)
- Log levels:
    - `INFO`: Startup validation, tool invocations, query execution times
    - `ERROR`: All exceptions, validation failures, LLM API errors
    - `DEBUG`: Generated SQL, LLM prompts, semantic layer formatting

### Keyword Arguments Convention

All function calls use keyword arguments (matches `data_ingestion` convention):

```python
# Correct
semantic_layer = load_semantic_layer(path=semantic_layer_path)
result = execute_readonly_query(engine=db_engine, sql=validated_sql)

# Incorrect (positional)
semantic_layer = load_semantic_layer(semantic_layer_path)
result = execute_readonly_query(db_engine, validated_sql)
```

**Exception:** When calling third-party APIs that only accept positional arguments.

### Type Annotations

All public functions must have complete type annotations:

```python
def validate_sql(sql: str) -> ValidationResult:
    ...


def execute_readonly_query(
        engine: Engine,
        sql: str
) -> list[dict[str, Any]]:
    ...
```

No `# type: ignore` comments without justification.

## Alternative Approaches Considered

### 1. Query Builder Instead of LLM Text-to-SQL

**Rejected:** Query builders require extensive schema-specific logic and don't handle natural language nuances well.
LLM-generated SQL provides better flexibility and can handle ambiguous questions by generating clarifying prompts.

### 2. Embedding-Based Semantic Search

**Rejected:** Embedding search is useful for unstructured data or when schema is unknown. The gold layer is a
well-structured dimensional model, so SQL queries provide precise, deterministic results.

### 3. Direct SQL Tool (No Validation)

**Rejected:** Security risk. Even with LLM prompt instructions, there's no guarantee against prompt injection or
accidental destructive queries. Multi-layered validation is essential.

### 4. sqlglot Instead of sqlparse

**Considered:** `sqlglot` is actively maintained and provides SQL dialect translation. However, it's significantly more
complex and heavier-weight than needed for basic validation. `sqlparse` is adequate for structural checks combined with
keyword blocking.

### 5. PgBouncer for Connection Pooling

**Rejected:** External connection pooler adds deployment complexity. SQLAlchemy's built-in pooling is sufficient for the
expected query load (single-instance MCP server with <15 concurrent connections).

## Future Enhancements

1. **Query Cost Estimation:** Analyze generated SQL before execution to prevent expensive queries (full table scans,
   large JOINs without limits)

2. **Query Result Caching:** Cache LLM-generated SQL and results for identical natural language questions

3. **Multi-Schema Support:** Extend semantic layer to cover silver and bronze layers for data exploration use cases

4. **Custom Measures/Calculations:** Allow users to define custom measures via the semantic layer (currently limited to
   predefined measures)

5. **Federated Queries:** Support joining data from multiple databases or external APIs

6. **Streaming Results:** For large result sets, stream rows incrementally rather than buffering in memory

7. **Query History:** Store past queries and results for analytics and debugging
