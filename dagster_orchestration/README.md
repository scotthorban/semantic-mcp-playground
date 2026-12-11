## Dagster Orchestration Sub-Project

![](dagster_orchestration/docs/img/python.svg)
![](dagster_orchestration/docs/img/unittest.svg)
![](dagster_orchestration/docs/img/coverage.svg)
![](dagster_orchestration/docs/img/ruff.svg)
![](dagster_orchestration/docs/img/ty.svg)
![](dagster_orchestration/docs/img/release.svg)

### 1. Description

Dagster-based orchestration service for the semantic-mcp-playground data pipeline. Coordinates execution of data
ingestion scripts and dbt transformations via a web UI at http://localhost:3000. Replaces automatic pipeline execution
with manual, UI-driven triggering while maintaining the existing medallion architecture (bronze → silver → gold layers).

The service runs as multiple database roles depending on the operation: `dagster_user` for metadata storage in the
`dagster` schema, `data_ingestion_user` for fetcher script execution (write access to `brnz` schema), and `dbt_user`
for dbt model execution (read access to `brnz`, write access to `slvr_l1`, `slvr_l2`, and `gold` schemas). See
`../AGENTS.md` for the full database role model.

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

The Dagster service is configured entirely through environment variables. Configuration is split into three logical
groups: Dagster metadata storage, data ingestion execution, and dbt execution.

#### Dagster Metadata Storage Configuration

| Variable                   | Default     | Description                                                |
|----------------------------|-------------|------------------------------------------------------------|
| `DAGSTER_POSTGRES_HOST`    | `localhost` | Postgres host for Dagster metadata                         |
| `DAGSTER_POSTGRES_PORT`    | `5432`      | Postgres port for Dagster metadata                         |
| `DAGSTER_POSTGRES_USER`    | `postgres`  | Postgres user for Dagster metadata (uses `dagster_user`)   |
| `DAGSTER_POSTGRES_PASSWORD`| `postgres`  | Postgres password for Dagster metadata                     |
| `DAGSTER_POSTGRES_DB`      | `postgres`  | Postgres database name for Dagster metadata                |

#### Data Ingestion Execution Configuration

| Variable                        | Default     | Description                                              |
|---------------------------------|-------------|----------------------------------------------------------|
| `DATA_INGESTION_DB_HOST`        | `localhost` | Postgres host for data ingestion fetchers                |
| `DATA_INGESTION_DB_PORT`        | `5432`      | Postgres port for data ingestion fetchers                |
| `DATA_INGESTION_DB_USER`        | `postgres`  | Postgres user for fetchers (uses `data_ingestion_user`)  |
| `DATA_INGESTION_DB_PASSWORD`    | `postgres`  | Postgres password for data ingestion fetchers            |
| `DATA_INGESTION_DB_DATABASE`    | `postgres`  | Postgres database name for data ingestion fetchers       |

#### dbt Execution Configuration

| Variable           | Default     | Description                                        |
|--------------------|-------------|----------------------------------------------------|
| `DBT_DB_HOST`      | `localhost` | Postgres host for dbt models                       |
| `DBT_DB_PORT`      | `5432`      | Postgres port for dbt models                       |
| `DBT_DB_USER`      | `postgres`  | Postgres user for dbt (uses `dbt_user`)            |
| `DBT_DB_PASSWORD`  | `postgres`  | Postgres password for dbt models                   |
| `DBT_DB_DATABASE`  | `postgres`  | Postgres database name for dbt models              |
| `DBT_PROJECT_DIR`  | `/dbt`      | Path to dbt project directory (Docker only)        |
| `DBT_PROFILES_DIR` | `/dbt`      | Path to dbt profiles directory (Docker only)       |
| `DBT_TARGET`       | `local`     | dbt target environment (local/dev/prod)            |

### 4. Usage

#### Starting the Service

```shell
# Start Dagster service (requires postgres and flyway-init to be running)
docker compose up --build dagster
```

Access the Dagster UI at http://localhost:3000

#### Manual Pipeline Execution

Three pre-defined jobs are available:

- **full_pipeline**: Executes all assets (data ingestion fetchers + dbt models) in dependency order
- **data_ingestion_only**: Executes only data ingestion fetcher assets (continents → countries → airports)
- **dbt_only**: Executes only dbt model assets (bronze → silver → gold transformations)

**To execute a job:**

1. Navigate to "Assets" in the sidebar
2. Click "Materialize all" to execute the full pipeline, or select specific asset groups
3. Monitor execution in real-time with live logs and status updates
4. View run history in the "Runs" tab

**To re-execute failed runs:**

1. Navigate to the failed run in the "Runs" tab
2. Click "Re-execute from failure" to resume from the failed asset (skips successful upstream dependencies)
3. Or click "Re-execute" to start the full run from scratch

### 5. Architecture

The package follows a modular, testable design with clear separation of concerns:

- `config.py` — Pydantic settings classes for database connections (`DbSettings`, `DagsterSettings`,
  `DataIngestionSettings`, `DbtSettings`), all environment-driven
- `resources.py` — Dagster `ConfigurableResource` for SQLAlchemy database engines with connection pooling (pool_size=5,
  max_overflow=10, pool_pre_ping=True, pool_recycle=3600)
- `assets/data_ingestion.py` — Dagster assets wrapping `data_ingestion` fetcher scripts (continents, countries,
  airports). Each asset executes a fetcher via subprocess with `data_ingestion_user` credentials. Sequential
  dependencies: continents → countries → airports
- `assets/dbt.py` — Dagster-dbt integration using `dagster-dbt` package. Automatically discovers dbt models from
  `dbt/` manifest, creates one Dagster asset per model, and respects dbt's ref()/source() dependencies. Supports
  incremental models (both TRUNCATE and merge strategies) without modification
- `jobs.py` — Job definitions grouping assets for execution (`full_pipeline`, `data_ingestion_only`, `dbt_only`)
- `definitions.py` — Dagster `Definitions` object wiring together assets, jobs, and resources. Entry point for Dagster
  (discovered via `workspace.yaml`)
- `workspace.yaml` — Code location configuration for Dagster webserver. Points to `dagster_orchestration` package at
  `/app`
- `dagster.yaml` — Storage and launcher configuration for Dagster daemon. Postgres-backed metadata storage in `dagster`
  schema. Telemetry disabled

### 6. Asset Lineage

Dagster visualizes the full data flow from bronze → silver → gold layers:

- **Data Ingestion Assets**: `fetch_continents` → `fetch_countries` → `fetch_airports`
- **dbt Assets**: Automatically discovered from dbt manifest, respecting `ref()` and `source()` dependencies
- **Asset Groups**: Assets are grouped by layer (`data_ingestion`, `slvr_l1`, `slvr_l2`, `gold`) for selective
  execution

Navigate to "Assets" → "View lineage graph" to visualize dependencies.

### 7. Development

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

### 8. Running Locally

```shell
# Run Dagster webserver and daemon locally (requires postgres and flyway-init)
uv run dagster dev
```

The `dagster dev` command starts both the webserver and daemon in a single process, suitable for development and local
deployment. For production, separate the webserver and daemon into different containers.

### 9. Adding Assets

#### Adding a Data Ingestion Asset

1. Add a new fetcher script in `../data_ingestion/src/data_ingestion/fetchers/` (see
   `../data_ingestion/AGENTS.md`)
2. Add a new asset function in `assets/data_ingestion.py` (copy `fetch_continents_asset` as template: subprocess
   execution with `DataIngestionSettings.env_dict()`)
3. Add `deps=[...]` for sequential dependencies if needed
4. Add unit tests in `tests/unit/test_data_ingestion_assets.py` (mock subprocess, verify error handling)

#### Adding a Dagster Job

Add a new job definition in `jobs.py`:

```python
new_job = define_asset_job(
    name="new_job",
    description="Job description",
    selection=AssetSelection.groups("group_name"),
)
```

Register in `definitions.py` under the `jobs` list.

### 10. Future Enhancements

- **Scheduled Runs**: Add Dagster schedules for automatic daily/weekly pipeline execution (cron-based triggers)
- **Sensors**: Monitor bronze layer for new data and trigger dbt transformations automatically (event-driven execution)
- **Partitioned Assets**: Support date-based partitioning for incremental data loads (backfilling historical data)
- **Asset Checks**: Add data quality checks that run after asset materialization (row counts, null checks, constraint
  validation)

See `dagster_orchestration/AGENTS.md` for implementation details and coding standards.
