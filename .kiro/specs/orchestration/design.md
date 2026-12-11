# Design Document

## Overview

This design adds a Dagster-based orchestration service to the semantic-mcp-playground repository, replacing the current docker-compose dependency-based pipeline execution with a manual, UI-driven workflow. The orchestration service will coordinate data ingestion scripts and dbt transformations while maintaining the existing medallion architecture (bronze → silver → gold layers).

### Key Design Decisions

1. **Manual execution model**: Replace automatic pipeline execution on `docker compose up` with manual triggering via Dagster UI, providing visibility and control
2. **Postgres-backed metadata**: Store Dagster run history in a dedicated `dagster` schema within the existing Postgres instance for durability
3. **Dagster-dbt integration**: Leverage Dagster's native dbt integration to automatically discover dbt models and respect their dependency graph
4. **Service-role compatibility**: Maintain existing least-privilege database roles (`data_ingestion_user`, `dbt_user`, `dagster_user`)
5. **Consistent sub-project structure**: Follow the established pattern from `data_ingestion/` and `semantic_layer_server/` for the new `dagster_orchestration/` sub-project
6. **Preserve dbt incremental models**: Support dbt's merge-based incremental strategy for efficient slvr_l2 entity updates

## Architecture

### High-Level System Diagram

```mermaid
graph TB
    User[User]
    DagsterUI[Dagster Web UI :3000]
    DbtDocs[dbt Docs :8080]
    MCP[MCP Server :8000]
    
    User -->|Trigger Pipeline| DagsterUI
    User -->|Browse Docs| DbtDocs
    User -->|Query Data| MCP
    
    subgraph "Dagster Orchestration"
        DagsterUI --> DagsterWebServer[Dagster Webserver]
        DagsterWebServer --> DagsterCode[Dagster Code Location]
        DagsterCode --> Assets[Asset Definitions]
    end
    
    subgraph "Data Pipeline Assets"
        Assets --> FetchContinents[fetch_continents]
        Assets --> FetchCountries[fetch_countries]
        Assets --> FetchAirports[fetch_airports]
        Assets --> DbtModels[dbt Models]
        
        FetchContinents --> FetchCountries
        FetchCountries --> FetchAirports
        FetchAirports --> DbtModels
    end
    
    subgraph "Database Layers"
        FetchContinents -.->|Writes| Bronze[(Bronze Schema)]
        FetchCountries -.->|Writes| Bronze
        FetchAirports -.->|Writes| Bronze
        DbtModels -->|Reads| Bronze
        DbtModels -->|Writes| Silver[(Silver Schemas)]
        DbtModels -->|Writes| Gold[(Gold Schema)]
    end
    
    subgraph "Postgres Database"
        Bronze
        Silver
        Gold
        DagsterSchema[(Dagster Schema)]
        DagsterCode -.->|Metadata| DagsterSchema
    end
    
    MCP -->|Reads| Gold
    DbtDocs -.->|Documents| DbtModels
```

### Service Topology

The docker-compose stack will have this startup sequence:

1. **postgres** — starts immediately, healthcheck via `pg_isready`
2. **flyway-init** — runs after postgres is healthy, applies all migrations including new `dagster` schema
3. **dagster** — starts after flyway-init completes, runs webserver + daemon
4. **dbt-docs** — starts after flyway-init completes, serves dbt documentation
5. **semantic_layer_server** — starts after flyway-init completes (unchanged from current)

**Removed services**:
- `data-ingestion` service removed (fetchers now triggered via Dagster)
- `dbt` service removed (dbt models now triggered via Dagster)

### Dagster Architecture

The Dagster service uses a **single-container deployment** with both webserver and daemon running via `dagster dev`:

- **Dagster Webserver**: Serves the UI on port 3000
- **Dagster Daemon**: Executes runs, manages sensors/schedules (sensors/schedules not used in MVP)
- **Code Location**: Python package defining assets, jobs, and resources
- **Storage**: Postgres-backed run storage, event log storage, and schedule storage

## Components and Interfaces

### 1. Dagster Sub-Project (`dagster_orchestration/`)

New Python sub-project following established repository conventions:

**Directory structure**:
```
dagster_orchestration/
├── .python-version              # Python 3.14.6
├── pyproject.toml               # uv project config
├── Dockerfile                   # Multi-stage build
├── AGENTS.md                    # AI assistant instructions
├── README.md                    # Human documentation
├── .coveragerc                  # pytest-cov config
├── .pre-commit-config.yaml      # Pre-commit hooks
├── .secrets.baseline.json       # detect-secrets baseline
├── docs/
│   └── img/                     # Generated badges
├── reports/                     # Test/coverage/lint reports
├── src/
│   └── dagster_orchestration/
│       ├── __init__.py
│       ├── config.py            # DbSettings, DagsterSettings
│       ├── resources.py         # Dagster resources (db engine)
│       ├── assets/
│       │   ├── __init__.py
│       │   ├── data_ingestion.py  # Data fetcher assets
│       │   └── dbt.py           # dbt model assets
│       ├── jobs.py              # Job definitions
│       └── definitions.py       # Dagster Definitions object
└── tests/
    └── unit/                    # Unit tests
```

**Dependencies** (`pyproject.toml`):
- Core: `dagster`, `dagster-webserver`, `dagster-postgres`, `dagster-dbt`
- Database: `sqlalchemy>=2.0.36`, `psycopg[binary]>=3.2.3`
- Config: `pydantic>=2.9.2`, `pydantic-settings>=2.6.1`
- Utils: `common-py[utils, logger]`, `tenacity>=9.0.0`
- Dev tools: `ruff>=0.14.6`, `ty>=0.0.56`, `taskipy>=1.12.2`, `pytest>=8.0.0`, `pytest-cov>=4.1.0`, `pre-commit>=3.6.0`, `detect-secrets>=1.4.0`, `anybadge>=1.14.0`

**Dockerfile**:
```dockerfile
FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim AS builder
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY . .

FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim
WORKDIR /app
RUN groupadd -r app && useradd -r -g app app
COPY --from=builder --chown=app:app /app/.venv /app/.venv
COPY --chown=app:app . .
USER app
ENV PATH="/app/.venv/bin:$PATH"
ENV DAGSTER_HOME="/app"
EXPOSE 3000
CMD ["dagster", "dev", "-h", "0.0.0.0", "-p", "3000"]
```

**Key design choices**:
- Multi-stage build for minimal runtime image
- Non-root `app` user for security
- `dagster dev` command runs both webserver and daemon in single container (suitable for development/local deployment)
- `DAGSTER_HOME` set to `/app` for workspace configuration
- Port 3000 exposed for web UI

### 2. Dagster Configuration Module (`config.py`)

**Validates: Requirements 1.7, 2.1, 2.5**

Pydantic settings classes for environment-driven configuration:

```python
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class DbSettings(BaseSettings):
    """Database connection settings."""
    model_config = SettingsConfigDict(env_prefix="DB_")
    
    host: str = "postgres"
    port: int = 5432
    user: str = "dagster_user"
    password: str = "dagster_user"
    database: str = "postgres"
    
    def connection_string(self) -> str:
        """Build PostgreSQL connection string."""
        return f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.database}"

class DagsterSettings(BaseSettings):
    """Dagster-specific settings."""
    model_config = SettingsConfigDict(env_prefix="DAGSTER_")
    
    # Postgres storage for run history
    postgres_db: str = Field(default="postgres", validation_alias="DAGSTER_POSTGRES_DB")
    postgres_user: str = Field(default="dagster_user", validation_alias="DAGSTER_POSTGRES_USER")
    postgres_password: str = Field(default="dagster_user", validation_alias="DAGSTER_POSTGRES_PASSWORD")
    postgres_host: str = Field(default="postgres", validation_alias="DAGSTER_POSTGRES_HOST")
    postgres_port: int = Field(default=5432, validation_alias="DAGSTER_POSTGRES_PORT")

class DataIngestionSettings(BaseSettings):
    """Settings for data ingestion fetcher execution."""
    model_config = SettingsConfigDict(env_prefix="DATA_INGESTION_")
    
    db_host: str = "postgres"
    db_port: int = 5432
    db_user: str = "data_ingestion_user"
    db_password: str = "data_ingestion_user"
    db_database: str = "postgres"

class DbtSettings(BaseSettings):
    """Settings for dbt execution."""
    model_config = SettingsConfigDict(env_prefix="DBT_")
    
    project_dir: str = "/dbt"  # Mounted volume in container
    profiles_dir: str = "/dbt"
    target: str = "dev"
    db_host: str = "postgres"
    db_port: int = 5432
    db_user: str = "dbt_user"
    db_password: str = "dbt_user"
    db_database: str = "postgres"
```

**Key design choices**:
- Separate settings classes for each concern (database, Dagster, data ingestion, dbt)
- Environment variable prefixes match existing services (`DB_`, `DAGSTER_`, etc.)
- Connection string builder methods for SQLAlchemy and Dagster storage
- Default values match existing docker-compose conventions

### 3. Dagster Resources Module (`resources.py`)

**Validates: Requirements 1.7, 2.5**

Dagster resources for shared database connections:

```python
from dagster import ConfigurableResource
from sqlalchemy import create_engine, Engine
from sqlalchemy.pool import NullPool
from .config import DbSettings

class DatabaseResource(ConfigurableResource):
    """SQLAlchemy database engine resource."""
    host: str
    port: int
    user: str
    password: str
    database: str
    
    def create_engine(self) -> Engine:
        """Create SQLAlchemy engine with connection pooling."""
        connection_string = f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.database}"
        return create_engine(
            connection_string,
            pool_size=5,
            max_overflow=10,
            pool_pre_ping=True,
            pool_recycle=3600,
        )
```

**Key design choices**:
- `ConfigurableResource` allows Dagster to manage resource lifecycle
- Connection pooling matches `semantic_layer_server` pattern
- Separate engine instances for different database roles (data_ingestion_user, dbt_user)

### 4. Data Ingestion Assets (`assets/data_ingestion.py`)

**Validates: Requirements 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7**

Dagster assets wrapping the existing data_ingestion fetcher scripts:

```python
from dagster import asset, AssetExecutionContext, Output
from dagster_orchestration.resources import DatabaseResource
import subprocess
import sys
from pathlib import Path

@asset(
    name="fetch_continents",
    description="Fetch continent reference data from Wikidata into brnz.continent_raw",
    group_name="data_ingestion",
    compute_kind="python",
)
def fetch_continents_asset(context: AssetExecutionContext) -> Output[None]:
    """Execute the fetch_continents script from data_ingestion package."""
    context.log.info("Starting continent data fetch from Wikidata")
    
    # Set environment variables for data_ingestion_user role
    env = {
        "DB_HOST": context.resources.data_ingestion_db.host,
        "DB_PORT": str(context.resources.data_ingestion_db.port),
        "DB_USER": context.resources.data_ingestion_db.user,
        "DB_PASSWORD": context.resources.data_ingestion_db.password,
        "DB_DATABASE": context.resources.data_ingestion_db.database,
    }
    
    # Execute data_ingestion console script
    result = subprocess.run(
        [sys.executable, "-m", "data_ingestion.fetchers.fetch_continents"],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    
    if result.returncode != 0:
        context.log.error(f"Continent fetch failed: {result.stderr}")
        raise RuntimeError(f"fetch_continents failed with exit code {result.returncode}")
    
    context.log.info(f"Continent fetch completed: {result.stdout}")
    return Output(None)

@asset(
    name="fetch_countries",
    description="Fetch country reference data from Wikidata into brnz.country_raw",
    group_name="data_ingestion",
    compute_kind="python",
    deps=["fetch_continents"],  # Sequential dependency
)
def fetch_countries_asset(context: AssetExecutionContext) -> Output[None]:
    """Execute the fetch_countries script from data_ingestion package."""
    # Similar implementation to fetch_continents_asset
    ...

@asset(
    name="fetch_airports",
    description="Fetch airport reference data from Wikidata into brnz.airport_raw",
    group_name="data_ingestion",
    compute_kind="python",
    deps=["fetch_countries"],  # Sequential dependency
)
def fetch_airports_asset(context: AssetExecutionContext) -> Output[None]:
    """Execute the fetch_airports script from data_ingestion package."""
    # Similar implementation to fetch_continents_asset
    ...
```

**Key design choices**:
- Each asset wraps one data_ingestion fetcher script
- Sequential dependencies via `deps` parameter (continents → countries → airports)
- Subprocess execution with environment variable injection for database role
- Detailed logging captured from subprocess stdout/stderr
- Error handling raises `RuntimeError` to mark asset as failed
- `group_name="data_ingestion"` for UI organization

**Alternative approach considered**: Import data_ingestion functions directly instead of subprocess. Rejected because:
- Subprocess isolation better matches current docker-compose behavior
- Environment variable injection is cleaner than modifying sys.path
- Easier to add resource limits/timeouts in the future

### 5. dbt Assets (`assets/dbt.py`)

**Validates: Requirements 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8**

Dagster-dbt integration using `dagster-dbt` package:

```python
from dagster import AssetExecutionContext
from dagster_dbt import DbtCliResource, dbt_assets, DbtProject
from pathlib import Path

# Load dbt project
dbt_project = DbtProject(
    project_dir=Path("/dbt"),  # Mounted from ../dbt/ in docker-compose
    target="dev",
)

# Parse dbt manifest to discover models
dbt_project.prepare_if_dev()

@dbt_assets(
    manifest=dbt_project.manifest_path,
    name="dbt_models",
    group_name="dbt",
)
def dbt_project_assets(context: AssetExecutionContext, dbt: DbtCliResource):
    """
    Execute dbt models, respecting dependency graph and incremental strategies.
    
    This asset represents all dbt models discovered from the dbt project manifest.
    Dagster automatically:
    - Discovers model dependencies via ref() and source()
    - Creates one Dagster asset per dbt model
    - Respects incremental materialization strategies
    - Preserves dbt's merge-based updates for slvr_l2 entities
    """
    yield from dbt.cli(["build"], context=context).stream()
```

**Key design choices**:
- `dagster-dbt` integration automatically discovers models from `dbt/` manifest
- `dbt.cli(["build"])` executes models in dependency order
- Dagster creates one asset per dbt model with correct upstream dependencies
- Incremental models (both TRUNCATE and merge strategies) work without modification
- `group_name="dbt"` for UI organization
- Asset dependencies on data fetchers configured via `dagster.Definitions`

**Incremental model support**:
- **slvr_l1 models** (TRUNCATE strategy): Dagster calls `dbt build`, which truncates and reloads
- **slvr_l2 entity models** (merge strategy): Dagster calls `dbt build`, which performs SQL MERGE (INSERT new, UPDATE changed, preserve unchanged)
- **slvr_l2 bridge tables** (TRUNCATE strategy): Dagster calls `dbt build`, which truncates and reloads
- Dagster never calls `dbt build --full-refresh` (would violate Flyway ownership boundary)

### 6. Job Definitions (`jobs.py`)

**Validates: Requirements 7.1, 7.2, 7.3, 7.4, 7.5**

Dagster job for full pipeline execution:

```python
from dagster import define_asset_job, AssetSelection

# Job for full pipeline: all data fetchers + all dbt models
full_pipeline = define_asset_job(
    name="full_pipeline",
    description="Execute complete data pipeline: fetch data from Wikidata, then run dbt transformations",
    selection=AssetSelection.all(),
)

# Job for data ingestion only
data_ingestion_only = define_asset_job(
    name="data_ingestion_only",
    description="Execute data fetchers only (continents, countries, airports)",
    selection=AssetSelection.groups("data_ingestion"),
)

# Job for dbt only
dbt_only = define_asset_job(
    name="dbt_only",
    description="Execute dbt models only (assumes bronze data already loaded)",
    selection=AssetSelection.groups("dbt"),
)
```

**Key design choices**:
- `full_pipeline` job materializes all assets in dependency order
- Asset-based job definition (not op-based) for better UI visualization
- Separate jobs for partial pipeline execution (data ingestion only, dbt only)
- Job names visible in Dagster UI for manual triggering

### 7. Definitions Module (`definitions.py`)

**Validates: Requirements 1.4, 1.5, 1.6, 2.1, 2.5, 3.7, 4.7**

Dagster Definitions object wiring together assets, jobs, and resources:

```python
from dagster import Definitions, load_assets_from_modules
from dagster_dbt import DbtCliResource
from dagster_orchestration import assets
from dagster_orchestration.config import DbSettings, DagsterSettings, DataIngestionSettings, DbtSettings
from dagster_orchestration.resources import DatabaseResource
from dagster_orchestration.jobs import full_pipeline, data_ingestion_only, dbt_only

# Load settings from environment
db_settings = DbSettings()
dagster_settings = DagsterSettings()
data_ingestion_settings = DataIngestionSettings()
dbt_settings = DbtSettings()

# Define resources
data_ingestion_db_resource = DatabaseResource(
    host=data_ingestion_settings.db_host,
    port=data_ingestion_settings.db_port,
    user=data_ingestion_settings.db_user,
    password=data_ingestion_settings.db_password,
    database=data_ingestion_settings.db_database,
)

dbt_resource = DbtCliResource(
    project_dir=dbt_settings.project_dir,
    profiles_dir=dbt_settings.profiles_dir,
    target=dbt_settings.target,
)

# Load all assets
all_assets = load_assets_from_modules([assets])

# Create Definitions object
defs = Definitions(
    assets=all_assets,
    jobs=[full_pipeline, data_ingestion_only, dbt_only],
    resources={
        "data_ingestion_db": data_ingestion_db_resource,
        "dbt": dbt_resource,
    },
)
```

**Key design choices**:
- Central registry of all assets, jobs, and resources
- Environment-driven configuration via settings classes
- Separate database resources for different roles
- dbt resource configured with mounted volume paths

## Data Models

### Dagster Metadata Models

Dagster automatically creates and manages these tables in the `dagster` schema:

**Run Model**:
- `run_id` (UUID, primary key) — unique identifier for each pipeline run
- `job_name` (VARCHAR) — name of the job executed (e.g., "full_pipeline")
- `status` (VARCHAR) — run status: "STARTED", "SUCCESS", "FAILURE", "CANCELED"
- `start_time` (TIMESTAMP) — when the run started
- `end_time` (TIMESTAMP) — when the run completed (nullable)
- `run_config` (JSONB) — configuration overrides for the run

**Event Log Model**:
- `id` (BIGINT, primary key) — sequential event ID
- `run_id` (UUID, foreign key to runs) — which run this event belongs to
- `event_type` (VARCHAR) — event type: "STEP_START", "STEP_SUCCESS", "STEP_FAILURE", "LOG"
- `timestamp` (TIMESTAMP) — when the event occurred
- `step_key` (VARCHAR) — asset/op key the event pertains to
- `event_specific_data` (JSONB) — event payload (error messages, metadata, etc.)

**Asset Key Model**:
- `id` (INTEGER, primary key) — sequential asset key ID
- `asset_key` (VARCHAR, unique) — asset identifier (e.g., "fetch_continents", "slvr_l1_airport")
- `last_materialization_timestamp` (TIMESTAMP) — when asset was last successfully materialized
- `wipe_timestamp` (TIMESTAMP, nullable) — when asset was wiped (if ever)

These models are managed entirely by Dagster; application code interacts with them only via Dagster APIs.

### Configuration Models

**DbSettings** (Pydantic model):
```python
class DbSettings(BaseSettings):
    host: str = "postgres"
    port: int = 5432
    user: str = "dagster_user"
    password: str = "dagster_user"
    database: str = "postgres"
```

**DagsterSettings** (Pydantic model):
```python
class DagsterSettings(BaseSettings):
    postgres_db: str = "postgres"
    postgres_user: str = "dagster_user"
    postgres_password: str = "dagster_user"
    postgres_host: str = "postgres"
    postgres_port: int = 5432
```

**DataIngestionSettings** (Pydantic model):
```python
class DataIngestionSettings(BaseSettings):
    db_host: str = "postgres"
    db_port: int = 5432
    db_user: str = "data_ingestion_user"
    db_password: str = "data_ingestion_user"
    db_database: str = "postgres"
```

**DbtSettings** (Pydantic model):
```python
class DbtSettings(BaseSettings):
    project_dir: str = "/dbt"
    profiles_dir: str = "/dbt"
    target: str = "dev"
    db_host: str = "postgres"
    db_port: int = 5432
    db_user: str = "dbt_user"
    db_password: str = "dbt_user"
    db_database: str = "postgres"
```

### Asset Metadata

Dagster tracks metadata for each asset materialization:

- **Materialization time** — timestamp when asset was last successfully materialized
- **Execution duration** — how long the asset took to materialize
- **Row count** (for dbt models) — number of rows in the materialized table
- **Markdown description** — asset description from Python docstring
- **Failure metadata** — error message, stack trace, exit code (for failed assets)

This metadata is queryable via Dagster's GraphQL API and visible in the Dagster UI.

## Correctness Properties

**Note**: Property-based testing is not the primary testing strategy for this orchestration service. The core correctness concerns—pipeline execution order, error propagation, retry behavior, and metadata persistence—are better validated through integration tests that exercise the full Dagster runtime against a test database. The properties below describe the expected behaviors, which will be validated through unit and integration tests rather than property-based test generation.

### Property 1: Asset Dependency Enforcement

**Validates: Requirements 3.2, 3.3, 3.5, 4.3, 4.8**

For all pipeline executions, if an upstream asset fails, then all downstream assets SHALL NOT execute.

**Formal statement**: ∀ run, asset_a, asset_b: (depends(asset_b, asset_a) ∧ failed(asset_a, run)) → ¬executed(asset_b, run)

**Testing approach**: Integration test that injects a failure into fetch_countries and verifies fetch_airports and dbt_models are not executed.

**Rationale**: This is a coordination property enforced by the Dagster framework, not custom business logic. Integration tests against the real Dagster runtime provide higher confidence than property tests over mocked dependency graphs.

### Property 2: Run Metadata Persistence

**Validates: Requirements 2.1, 8.1, 8.5**

For all pipeline runs, metadata (status, timestamps, errors) SHALL be persisted to the dagster schema before run completion.

**Formal statement**: ∀ run: completed(run) → ∃ record ∈ dagster.runs: record.run_id = run.id ∧ record.status ∈ {SUCCESS, FAILURE} ∧ record.end_time ≤ now()

**Testing approach**: Integration test that executes a pipeline and queries the dagster.runs table to verify metadata presence and correctness.

**Rationale**: Metadata persistence depends on Dagster's storage layer and Postgres transactional semantics. Integration tests with real database verify this property.

### Property 3: Idempotent Asset Execution

**Validates: Requirements 3.4, 4.5, 8.3, 8.4**

For all data fetcher assets, executing the same asset twice SHALL produce the same database state (truncate-and-reload semantics).

**Formal statement**: ∀ asset ∈ {fetch_continents, fetch_countries, fetch_airports}, state_a, state_b: (execute(asset, state_a) → state_a') ∧ (execute(asset, state_a') → state_a'') → state_a' = state_a''

**Testing approach**: Integration test that materializes fetch_continents twice and verifies bronze.continent_raw contains identical data.

**Rationale**: Idempotence is a property of the data_ingestion fetchers (truncate-and-load), not Dagster orchestration. Integration tests validate that Dagster's subprocess execution preserves this property.

### Property 4: Incremental Model Preservation

**Validates: Requirements 4.6**

For dbt models with merge strategy, re-executing the asset SHALL preserve inserted_at timestamps for unchanged rows.

**Formal statement**: ∀ row ∈ slvr_l2.airport, run_a, run_b: (unchanged(row, run_a, run_b)) → inserted_at(row, run_b) = inserted_at(row, run_a)

**Testing approach**: Integration test that materializes slvr_l2_airport twice with no source changes and verifies inserted_at timestamps are unchanged.

**Rationale**: This property depends on dbt's incremental strategy and the model's SQL logic (COALESCE with existing_data CTE). Integration tests validate that Dagster's dbt execution preserves this behavior.

**Testing Strategy Summary**:

The properties above describe expected orchestration behaviors but are validated through **integration tests** rather than **property-based tests** because:
- Properties depend on external systems (Postgres, Dagster daemon, subprocess execution)
- Correctness requires real runtime behavior, not just input/output transformations
- Integration tests provide higher confidence for coordination logic

**Unit tests** (80% coverage target) validate isolated components:
- Config parsing, resource creation, error handling in asset functions

**Integration tests** (recommended but not in MVP scope) validate end-to-end properties:
- Full pipeline execution, dependency enforcement, retry behavior, metadata persistence

**Manual testing checklist** (see Testing Strategy section below) validates cross-service integration.

### 8. Flyway Migrations

**Validates: Requirements 2.2, 2.3, 2.4, 2.6**

New Flyway migration `V20__Create_dagster_schema.sql` (following `V19__Create_service_roles.sql`):

```sql
-- Migration: V20__Create_dagster_schema.sql
-- Description: Create dagster schema and dagster_user role for Dagster metadata storage

-- Create dagster schema for Dagster run history, event logs, and schedules
CREATE SCHEMA IF NOT EXISTS dagster;

-- Create dagster_user role
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'dagster_user') THEN
        CREATE ROLE dagster_user LOGIN PASSWORD 'dagster_user';
    END IF;
END
$$;

-- Grant schema-level permissions to dagster_user
GRANT USAGE ON SCHEMA dagster TO dagster_user;
GRANT CREATE ON SCHEMA dagster TO dagster_user;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA dagster TO dagster_user;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA dagster TO dagster_user;

-- Set default privileges for future tables and sequences
ALTER DEFAULT PRIVILEGES IN SCHEMA dagster GRANT ALL PRIVILEGES ON TABLES TO dagster_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA dagster GRANT ALL PRIVILEGES ON SEQUENCES TO dagster_user;

COMMENT ON SCHEMA dagster IS 'Dagster orchestration metadata: run history, event logs, schedules, sensors';
COMMENT ON ROLE dagster_user IS 'Service role for Dagster orchestration service with read-write access to dagster schema only';
```

**Key design choices**:
- `dagster` schema created after existing schemas (V01-V19)
- `dagster_user` role with read-write access to `dagster` schema only
- Follows same role-creation pattern as `V19__Create_service_roles.sql`
- Default privileges ensure future Dagster tables inherit correct permissions
- Comments document purpose for maintainability

**Dagster storage tables**: Dagster automatically creates its own tables in the `dagster` schema on first startup:
- `runs` — run metadata (status, timestamps, tags)
- `run_tags` — key-value tags for filtering runs
- `event_logs` — structured event log for each run
- `asset_keys` — registry of materialized assets
- `secondary_indexes` — query optimization indexes
- Additional tables for schedules, sensors (not used in MVP)

### 9. Docker Compose Changes

**Validates: Requirements 1.4, 1.5, 1.6, 5.1, 5.2, 5.3, 5.4, 5.5, 5.6, 5.7, 5.8, 6.1, 6.2, 6.3, 6.4, 6.5, 6.6**

Updated `docker-compose.yaml`:

```yaml
services:

  postgres:
    image: postgres
    container_name: postgres_container
    ports:
      - "5432:5432"
    environment:
      - POSTGRES_USER=postgres
      - POSTGRES_PASSWORD=postgres
    healthcheck:
      test: [ "CMD", "pg_isready", "-q", "-U", "postgres" ]

  flyway-init:
    image: flyway/flyway
    container_name: flyway_init_container
    command:
      - migrate
      - -url=jdbc:postgresql://postgres:5432/postgres
      - -configFiles=/flyway/init/flyway.toml
      - -environment=init
      - -environments.init.password=postgres
      - -environments.init.user=postgres
    volumes:
      - ./flyway/init:/flyway/init
    depends_on:
      postgres:
        condition: service_healthy

  dagster:
    build: ./dagster
    container_name: dagster_container
    ports:
      - "3000:3000"
    environment:
      # Dagster Postgres storage settings
      - DAGSTER_POSTGRES_HOST=postgres
      - DAGSTER_POSTGRES_PORT=5432
      - DAGSTER_POSTGRES_USER=dagster_user
      - DAGSTER_POSTGRES_PASSWORD=dagster_user
      - DAGSTER_POSTGRES_DB=postgres
      # Data ingestion database settings (for asset execution)
      - DATA_INGESTION_DB_HOST=postgres
      - DATA_INGESTION_DB_PORT=5432
      - DATA_INGESTION_DB_USER=data_ingestion_user
      - DATA_INGESTION_DB_PASSWORD=data_ingestion_user
      - DATA_INGESTION_DB_DATABASE=postgres
      # dbt database settings (for asset execution)
      - DBT_DB_HOST=postgres
      - DBT_DB_PORT=5432
      - DBT_DB_USER=dbt_user
      - DBT_DB_PASSWORD=dbt_user
      - DBT_DB_DATABASE=postgres
      - DBT_PROJECT_DIR=/dbt
      - DBT_PROFILES_DIR=/dbt
      - DBT_TARGET=dev
    volumes:
      - ./dbt:/dbt:ro  # Mount dbt project as read-only for Dagster to execute
      - ./data_ingestion:/data_ingestion:ro  # Mount data_ingestion for subprocess execution
    depends_on:
      flyway-init:
        condition: service_completed_successfully

  dbt-docs:
    build: ./dbt
    container_name: dbt_docs_container
    entrypoint: [ "/bin/sh", "-c" ]
    command: [ "dbt docs generate && dbt docs serve --host 0.0.0.0 --port 8080" ]
    ports:
      - "8080:8080"
    environment:
      - DB_HOST=postgres
      - DB_PORT=5432
      - DB_USER=dbt_user
      - DB_PASSWORD=dbt_user
      - DB_DATABASE=postgres
    depends_on:
      flyway-init:
        condition: service_completed_successfully

  semantic_layer_server:
    build: ./semantic_layer_server
    container_name: semantic_layer_server_container
    ports:
      - "8000:8000"
    environment:
      - DB_HOST=postgres
      - DB_PORT=5432
      - DB_USER=mcp_user
      - DB_PASSWORD=mcp_user
      - DB_DATABASE=postgres
      - SEMANTIC_LAYER_PATH=semantic_layer.yaml
    depends_on:
      flyway-init:
        condition: service_completed_successfully
```

**Key changes**:
- **Removed**: `data-ingestion` and `dbt` services (now triggered via Dagster)
- **Added**: `dagster` service with webserver + daemon
- **Modified**: `dbt-docs` no longer depends on `dbt` service completion (can start immediately after flyway-init)
- **Volumes**: Dagster mounts `dbt/` and `data_ingestion/` as read-only for execution

**Service startup order**:
1. `postgres` starts
2. `flyway-init` runs after postgres healthy (creates `dagster` schema)
3. `dagster`, `dbt-docs`, `semantic_layer_server` all start in parallel after flyway-init completes

### 10. Dagster Workspace Configuration

**Validates: Requirements 1.4, 2.1**

Create `dagster_orchestration/workspace.yaml` for code location configuration:

```yaml
load_from:
  - python_package:
      package_name: dagster_orchestration
      working_directory: /app
```

Create `dagster_orchestration/dagster.yaml` for storage configuration:

```yaml
storage:
  postgres:
    postgres_db:
      username:
        env: DAGSTER_POSTGRES_USER
      password:
        env: DAGSTER_POSTGRES_PASSWORD
      hostname:
        env: DAGSTER_POSTGRES_HOST
      db_name:
        env: DAGSTER_POSTGRES_DB
      port:
        env: DAGSTER_POSTGRES_PORT
      params:
        connect_timeout: 10

run_launcher:
  module: dagster.core.launcher
  class: DefaultRunLauncher

run_coordinator:
  module: dagster.core.run_coordinator
  class: DefaultRunCoordinator

compute_logs:
  module: dagster.core.storage.local_compute_log_manager
  class: LocalComputeLogManager
  config:
    base_dir: /app/logs

telemetry:
  enabled: false
```

**Key design choices**:
- Postgres storage for durability (run history persists across container restarts)
- Environment variable configuration matches docker-compose
- Local compute log storage in `/app/logs` volume
- Telemetry disabled (matches dbt's `send_anonymous_usage_stats: false`)

## Data Flow

### Manual Pipeline Execution Flow

```mermaid
sequenceDiagram
    actor User
    participant UI as Dagster UI
    participant Daemon as Dagster Daemon
    participant Assets as Asset Executors
    participant DB as Postgres Database
    
    User->>UI: Click "Materialize All" on full_pipeline job
    UI->>Daemon: Queue run
    Daemon->>Assets: Execute fetch_continents asset
    Assets->>DB: Truncate + load brnz.continent_raw (as data_ingestion_user)
    Assets-->>Daemon: Success
    Daemon->>Assets: Execute fetch_countries asset
    Assets->>DB: Truncate + load brnz.country_raw (as data_ingestion_user)
    Assets-->>Daemon: Success
    Daemon->>Assets: Execute fetch_airports asset
    Assets->>DB: Truncate + load brnz.airport_raw (as data_ingestion_user)
    Assets-->>Daemon: Success
    Daemon->>Assets: Execute dbt models (parallel where possible)
    Assets->>DB: Transform bronze → silver → gold (as dbt_user)
    Assets-->>Daemon: Success
    Daemon->>DB: Store run metadata in dagster schema (as dagster_user)
    Daemon-->>UI: Run complete
    UI-->>User: Display success with execution time
```

### Error Handling Flow

```mermaid
sequenceDiagram
    actor User
    participant UI as Dagster UI
    participant Daemon as Dagster Daemon
    participant Assets as Asset Executors
    participant DB as Postgres
    
    User->>UI: Trigger full_pipeline
    Daemon->>Assets: Execute fetch_continents
    Assets->>DB: Write to brnz.continent_raw
    Assets-->>Daemon: Success
    Daemon->>Assets: Execute fetch_countries
    Assets->>DB: Write to brnz.country_raw
    Assets--XDaemon: Failure (Wikidata timeout)
    Daemon->>DB: Store failure event in dagster.event_logs
    Daemon->>Assets: Skip fetch_airports (dependency failed)
    Daemon->>Assets: Skip dbt models (dependency failed)
    Daemon-->>UI: Run failed
    UI-->>User: Show error message + stack trace
    User->>UI: Click "Re-execute" on fetch_countries
    Daemon->>Assets: Execute fetch_countries only
    Assets->>DB: Retry write to brnz.country_raw
    Assets-->>Daemon: Success
    User->>UI: Click "Re-execute from failure"
    Daemon->>Assets: Resume pipeline from fetch_airports
    Assets->>DB: Complete pipeline
    Assets-->>Daemon: Success
    Daemon-->>UI: Run complete
```

## Error Handling

**Validates: Requirements 8.1, 8.2, 8.3, 8.4, 8.5**

### Asset-Level Error Handling

Each asset captures and logs errors:

1. **Data fetcher failures**:
   - Subprocess non-zero exit code raises `RuntimeError`
   - Dagster marks asset as failed
   - Error message and stderr captured in event log
   - Downstream assets (fetch_airports, dbt models) skipped

2. **dbt model failures**:
   - `dagster-dbt` integration captures dbt errors
   - Failed model marked as failed asset
   - dbt compilation/runtime errors visible in Dagster UI
   - Downstream models skipped

3. **Database connection failures**:
   - SQLAlchemy connection errors propagate to asset failure
   - Tenacity retry logic handles transient failures (similar to `data_ingestion/sparql_client.py`)
   - Persistent failures fail the asset with connection error details

### Run-Level Error Handling

Dagster daemon handles run-level failures:

1. **Partial success tracking**: Assets that succeeded before failure remain marked as succeeded
2. **Failure propagation**: Failed asset prevents downstream asset execution
3. **Metadata preservation**: Run status, timestamps, and logs stored in `dagster.runs` and `dagster.event_logs`

### Retry Capabilities

**Validates: Requirements 8.3, 8.4**

Dagster UI provides multiple retry options:

1. **Re-execute from failure**: Re-run only failed assets and their downstream dependencies
2. **Re-execute asset**: Re-run a single asset (ignoring upstream state)
3. **Re-execute full run**: Start fresh run of entire job

All retry options accessible via UI:
- Run details page → "Re-execute" button
- Asset details page → "Materialize" button
- Launchpad → Manual asset selection

## Testing Strategy

### Unit Tests

**Coverage target**: 80% (matching `data_ingestion` and `semantic_layer_server`)

1. **Config module tests** (`tests/unit/test_config.py`):
   - Settings classes parse environment variables correctly
   - Connection string builders produce valid URLs
   - Default values match docker-compose expectations

2. **Resource module tests** (`tests/unit/test_resources.py`):
   - Database resource creates SQLAlchemy engines with correct config
   - Connection pooling parameters set correctly

3. **Asset tests** (`tests/unit/test_assets.py`):
   - Data ingestion assets call subprocess with correct environment
   - Error handling raises RuntimeError on non-zero exit
   - Logging captures subprocess output

4. **Job tests** (`tests/unit/test_jobs.py`):
   - Job definitions select correct assets
   - Asset selection matches expected groups

### Integration Tests

Not included in MVP but recommended for future work:

1. **End-to-end pipeline test**: Execute full_pipeline job against test database
2. **Incremental model test**: Verify dbt merge strategy preserves `inserted_at` on updates
3. **Retry test**: Verify failed asset can be re-executed successfully

### Manual Testing Checklist

Pre-deployment validation:

1. ✅ `docker compose up --build` starts all services without errors
2. ✅ Dagster UI accessible at `http://localhost:3000`
3. ✅ Full pipeline visible in UI with correct asset dependencies
4. ✅ Materialize full_pipeline succeeds
5. ✅ Bronze tables populated with data
6. ✅ dbt models execute and populate silver/gold layers
7. ✅ Run history visible in Dagster UI
8. ✅ Failed asset shows error message in UI
9. ✅ Re-execute from failure works
10. ✅ dbt docs accessible at `http://localhost:8080`
11. ✅ MCP server accessible at `http://localhost:8000`

## Documentation Updates

**Validates: Requirements 10.1, 10.2, 10.3, 10.4, 10.5**

### Repository Root `AGENTS.md`

Update service topology section:

```markdown
## Service topology (docker-compose.yaml)

Startup order, enforced via `depends_on`:

1. `postgres` — Postgres image, exposed on `5432`, credentials `postgres`/`postgres`. Healthcheck
   via `pg_isready`.
2. `flyway-init` — runs once `postgres` is healthy. Applies every migration in `flyway/init/`
   against the `postgres` database using `flyway/init/flyway.toml`. Must complete successfully
   before `dagster`, `dbt-docs`, and `semantic_layer_server` start.
3. `dagster` — built from `dagster_orchestration/Dockerfile`, runs both webserver and daemon via `dagster dev`.
   Exposes Dagster UI on port 3000. Orchestrates data ingestion fetchers and dbt models. Connects
   to the `postgres` service using `DAGSTER_POSTGRES_*` env vars for metadata storage and `DB_*`
   env vars for data fetcher/dbt execution.
4. `dbt-docs` — built from `dbt/Dockerfile`, serves dbt documentation on port 8080. No longer
   depends on automatic dbt execution; documentation generated on startup.
5. `semantic_layer_server` — built from `semantic_layer_server/Dockerfile`, starts the FastMCP
   server once `flyway-init` has completed successfully. Runs as the `mcp_user` database role with
   read-only access to the gold schema. Exposed on port `8000`.

**Removed services**: `data-ingestion` and `dbt` services have been removed from automatic
execution. Data ingestion and dbt transformations are now triggered manually via the Dagster UI.

When adding a new service that reads or writes the database, depend on `flyway-init` completing
successfully, not just on `postgres` being healthy, otherwise it may race the schema migrations.
```

Add new sub-project section:

```markdown
- `dagster_orchestration/` — Dagster orchestration service that coordinates execution of data ingestion scripts
  and dbt transformations. Provides a web UI for manual pipeline triggering, run history tracking,
  and error diagnostics. Stores metadata in a dedicated `dagster` schema within the Postgres
  database. See `dagster_orchestration/AGENTS.md`.
```

### Repository Root `README.md`

Add usage section:

```markdown
## Running the Stack

```shell
docker compose up --build       # start postgres, run migrations, start services
docker compose down              # stop services
docker compose down -v --remove-orphans   # full teardown, including volumes
```

After startup, access:
- **Dagster UI**: http://localhost:3000 — trigger and monitor data pipelines
- **dbt Docs**: http://localhost:8080 — browse data model documentation
- **MCP Server**: http://localhost:8000 — query gold layer via Model Context Protocol

## Manual Pipeline Execution

The data pipeline no longer runs automatically on startup. To populate the database:

1. Open the Dagster UI at http://localhost:3000
2. Navigate to "Assets" in the sidebar
3. Click "Materialize all" to execute the full pipeline, or
4. Select individual assets (fetchers or dbt models) and click "Materialize"

The pipeline executes in dependency order:
- `fetch_continents` → `fetch_countries` → `fetch_airports` (populate bronze layer)
- dbt models (transform bronze → silver → gold layers)

Run history, logs, and error details are visible in the Dagster UI.
```

### Repository Root `CHANGELOG.md`

Add new entry (version increment determined during implementation):

```markdown
## [X.Y.Z] - 2024-MM-DD

### Added

- Dagster orchestration service for manual pipeline execution via web UI
- `dagster_orchestration/` sub-project with Dagster assets for data ingestion and dbt models
- Postgres-backed Dagster metadata storage in dedicated `dagster` schema
- `dagster_user` database role with read-write access to `dagster` schema
- dbt-docs service for browsing data model documentation
- Flyway migration `V20__Create_dagster_schema.sql` for Dagster metadata

### Changed

- Replaced automatic data ingestion and dbt execution with manual Dagster-triggered runs
- Updated docker-compose.yaml to remove `data-ingestion` and `dbt` services
- Modified service startup sequence: postgres → flyway-init → dagster_orchestration/dbt-docs/semantic_layer_server

### Removed

- Automatic pipeline execution on `docker compose up`
- `data-ingestion` and `dbt` services from docker-compose.yaml (functionality moved to Dagster)
```

### `dagster_orchestration/AGENTS.md`

New file documenting the Dagster sub-project for AI assistants:

```markdown
# AGENTS.md — dagster

Instructions for AI assistants working in this sub-project. Scope: `dagster_orchestration/` only. For
human-oriented documentation see `dagster_orchestration/README.md`. For how this sub-project fits into the wider
repo see `../AGENTS.md`.

## Purpose

Orchestrates data ingestion scripts and dbt transformations via Dagster. Provides a web UI for
manual pipeline execution, run history tracking, and error diagnostics. Stores metadata in a
dedicated `dagster` schema within the Postgres database. Runs as multiple database roles depending
on the operation: `dagster_user` for metadata storage, `data_ingestion_user` for fetcher execution,
and `dbt_user` for dbt model execution.

## Architecture

- `src/dagster_orchestration/config.py` — Pydantic settings for database, Dagster, data ingestion, and dbt configuration
- `src/dagster_orchestration/resources.py` — Dagster resources for SQLAlchemy database engines
- `src/dagster_orchestration/assets/data_ingestion.py` — Dagster assets wrapping data_ingestion fetcher scripts
- `src/dagster_orchestration/assets/dbt.py` — Dagster-dbt integration for dbt model assets
- `src/dagster_orchestration/jobs.py` — Job definitions (full_pipeline, data_ingestion_only, dbt_only)
- `src/dagster_orchestration/definitions.py` — Dagster Definitions object wiring assets, jobs, and resources
- `workspace.yaml` — Code location configuration for Dagster webserver
- `dagster.yaml` — Storage and launcher configuration for Dagster daemon

## Standards and conventions

- **Python version**: `>=3.14.6`. Managed with `uv`; always use `uv sync` / `uv run`, not `pip`
  or a manually activated venv.
- **Versioning**: do not change the `version` in `pyproject.toml`. It stays at `0.1.0`. Releases
  are versioned at repo level in `../VERSION`.
- **Docstrings**: Google-style, required on public modules/functions/classes (ruff's `D` rules).
- **Keyword arguments**: prefer calling functions with keyword arguments (`foo(a=b)`) over
  positional arguments (`foo(b)`).
- **Linting/formatting**: `ruff` with `select = ["ALL"]` minus standard ignores. Line length 120,
  double quotes. Run `uv run task lint` / `uv run task format`.
- **Type checking**: `ty` (`uv run task check-types`). Keep functions fully type-annotated.
- **Tests**: `pytest` under `tests/unit/`, coverage gate 80%. Run `uv run task tests`.
- **Task runner**: use `uv run task <name>` (see `pyproject.toml`'s `[tool.taskipy.tasks]`).
- **Docker image**: multi-stage build, non-root `app` user, `dagster dev` command.
```

### `dagster_orchestration/README.md`

New file documenting the Dagster sub-project for humans:

```markdown
# Dagster Orchestration Service

Dagster-based orchestration service for the semantic-mcp-playground data pipeline.

## Features

- **Manual Pipeline Execution**: Trigger data ingestion and dbt transformations via web UI
- **Run History**: Track pipeline execution history with timestamps, duration, and status
- **Error Diagnostics**: View detailed error messages and stack traces for failed runs
- **Retry Capabilities**: Re-execute failed assets without re-running successful upstream dependencies
- **Asset Lineage**: Visualize data flow from bronze → silver → gold layers

## Architecture

- **Assets**: Dagster assets wrap data_ingestion fetcher scripts and dbt models
- **Jobs**: Pre-defined jobs for full pipeline, data ingestion only, and dbt only
- **Resources**: Database connections for different service roles (data_ingestion_user, dbt_user)
- **Storage**: Postgres-backed metadata storage in `dagster` schema

## Usage

### Starting the Service

```shell
docker compose up --build dagster
```

Access the Dagster UI at http://localhost:3000

### Manual Pipeline Execution

1. Navigate to "Assets" in the sidebar
2. Click "Materialize all" to execute the full pipeline
3. Monitor execution in real-time
4. View run history in "Runs" tab

### Re-executing Failed Runs

1. Navigate to the failed run in "Runs" tab
2. Click "Re-execute from failure" to resume from the failed asset
3. Or click "Re-execute" to start the full run from scratch

## Development

### Setup

```shell
uv sync
uv run task tests
```

### Running Locally

```shell
uv run dagster dev
```

## Future Enhancements

- **Scheduled Runs**: Add Dagster schedules for automatic daily/weekly pipeline execution
- **Sensors**: Monitor bronze layer for new data and trigger dbt transformations automatically
- **Partitioned Assets**: Support date-based partitioning for incremental data loads
```

## Future Enhancements

**Validates: Requirement 9.1, 9.2, 9.3**

The design supports these future enhancements without significant refactoring:

### 1. Scheduled Pipeline Execution

Add a Dagster schedule to `jobs.py`:

```python
from dagster import ScheduleDefinition

daily_pipeline_schedule = ScheduleDefinition(
    name="daily_full_pipeline",
    cron_schedule="0 2 * * *",  # 2 AM daily
    job=full_pipeline,
)
```

Register in `definitions.py`:

```python
defs = Definitions(
    assets=all_assets,
    jobs=[full_pipeline, data_ingestion_only, dbt_only],
    schedules=[daily_pipeline_schedule],  # Add schedules list
    resources={...},
)
```

No structural changes required; schedule definitions added incrementally.

### 2. Bronze Layer Sensors

Add a sensor to trigger dbt transformations when bronze data changes:

```python
from dagster import sensor, RunRequest, SensorEvaluationContext

@sensor(
    name="bronze_data_updated",
    job=dbt_only,
)
def bronze_data_sensor(context: SensorEvaluationContext):
    """Trigger dbt transformations when bronze layer updated."""
    # Query database for recent bronze layer updates
    # Return RunRequest if new data detected
    ...
```

### 3. Partitioned Assets

Add date-based partitioning to data fetchers for incremental loads:

```python
from dagster import DailyPartitionsDefinition

@asset(
    partitions_def=DailyPartitionsDefinition(start_date="2024-01-01"),
    ...
)
def fetch_continents_asset(context: AssetExecutionContext):
    """Fetch continents for specific date partition."""
    partition_date = context.partition_key
    # Execute fetcher with date filter
    ...
```

### 4. Multi-Container Deployment

For production, separate webserver and daemon into different containers:

- `dagster-webserver` service: `CMD ["dagster-webserver", "-h", "0.0.0.0", "-p", "3000"]`
- `dagster-daemon` service: `CMD ["dagster-daemon", "run"]`

Both services share the same code location and Postgres storage.

## Traceability Matrix

| Requirement | Design Component | Validation |
|------------|------------------|------------|
| 1.1 | dagster_orchestration/ sub-project structure | Dagster Sub-Project section |
| 1.2 | pyproject.toml, Dockerfile, AGENTS.md, README.md | Dagster Sub-Project section |
| 1.3 | pyproject.toml dependencies | Dagster Sub-Project section |
| 1.4 | docker-compose.yaml dagster service | Docker Compose Changes section |
| 1.5 | depends_on: flyway-init | Docker Compose Changes section |
| 1.6 | ports: "3000:3000" | Docker Compose Changes section |
| 1.7 | environment: DB_* variables | Docker Compose Changes section |
| 2.1 | dagster.yaml storage.postgres config | Dagster Workspace Configuration section |
| 2.2 | V20__Create_dagster_schema.sql | Flyway Migrations section |
| 2.3 | CREATE SCHEMA dagster | Flyway Migrations section |
| 2.4 | Migration V20 follows V19 | Flyway Migrations section |
| 2.5 | CREATE ROLE dagster_user | Flyway Migrations section |
| 2.6 | GRANT permissions to dagster_user | Flyway Migrations section |
| 3.1 | fetch_continents/countries/airports assets | Data Ingestion Assets section |
| 3.2 | deps=["fetch_continents"] on fetch_countries | Data Ingestion Assets section |
| 3.3 | deps=["fetch_countries"] on fetch_airports | Data Ingestion Assets section |
| 3.4 | subprocess.run() with fetcher script | Data Ingestion Assets section |
| 3.5 | RuntimeError on non-zero exit | Data Ingestion Assets section |
| 3.6 | Dagster UI retry capabilities | Error Handling section |
| 3.7 | env: data_ingestion_user credentials | Data Ingestion Assets section |
| 4.1 | dagster-dbt integration | dbt Assets section |
| 4.2 | DbtProject(project_dir="/dbt") | dbt Assets section |
| 4.3 | deps on data fetchers (implicit via Definitions) | dbt Assets section |
| 4.4 | dbt manifest parsing for dependencies | dbt Assets section |
| 4.5 | dbt.cli(["build"]) execution | dbt Assets section |
| 4.6 | Incremental models work without modification | dbt Assets section |
| 4.7 | DBT_DB_USER=dbt_user | Docker Compose Changes section |
| 4.8 | dagster-dbt captures errors | Error Handling section |
| 5.1 | postgres service unchanged | Docker Compose Changes section |
| 5.2 | flyway-init runs V20 migration | Docker Compose Changes section |
| 5.3 | dagster depends_on: flyway-init | Docker Compose Changes section |
| 5.4 | semantic_layer_server depends_on: flyway-init | Docker Compose Changes section |
| 5.5 | data-ingestion service removed | Docker Compose Changes section |
| 5.6 | dbt service removed | Docker Compose Changes section |
| 5.7 | DB_* env vars in dagster service | Docker Compose Changes section |
| 5.8 | Dagster UI shows pipeline structure | Manual Pipeline Execution Flow |
| 6.1 | dbt-docs service defined | Docker Compose Changes section |
| 6.2 | dbt docs serve command | Docker Compose Changes section |
| 6.3 | depends_on: flyway-init | Docker Compose Changes section |
| 6.4 | ports: "8080:8080" | Docker Compose Changes section |
| 6.5 | dbt docs generate in command | Docker Compose Changes section |
| 6.6 | dbt docs serve in command | Docker Compose Changes section |
| 7.1 | full_pipeline job definition | Job Definitions section |
| 7.2 | AssetSelection.all() in job | Job Definitions section |
| 7.3 | Dagster UI real-time status | Manual Pipeline Execution Flow |
| 7.4 | Run completion status display | Manual Pipeline Execution Flow |
| 7.5 | Individual asset materialization | Job Definitions section |
| 8.1 | RuntimeError captures error message | Error Handling section |
| 8.2 | Dagster event logs store errors | Error Handling section |
| 8.3 | Re-execute from failure button | Error Handling section |
| 8.4 | Partial success tracking | Error Handling section |
| 8.5 | Run metadata in dagster.runs | Error Handling section |
| 9.1 | ScheduleDefinition example | Future Enhancements section |
| 9.2 | dagster_orchestration/README.md schedule docs | Documentation Updates section |
| 9.3 | No structural barriers to schedules | Future Enhancements section |
| 10.1 | AGENTS.md service topology update | Documentation Updates section |
| 10.2 | AGENTS.md startup sequence update | Documentation Updates section |
| 10.3 | README.md usage instructions | Documentation Updates section |
| 10.4 | CHANGELOG.md entry | Documentation Updates section |
| 10.5 | VERSION increment (during implementation) | Documentation Updates section |
