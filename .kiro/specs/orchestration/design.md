# Design Document

## Overview

This design integrates Dagster as the orchestration layer for the semantic-mcp-playground data pipeline. Dagster will
replace the current automatic execution model (where `data-ingestion` and `dbt` services run once on
`docker compose up`) with a manual, user-triggered workflow. The existing Python ingestion code and dbt models remain
unchanged; Dagster wraps them as software-defined assets with explicit lineage tracking through the bronze → silver →
gold medallion architecture.

The implementation adds a single `dagster` service to `docker-compose.yaml` and creates a new `dagster/` directory
containing asset definitions, Dagster configuration, and a Dockerfile. No code changes are required in `data_ingestion/`
or `dbt/`—both sub-projects are consumed as libraries. The Dagster web UI (port 3000) provides visibility into asset
dependencies, execution logs, and materialization history, while preserving the project's local-first, Docker
Compose-managed architecture.

## Key Design Decisions

### 1. Single Dagster Container for Web UI + Daemon

Dagster can run as separate `webserver` and `daemon` containers, but for local development simplicity we consolidate
both into a single service using Dagster's `dagster dev` command (or equivalent production-ready startup that runs both
processes). This keeps the Docker Compose stack lightweight and avoids the complexity of inter-service communication for
a development environment.

**Alternative considered**: Separate `dagster-webserver` and `dagster-daemon` services. Rejected because it adds
operational overhead (health checks, networking, restart policies) without benefit at this project's scale.

### 2. Assets Wrap Existing Code, Not Replace It

The `data_ingestion` package and dbt models remain independently runnable (`uv run fetch-all`, `dbt build`). Dagster
imports them as libraries and invokes them through thin asset wrappers. This preserves the existing code structure,
allows future orchestrator migration if needed, and keeps Dagster-specific logic isolated to the `dagster/` directory.

**Alternative considered**: Rewrite ingestion scripts as Dagster `@op`-based jobs. Rejected because it couples the
pipeline logic to Dagster and duplicates code that already works.

### 3. Asset-Per-Bronze-Table Granularity for Ingestion

Each bronze table (`brnz.continent`, `brnz.country`, `brnz.airport`) gets its own Dagster asset wrapping the
corresponding fetch script (`fetch_continents`, `fetch_countries`, `fetch_airports`). This allows users to refresh
individual datasets without re-fetching all reference data, and provides per-table execution logs and failure isolation.

**Alternative considered**: Single `bronze_all` asset that calls `fetch_all.py`. Rejected because it loses granularity
and prevents selective refresh.

### 4. dbt Models Auto-Discovered via `dagster-dbt` Integration

Dagster's `dagster-dbt` library parses the dbt project's manifest and generates one asset per model, automatically
inferring dependencies from dbt's DAG. This eliminates manual asset registration for the ~10+ existing models and future
additions, and ensures Dagster's lineage always matches dbt's actual model dependencies.

**Alternative considered**: Manually define one asset per dbt model. Rejected because it's brittle (easy to drift from
dbt's real DAG) and requires maintenance whenever a model is added or dependencies change.

### 5. Cross-Layer Dependencies via Asset Keys

Data ingestion assets and dbt assets live in separate Python modules but declare dependencies using Dagster's `AssetKey`
mechanism. For example, the `dbt_model_slvr_l1_continent` asset (auto-discovered from dbt) depends on the
`bronze_continent` asset (manually defined for the fetch script). These cross-layer dependencies are explicit in the
asset graph and enforced at materialization time.

**Implementation**: The `dagster-dbt` integration automatically creates `AssetKey` references for dbt sources declared
in `models/bronze/_sources.yml`. We ensure the ingestion asset keys match those source keys (e.g., both use
`AssetKey(["bronze", "continent"])`), creating a unified lineage graph.

### 6. No Schedules or Sensors by Default

Assets are defined with no attached schedules or sensors. Materialization is entirely manual through the Dagster UI.
This satisfies the requirement that nothing runs automatically on startup and allows users to control when data loads
occur.

**Future extension**: Users can add schedules or freshness sensors later by editing the Dagster repository definition,
without changing asset code.

### 7. Per-Service Database Roles Preserved

Dagster does not connect to Postgres directly for orchestration metadata—it uses its own SQLite-backed storage for run
history and asset metadata. When materializing an asset, Dagster invokes the underlying code (fetch script or dbt
command), which connects using the existing role-based credentials:

- Data ingestion assets: execute fetch scripts that connect as `data_ingestion_user`
- dbt assets: execute `dbt run` commands that connect as `dbt_user`

Dagster orchestrates; it does not read or write data itself. This preserves the least-privilege security model.

## Architecture

### Component Overview

```mermaid
graph TB
    subgraph "Docker Compose Stack"
        P[Postgres<br/>postgres:5432]
        F[Flyway Init<br/>one-shot migration]
        D[Dagster<br/>localhost:3000<br/>webserver + daemon]
        S[Semantic Layer Server<br/>localhost:8000]
    end

    subgraph "Dagster Assets"
        BC[bronze_continent]
        BCo[bronze_country]
        BA[bronze_airport]
        S1C[slvr_l1_continent]
        S1Co[slvr_l1_country]
        S1A[slvr_l1_airport]
        S2C[slvr_l2_continent]
        S2Co[slvr_l2_country]
        S2A[slvr_l2_airport]
        S2CC[slvr_l2_country_continent]
        S2CNM[slvr_l2_continent_name_mapping]
        GC[gold assets...]
    end

    F -->|creates schemas| P
    D -->|depends on| F
    S -->|depends on| F
    BC -->|fetch_continents| P
    BCo -->|fetch_countries| P
    BA -->|fetch_airports| P
    BC --> S1C
    BCo --> S1Co
    BA --> S1A
    S1C --> S2C
    S1Co --> S2Co
    S1A --> S2A
    S2C --> S2CNM
    S2CNM --> S2CC
    S2Co --> S2CC
    S2C --> GC
    S2Co --> GC
    S2A --> GC
    S2CC --> GC
```

### Directory Structure

```
dagster/
├── Dockerfile                    # Multi-stage build, non-root user
├── AGENTS.md                     # Developer documentation for Dagster project
├── pyproject.toml                # Python 3.14, uv-managed, dagster + dagster-dbt deps
├── uv.lock                       # Locked dependencies
├── dagster_project/
│   ├── __init__.py               # Dagster Definitions export
│   ├── assets/
│   │   ├── __init__.py           # Asset group exports
│   │   ├── bronze_assets.py      # Data ingestion asset wrappers
│   │   └── dbt_assets.py         # dbt integration, auto-discovered models
│   ├── resources/
│   │   └── __init__.py           # Database connection resources (if needed)
│   └── constants.py              # Shared config (DB env vars, paths, asset key patterns)
└── workspace.yaml                # Dagster workspace configuration
```

### Docker Compose Changes

**Remove**:

- `data-ingestion` service (one-shot execution model no longer needed)
- `dbt` service (one-shot execution model no longer needed)
- `dbt-docs` service (documentation server becomes optional; can be re-added later as a manual service if desired)

**Keep**:

- `postgres`, `flyway-init`, `semantic_layer_server` (unchanged)

**Add**:

```yaml
dagster:
  build: ./dagster
  container_name: dagster_container
  ports:
    - "3000:3000"
  environment:
    - DAGSTER_HOME=/opt/dagster/dagster_home
    - DB_HOST=postgres
    - DB_PORT=5432
    - DB_DATABASE=postgres
    # DB_USER and DB_PASSWORD are NOT set here; each asset uses its specific role
    - DATA_INGESTION_USER=data_ingestion_user
    - DATA_INGESTION_PASSWORD=data_ingestion_user
    - DBT_USER=dbt_user
    - DBT_PASSWORD=dbt_user
  volumes:
    - ./data_ingestion:/workspace/data_ingestion:ro  # Mount for library import
    - ./dbt:/workspace/dbt:ro                        # Mount for dbt project access
  depends_on:
    flyway-init:
      condition: service_completed_successfully
```

**Rationale for volume mounts**: Dagster needs access to the `data_ingestion` package (to import and call fetch
functions) and the `dbt/` project directory (for `dagster-dbt` to parse `dbt_project.yml` and `manifest.json`). Mounting
read-only prevents accidental modification.

## Data Flow

### Manual Execution Workflow

1. **Startup**: User runs `docker compose up --build`
    - Postgres starts and becomes healthy
    - Flyway runs migrations, creates schemas and tables, exits successfully
    - Dagster starts webserver + daemon, loads asset definitions, serves UI on port 3000
    - Semantic layer server starts (depends on Flyway, not on data presence)
    - **No data is loaded yet**

2. **Asset Materialization**: User opens `http://localhost:3000`, views asset graph
    - **Option A**: Click "Materialize all" to run full pipeline (bronze → silver → gold)
    - **Option B**: Select specific assets (e.g., `bronze_continent` + downstream) and materialize subset
    - Dagster resolves dependencies, materializes in topological order
    - Each asset execution is logged; success/failure recorded

3. **Incremental Refresh**: User wants to update airport data only
    - Click `bronze_airport`, then "Materialize selected"
    - Dagster re-runs `fetch_airports`, truncates and reloads `brnz.airport`
    - User then materializes downstream dbt models (`slvr_l1_airport`, `slvr_l2_airport`, gold assets) manually or in
      bulk

### Asset Dependency Graph

```
bronze_continent ──→ slvr_l1_continent ──→ slvr_l2_continent ──┐
                                                                 ├──→ slvr_l2_continent_name_mapping
bronze_country ────→ slvr_l1_country ────→ slvr_l2_country ────┐│
                                                                 │├──→ slvr_l2_country_continent ──→ gold assets
bronze_airport ────→ slvr_l1_airport ────→ slvr_l2_airport ────┘│
                                                                  │
                                                                  └──→ gold assets
```

**Key invariants**:

- Bronze assets have no upstream dependencies (they fetch from external sources)
- `slvr_l1` assets depend on their corresponding bronze asset only
- `slvr_l2` assets depend on their corresponding `slvr_l1` asset, with additional cross-entity dependencies (e.g.,
  `slvr_l2_country_continent` depends on both `slvr_l2_country` and `slvr_l2_continent_name_mapping`)
- Gold assets depend on `slvr_l2` assets (exact dependencies TBD as gold models are added)

## Components and Interfaces

### Dagster Service

- **Type**: Docker container running Dagster webserver + daemon
- **Image**: Built from `dagster/Dockerfile`
- **Exposed ports**: 3000 (web UI + GraphQL API)
- **Dependencies**: Flyway Init (must complete successfully before start)
- **Responsibilities**:
    - Serve web UI for asset visualization and materialization
    - Execute user-triggered asset materializations
    - Track execution history and lineage
    - Stream logs from underlying processes (fetch scripts, dbt commands)

### Bronze Assets Module (`dagster_project/assets/bronze_assets.py`)

- **Type**: Python module defining Dagster assets
- **Responsibilities**:
    - Wrap each data ingestion fetch script as a Dagster asset
    - Provide asset metadata (key, group, compute kind)
    - Log execution start/completion
- **Interface**: Each asset is a Python function decorated with `@asset`, invoked by Dagster with an
  `AssetExecutionContext`

### dbt Assets Module (`dagster_project/assets/dbt_assets.py`)

- **Type**: Python module integrating `dagster-dbt`
- **Responsibilities**:
    - Discover dbt models from manifest
    - Generate Dagster assets for each dbt model
    - Execute `dbt build` for selected models
    - Stream dbt CLI output to Dagster logs
- **Interface**: `@dbt_assets` decorator function that yields dbt CLI events

### Data Ingestion Package (External)

- **Type**: Python package (`data_ingestion/`)
- **Interface exposed to Dagster**:
    - `fetch_continents.main() -> None`: Fetches and loads continent data
    - `fetch_countries.main() -> None`: Fetches and loads country data
    - `fetch_airports.main() -> None`: Fetches and loads airport data
- **Configuration**: Reads `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_DATABASE` from environment

### dbt Project (External)

- **Type**: dbt project (`dbt/`)
- **Interface exposed to Dagster**:
    - `dbt_project.yml`: Project metadata
    - `manifest.json`: Generated by `dbt parse`, contains full model DAG
    - `profiles.yml`: Database connection configuration (reads env vars)
- **Invocation**: Dagster calls `dbt build` via `DbtCliResource`

### Postgres Database (External)

- **Type**: Postgres 16 container
- **Interface**:
    - Standard Postgres connection (host:port, user, password, database)
    - Schemas: `brnz`, `slvr_l1`, `slvr_l2`, `gold`
    - Roles: `data_ingestion_user`, `dbt_user`, `mcp_user`
- **Used by**: Data ingestion scripts (via `data_ingestion` package), dbt models (via dbt CLI)

## Data Models

### Dagster Asset Model

**Asset**:

- `key`: `AssetKey` (e.g., `AssetKey(["bronze", "continent"])`)
    - Hierarchical identifier, corresponds to database schema + table/model name
- `group_name`: `str` (e.g., `"bronze"`, `"slvr_l1"`, `"slvr_l2"`, `"gold"`)
    - Logical grouping for UI organization
- `compute_kind`: `str` (e.g., `"python"`, `"dbt"`)
    - Execution method tag
- `deps`: `Set[AssetKey]`
    - Upstream dependencies, enforced at materialization time
- `metadata`: `Dict[str, Any]`
    - Optional metadata (e.g., row counts, freshness timestamps)

**Run**:

- `run_id`: `str` (UUID)
- `status`: `enum` (`NOT_STARTED`, `STARTED`, `SUCCESS`, `FAILURE`)
- `start_time`: `datetime`
- `end_time`: `datetime | None`
- `logs`: `List[str]` (captured stdout/stderr from executed code)
- `error`: `str | None` (exception trace if status is FAILURE)

**Materialization Event**:

- `asset_key`: `AssetKey`
- `run_id`: `str` (foreign key to Run)
- `timestamp`: `datetime`
- `metadata`: `Dict[str, Any]` (e.g., `{"rows_loaded": 42}`)

### Database Schema (Existing, Not Modified)

Dagster does not modify the application database schema. For reference, the existing schema (created by Flyway,
populated by data ingestion and dbt):

**Bronze Layer** (`brnz` schema):

- Tables: `continent`, `country`, `airport`
- Columns: `record_id BIGINT PRIMARY KEY`, `payload JSONB`, `data_source TEXT`, `inserted_at TIMESTAMPTZ`

**Silver Layer L1** (`slvr_l1` schema):

- Tables: `continent`, `country`, `airport`
- Columns: entity-specific typed columns (e.g., `continent_id BIGINT PRIMARY KEY`, `continent_name TEXT`, ...)

**Silver Layer L2** (`slvr_l2` schema):

- Tables: `continent`, `country`, `airport`, `country_continent`, `continent_name_mapping`
- Columns: deduplicated entity tables and bridge tables

**Gold Layer** (`gold` schema):

- Tables/views: TBD (future work)

Dagster assets materialize data into these tables but do not define their schema.

## Component Details

### Bronze Assets (`dagster_project/assets/bronze_assets.py`)

Each fetch script becomes a Dagster `@asset`:

```python
from dagster import asset, AssetExecutionContext
from data_ingestion.fetchers import fetch_continents, fetch_countries, fetch_airports


@asset(
    key=AssetKey(["bronze", "continent"]),
    compute_kind="python",
    group_name="bronze",
)
def bronze_continent(context: AssetExecutionContext) -> None:
    """Fetch continent reference data from Wikidata and load into brnz.continent."""
    context.log.info("Starting continent fetch...")
    fetch_continents.main()
    context.log.info("Continent fetch complete.")


@asset(
    key=AssetKey(["bronze", "country"]),
    compute_kind="python",
    group_name="bronze",
)
def bronze_country(context: AssetExecutionContext) -> None:
    """Fetch country reference data from Wikidata and load into brnz.country."""
    context.log.info("Starting country fetch...")
    fetch_countries.main()
    context.log.info("Country fetch complete.")


@asset(
    key=AssetKey(["bronze", "airport"]),
    compute_kind="python",
    group_name="bronze",
)
def bronze_airport(context: AssetExecutionContext) -> None:
    """Fetch airport reference data from Wikidata and load into brnz.airport."""
    context.log.info("Starting airport fetch...")
    fetch_airports.main()
    context.log.info("Airport fetch complete.")
```

**Design notes**:

- Each asset calls the existing `main()` function from the corresponding fetcher module
- `AssetKey` format matches dbt source names (see next section)
- `group_name="bronze"` organizes assets in the UI
- `compute_kind="python"` tags the execution method (shown in UI)
- Database connection config is read from environment variables by the `data_ingestion` package (no Dagster-specific
  resource needed)

### dbt Assets (`dagster_project/assets/dbt_assets.py`)

```python
from pathlib import Path
from dagster import AssetExecutionContext
from dagster_dbt import DbtCliResource, dbt_assets, DbtProject

# Point to the mounted dbt project directory
DBT_PROJECT_DIR = Path("/workspace/dbt")
DBT_PROFILES_DIR = DBT_PROJECT_DIR

dbt_project = DbtProject(
    project_dir=DBT_PROJECT_DIR,
    packaged_project_dir=DBT_PROJECT_DIR,
)


# Load dbt models as Dagster assets
@dbt_assets(
    manifest=dbt_project.manifest_path,
    project=dbt_project,
)
def dbt_semantic_mcp_playground_assets(context: AssetExecutionContext, dbt: DbtCliResource):
    """All dbt models from the semantic_mcp_playground project, auto-discovered."""
    yield from dbt.cli(["build"], context=context).stream()
```

**Design notes**:

- `dagster-dbt` parses `dbt_project.yml` and generates one asset per model automatically
- Asset keys are derived from dbt's model names (e.g., `dbt_model_slvr_l1_continent`)
- Dependencies between dbt models are inferred from dbt's DAG (via `ref()` calls)
- `dbt.cli(["build"])` runs `dbt build` for the selected models
- The dbt project connects to Postgres using `profiles.yml`, which reads `DB_USER=dbt_user` from the environment

**Cross-layer dependency linkage**: The `dagster-dbt` integration automatically recognizes dbt sources declared in
`models/bronze/_sources.yml`. When a dbt model references `{{ source('brnz', 'continent') }}`, Dagster creates a
dependency on `AssetKey(["bronze", "continent"])`, which matches the key of the `bronze_continent` asset defined above.
This bridges the gap between manually-defined ingestion assets and auto-discovered dbt assets.

### Dagster Repository Definition (`dagster_project/__init__.py`)

```python
from dagster import Definitions
from dagster_dbt import DbtCliResource
from .assets.bronze_assets import bronze_continent, bronze_country, bronze_airport
from .assets.dbt_assets import dbt_semantic_mcp_playground_assets, dbt_project

defs = Definitions(
    assets=[
        bronze_continent,
        bronze_country,
        bronze_airport,
        dbt_semantic_mcp_playground_assets,
    ],
    resources={
        "dbt": DbtCliResource(project_dir=dbt_project.project_dir),
    },
)
```

**Design notes**:

- All assets are registered in a single `Definitions` object
- No schedules or sensors are included (manual execution only)
- `DbtCliResource` is configured with the dbt project path for `dbt.cli()` invocations

### Dockerfile (`dagster/Dockerfile`)

```dockerfile
# Multi-stage build: builder resolves dependencies, runtime runs Dagster
FROM python:3.14-slim AS builder

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /build
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

# Runtime stage
FROM python:3.14-slim

# Create non-root user
RUN useradd -m -u 1000 dagster
USER dagster

WORKDIR /opt/dagster/app

# Copy venv from builder
COPY --from=builder --chown=dagster:dagster /build/.venv .venv

# Copy Dagster project code
COPY --chown=dagster:dagster dagster_project/ ./dagster_project/
COPY --chown=dagster:dagster workspace.yaml ./

ENV PATH="/opt/dagster/app/.venv/bin:$PATH"
ENV DAGSTER_HOME=/opt/dagster/dagster_home

# Create Dagster home directory for SQLite storage
RUN mkdir -p $DAGSTER_HOME

EXPOSE 3000

# Run webserver + daemon in dev mode (single process, suitable for local use)
CMD ["dagster", "dev", "-h", "0.0.0.0", "-p", "3000", "-w", "workspace.yaml"]
```

**Design notes**:

- Python 3.14 matches `data_ingestion` (dbt runs in its own container, so version mismatch is not an issue)
- `uv sync --frozen --no-dev` installs exact locked versions
- Non-root `dagster` user follows the project's existing security convention
- `dagster dev` runs both webserver and daemon in a single process (simpler than separate services)
- `DAGSTER_HOME` points to a directory for SQLite-backed run storage (persisted via volume if needed, but not required
  for basic functionality)

### Workspace Configuration (`dagster/workspace.yaml`)

```yaml
load_from:
  - python_module:
      module_name: dagster_project
      working_directory: /opt/dagster/app
      attribute: defs
```

This tells Dagster where to find the `Definitions` object.

## Database Roles and Permissions

Dagster itself does not connect to the application database (`postgres`). Asset execution invokes existing code that
connects with its designated role:

| Asset Type | Executed Code    | Database Role         | Permissions                                          |
|------------|------------------|-----------------------|------------------------------------------------------|
| `bronze_*` | `fetch_*.main()` | `data_ingestion_user` | Read-write `brnz` only                               |
| `dbt_*`    | `dbt build`      | `dbt_user`            | Read `brnz`, read-write `slvr_l1`, `slvr_l2`, `gold` |

Environment variables passed to the Dagster container:

- `DATA_INGESTION_USER`, `DATA_INGESTION_PASSWORD` (used by `data_ingestion` package's `config.py`)
- `DBT_USER`, `DBT_PASSWORD` (used by `dbt/profiles.yml`)

The `dagster` service does not set a single `DB_USER`—it exports role-specific credentials for each subsystem.

## Error Handling

### Asset Execution Failures

When an asset materialization fails (e.g., SPARQL timeout, dbt model syntax error):

1. Dagster marks the asset as `FAILED` in the UI
2. The error message and stack trace are captured and displayed in the run logs
3. Downstream assets are not materialized (dependency enforcement)
4. User can:
    - View logs to diagnose the issue
    - Fix the underlying code (if it's a code bug) or wait (if it's a transient network issue)
    - Re-materialize the failed asset directly from the UI

### Startup Failures

If Dagster fails to start (e.g., bad Python syntax in asset definitions, missing `dbt_project.yml`):

- The container logs the error to stderr
- The container may exit or enter a restart loop (depending on Docker Compose restart policy)
- User checks `docker compose logs dagster` to diagnose

**Mitigation**: Asset definitions are validated at import time; Dagster will refuse to start if `Definitions` cannot be
constructed, providing immediate feedback.

### Database Connection Failures

If an asset cannot connect to Postgres (e.g., wrong credentials, Postgres down):

- The underlying code (`fetch_*.main()` or `dbt build`) raises an exception
- Dagster captures it as an asset execution failure
- User sees the connection error in the run logs

**No special Dagster handling needed**: the existing code already has retry logic (e.g., `tenacity` in `data_ingestion`)
or clear error messages (e.g., dbt's connection test output).

## Testing Strategy

### Unit Tests

**Scope**: Test that asset definitions are well-formed and dependencies are correct, without executing the underlying
fetch/dbt logic.

**Approach**:

- Use `dagster_test` fixtures to validate the `Definitions` object loads without errors
- Assert asset keys, groups, and dependencies match expectations (e.g., `bronze_continent` has no upstream deps,
  `slvr_l1_continent` depends on `bronze_continent`)
- Mock the underlying fetch functions and dbt CLI invocations to verify assets call them with correct arguments

**Example test** (`dagster/tests/test_assets.py`):

```python
from dagster import build_op_context, materialize
from dagster_project import defs


def test_bronze_continent_asset_definition():
    """Verify bronze_continent asset is registered and has no dependencies."""
    asset = defs.get_asset_def("bronze_continent")
    assert asset is not None
    assert asset.group_name == "bronze"
    assert len(asset.asset_deps) == 0  # No upstream dependencies


def test_bronze_to_silver_dependency():
    """Verify slvr_l1_continent depends on bronze_continent."""
    asset = defs.get_asset_def("slvr_l1_continent")
    deps = {key.path[-1] for key in asset.asset_deps}
    assert "continent" in deps  # Depends on bronze.continent
```

**Testing philosophy**: Do not test `fetch_continents.main()` or dbt models here—those are tested in their respective
projects (`data_ingestion/tests/`, `dbt test`). Dagster tests verify only the orchestration layer (asset registration,
dependency graph correctness).

### Integration Tests

**Scope**: Verify the full pipeline runs end-to-end in a local Docker Compose environment.

**Approach** (manual, documented in `dagster/AGENTS.md`):

1. `docker compose down -v` (clean slate)
2. `docker compose up --build dagster`
3. Open Dagster UI, materialize all assets
4. Verify all assets succeed
5. Query Postgres to confirm data exists in bronze, silver, gold

**Not automated in CI**: This requires a running Postgres instance and actual network calls to Wikidata (or mocks set up
at the Docker Compose level), which is beyond the scope of fast unit tests. Document as a pre-release validation
checklist instead.

### Smoke Tests

**Scope**: Verify the Dagster service starts and the UI is accessible.

**Approach**: Add a health check to the Docker Compose service definition that curls the Dagster UI:

```yaml
dagster:
  # ... existing config ...
  healthcheck:
    test: [ "CMD", "curl", "-f", "http://localhost:3000/server_info" ]
    interval: 10s
    timeout: 5s
    retries: 5
```

If this passes, the webserver is running and the workspace loaded successfully.

## Logging and Observability

### Execution Logs

- **Source**: stdout/stderr from `fetch_*.main()` and `dbt build`
- **Capture**: Dagster automatically captures subprocess output and displays it in the UI under each run's "Logs" tab
- **Retention**: Stored in Dagster's run storage (SQLite in `$DAGSTER_HOME`), persists across container restarts if
  `DAGSTER_HOME` is a volume

### Asset Metadata

For each materialization, Dagster records:

- Start time, end time, duration
- Status (success, failure)
- User who triggered it (if authentication is added later)
- Logs and error traces

### Lineage Visualization

The Dagster UI's "Asset Lineage" view shows:

- The full dependency graph (bronze → silver → gold)
- Which assets are "stale" (upstream assets have been re-materialized more recently than downstream)
- Last materialization timestamp for each asset

This replaces the need for a separate lineage tool.

## Documentation Updates

### Repository Root (`../AGENTS.md`)

**Changes**:

- Remove documentation for the `data-ingestion` and `dbt` services (no longer run as one-shot services)
- Add `dagster` service to the "Service topology" section:
  ```
  5. `dagster` — built from `dagster/Dockerfile`, runs Dagster webserver + daemon. Depends on
     `flyway-init` completing successfully. Exposes web UI on port 3000. Does not automatically
     materialize assets on startup; user must trigger execution manually through the UI.
  ```
- Update "Running the stack" section:
  ```
  docker compose up --build       # start postgres, run migrations, start Dagster UI
  # Open http://localhost:3000, manually materialize assets
  ```

### Dagster Sub-Project (`dagster/AGENTS.md`)

**New file**, structured similarly to `data_ingestion/AGENTS.md` and `dbt/AGENTS.md`:

- **Purpose**: Orchestrates data ingestion and dbt transformations using Dagster's asset model
- **Architecture**: Asset definitions, dependency graph, how to add new assets
- **Running locally**: `docker compose up dagster`, accessing the UI
- **Testing**: How to run unit tests, what they cover
- **Standards**: Python 3.14, uv, no schedules by default, asset naming conventions

### README (`../README.md`)

**Changes**:

- Update "Getting Started" to mention Dagster UI and manual execution:
  ```
  3. Open the Dagster UI at http://localhost:3000
  4. Click "Materialize all" to load data and run transformations
  ```
- Add a "Data Pipeline" section explaining the bronze/silver/gold flow and how to trigger it via Dagster

### CHANGELOG (`../CHANGELOG.md`)

**Add** (under next version heading):

```markdown
### Added

- Dagster orchestration service for manual, user-triggered data pipeline execution
- Dagster web UI on port 3000 for asset materialization, lineage visualization, and execution logs
- Asset definitions wrapping data ingestion scripts and dbt models with explicit bronze → silver → gold dependencies

### Changed

- Removed automatic execution of `data-ingestion` and `dbt` services on `docker compose up`
- Data pipeline now requires manual triggering through Dagster UI instead of running automatically
```

## Migration Path

To preserve existing functionality during the transition:

1. **Phase 1 (this spec)**: Add Dagster, remove one-shot services
    - Users who want automatic execution on startup can temporarily add
      `command: ["dagster", "job", "execute", "-j", "materialize_all"]` to the `dagster` service (not part of the
      default implementation, but documented as an override option in `dagster/AGENTS.md`)

2. **Phase 2 (future)**: Add schedules/sensors as opt-in features
    - Document how to add a daily schedule for `bronze_*` assets
    - Add a freshness sensor that alerts if bronze data is >7 days old

3. **Phase 3 (future)**: Migrate `dbt-docs` back as a Dagster-triggered service
    - Add a manual "Generate dbt docs" action that runs `dbt docs generate && dbt docs serve`

## Correctness Properties

### Property 1: Service Initialization Without Execution

**Validates: Requirements 1.1, 1.2, 1.6, 4.1, 4.2**

For all Docker Compose startups, when `docker compose up` completes successfully, then Dagster webserver is running AND
listening on port 3000 AND no asset has been materialized.

**Validation approach**: Integration test that runs `docker compose up`, curls `http://localhost:3000/graphql` with a
query for asset materialization history, asserts the response shows zero materializations.

### Property 2: Manual Triggering Exclusivity

**Validates: Requirements 2.1, 2.4, 3.2, 3.6, 4.4**

For all assets, an asset transitions from unmaterialized to materialized if and only if a user explicitly triggers
materialization via the Dagster UI or API.

**Validation approach**: Unit test that verifies no schedules or sensors are attached to any asset definition (assert
`asset.schedules == []` and `asset.sensors == []` for every asset in `defs.get_all_asset_defs()`).

### Property 3: Dependency Enforcement

**Validates: Requirements 5.1, 5.2, 5.3, 5.5**

For all asset pairs (A, B) where B depends on A, B cannot successfully materialize unless A has been successfully
materialized more recently than B's last failed or unmaterialized state.

**Validation approach**: Unit test using Dagster's test harness: materialize `slvr_l1_continent` without first
materializing `bronze_continent`, assert the materialization fails with a dependency error.

### Property 4: Role-Based Execution Context

**Validates: Requirements 6.1, 6.2**

For all bronze asset materializations, the executed code connects to Postgres as `data_ingestion_user`. For all dbt
asset materializations, the executed code connects to Postgres as `dbt_user`.

**Validation approach**: Integration test with Postgres query logging enabled: materialize `bronze_continent`, query
`pg_stat_activity` or connection logs, assert the connection user is `data_ingestion_user`. Repeat for a dbt asset,
assert `dbt_user`.

### Property 5: Execution Observability

**Validates: Requirements 7.1, 7.2, 7.3**

For all asset materializations, when execution completes (success or failure), then Dagster UI displays execution
status, duration, logs, and error trace (if failure).

**Validation approach**: Integration test that materializes an asset via Dagster API, queries the run result via
GraphQL, asserts `run.status`, `run.duration`, and `run.logs` are non-empty.

### Property 6: Execution History Persistence

**Validates: Requirements 7.5**

For all materializations, the execution record persists in Dagster storage and survives Dagster service restarts.

**Validation approach**: Integration test that materializes an asset, stops the Dagster container, restarts it, queries
asset materialization history via API, asserts the previous run is still present.

## Open Questions

1. **dbt-docs service**: Should we keep it as a manual service (user starts it separately when needed) or remove it
   entirely? Current design removes it; can be re-added later if requested.
    - **Decision**: Remove for now, document re-addition as a future enhancement.

2. **Dagster run storage**: SQLite (ephemeral unless mounted) vs. Postgres (requires another schema). SQLite is simpler
   for local dev; Postgres is more production-ready.
    - **Decision**: Use SQLite in `$DAGSTER_HOME` (ephemeral by default). Users can mount a volume if they want
      persistent history. Document Postgres-backed storage as an advanced configuration option in `dagster/AGENTS.md`.

3. **Health checks**: Should `semantic_layer_server` depend on Dagster? Or just on `flyway-init`?
    - **Decision**: Depend only on `flyway-init`. The semantic layer server can start before data is loaded; queries
      will return empty results until assets are materialized, which is acceptable.

4. **Asset naming convention**: Should dbt assets use the full model name (`slvr_l1_continent`) or the alias
   (`continent`)? The former is unambiguous but verbose; the latter is concise but can collide across layers.
    - **Decision**: Use the full model name (what `dagster-dbt` generates by default). It matches dbt's own namespace
      and prevents key collisions.
