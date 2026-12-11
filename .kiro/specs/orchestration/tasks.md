# Implementation Plan: Dagster Orchestration Service

## Overview

This implementation plan adds a Dagster-based orchestration service to the semantic-mcp-playground repository. The
orchestration service replaces automatic pipeline execution with manual, UI-driven triggering while maintaining the
existing medallion architecture (bronze → silver → gold layers).

**Key deliverables**:

- New `dagster_orchestration/` Python sub-project with Dagster assets for data ingestion and dbt models
- Flyway migration creating `dagster` schema and `dagster_user` role
- Updated docker-compose.yaml with Dagster service, modified dbt-docs, and removed auto-run services
- Repository documentation updates (AGENTS.md, README.md, CHANGELOG.md, VERSION)

**Implementation approach**:

1. Create database schema and role (Flyway migration)
2. Scaffold Dagster sub-project with dependencies and tooling
3. Implement configuration, resources, assets, and jobs
4. Integrate with docker-compose and update documentation
5. Test end-to-end pipeline execution via Dagster UI

## Tasks

## 1. Flyway Database Schema Migration

_Requirements: 2.2, 2.3, 2.4, 2.6_

- [x] 1.1 Create `flyway/init/V20__Create_dagster_schema.sql` migration file
    - Create `dagster` schema
    - Create `dagster_user` role with password
    - Grant USAGE and CREATE on `dagster` schema to `dagster_user`
    - Grant ALL PRIVILEGES on tables and sequences in `dagster` schema
    - Set default privileges for future tables and sequences
    - Add comments documenting schema and role purpose
    - _Requirements: 2.2, 2.3, 2.4, 2.6_

- [x] 1.2 Test Flyway migration locally
    - Start postgres service: `docker compose up postgres`
    - Run flyway-init: `docker compose up flyway-init`
    - Verify `dagster` schema exists in database
    - Verify `dagster_user` role exists with correct permissions
    - _Requirements: 2.2, 2.6_

## 2. Dagster Sub-Project Scaffolding

_Requirements: 1.1, 1.2, 1.3_

- [x] 2.1 Create `dagster_orchestration/` directory structure
    - Create `dagster_orchestration/` at repository root
    - Create `dagster_orchestration/src/dagster_orchestration/` package directory
    - Create `dagster_orchestration/tests/unit/` test directory
    - Create `dagster_orchestration/docs/img/` for badges
    - Create `dagster_orchestration/reports/` for test reports
    - _Requirements: 1.1, 1.2_

- [x] 2.2 Create `dagster_orchestration/.python-version` file
    - Set Python version to `3.14.6`
    - _Requirements: 1.2_

- [x] 2.3 Create `dagster_orchestration/pyproject.toml` with dependencies
    - Set project name: `dagster_orchestration`
    - Set version: `0.1.0`
    - Add core dependencies: `dagster`, `dagster-webserver`, `dagster-postgres`, `dagster-dbt`
    - Add database dependencies: `sqlalchemy>=2.0.36`, `psycopg[binary]>=3.2.3`
    - Add config dependencies: `pydantic>=2.9.2`, `pydantic-settings>=2.6.1`
    - Add utils: `common-py[utils, logger]`, `tenacity>=9.0.0`
    - Add dev dependencies: `ruff>=0.14.6`, `ty>=0.0.56`, `taskipy>=1.12.2`, `pytest>=8.0.0`, `pytest-cov>=4.1.0`,
      `pre-commit>=3.6.0`, `detect-secrets>=1.4.0`, `anybadge>=1.14.0`
    - Configure ruff linting (line length 120, select ALL, standard ignores)
    - Configure taskipy tasks (unit, coverage, check-lint, lint, check-format, format, check-types, badge, tests)
    - Add `[tool.uv.sources]` for `common-py` git dependency
    - _Requirements: 1.2, 1.3_

- [x] 2.4 Create `dagster_orchestration/.coveragerc` file
    - Configure coverage reports for `src/dagster_orchestration/`
    - Set omit patterns for tests
    - _Requirements: 1.2_

- [x] 2.5 Create `dagster_orchestration/.pre-commit-config.yaml`
    - Add ruff hook for linting and formatting
    - Add detect-secrets hook
    - Add conventional-pre-commit hook
    - _Requirements: 1.2_

- [x] 2.6 Create `dagster_orchestration/.secrets.baseline.json`
    - Run `detect-secrets scan --baseline .secrets.baseline.json`
    - _Requirements: 1.2_

- [x] 2.7 Initialize uv lock file
    - Run `uv sync` from `dagster_orchestration/` directory
    - Verify `uv.lock` created
    - _Requirements: 1.2, 1.3_

## 3. Dagster Configuration Module

_Requirements: 1.7, 2.1, 2.5_

- [x] 3.1 Create `dagster_orchestration/src/dagster_orchestration/__init__.py`
    - Empty file for package initialization
    - _Requirements: 1.1_

- [x] 3.2 Create `dagster_orchestration/src/dagster_orchestration/config.py`
    - Define `DbSettings` class with `DB_*` env vars
    - Define `DagsterSettings` class with `DAGSTER_*` env vars
    - Define `DataIngestionSettings` class with `DATA_INGESTION_*` env vars
    - Define `DbtSettings` class with `DBT_*` env vars
    - Add connection string builder methods
    - Add Google-style docstrings
    - _Requirements: 1.7, 2.1, 2.5_

- [x] 3.3 Create `dagster_orchestration/tests/unit/test_config.py`
    - Test `DbSettings` parses environment variables correctly
    - Test `DagsterSettings` parses environment variables correctly
    - Test `DataIngestionSettings` parses environment variables correctly
    - Test `DbtSettings` parses environment variables correctly
    - Test connection string builders produce valid URLs
    - Test default values match docker-compose expectations
    - _Requirements: 1.7_

## 4. Dagster Resources Module

_Requirements: 1.7, 2.5_

- [x] 4.1 Create `dagster_orchestration/src/dagster_orchestration/resources.py`
    - Define `DatabaseResource` class extending `ConfigurableResource`
    - Add `create_engine()` method with connection pooling
    - Configure pool_size=5, max_overflow=10, pool_pre_ping=True, pool_recycle=3600
    - Add Google-style docstrings
    - _Requirements: 1.7, 2.5_

- [x] 4.2 Create `dagster_orchestration/tests/unit/test_resources.py`
    - Test `DatabaseResource.create_engine()` creates engine with correct config
    - Test connection pooling parameters set correctly
    - _Requirements: 1.7_

## 5. Data Ingestion Assets

_Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7_

- [x] 5.1 Create `dagster_orchestration/src/dagster_orchestration/assets/__init__.py`
    - Empty file for assets package initialization
    - _Requirements: 1.1_

- [x] 5.2 Create `dagster_orchestration/src/dagster_orchestration/assets/data_ingestion.py`
    - Import Dagster asset decorators and types
    - Define `fetch_continents_asset` function
        - Set asset name, description, group_name="data_ingestion"
        - Execute `python -m data_ingestion.fetchers.fetch_continents` via subprocess
        - Inject `DATA_INGESTION_DB_*` environment variables
        - Capture stdout/stderr, log to Dagster context
        - Raise RuntimeError on non-zero exit code
    - Define `fetch_countries_asset` function with same pattern
        - Add `deps=["fetch_continents"]` for sequential dependency
    - Define `fetch_airports_asset` function with same pattern
        - Add `deps=["fetch_countries"]` for sequential dependency
    - Add Google-style docstrings for each asset
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.7_

- [x] 5.3 Create `dagster_orchestration/tests/unit/test_data_ingestion_assets.py`
    - Test `fetch_continents_asset` calls subprocess with correct arguments
    - Test environment variable injection for `data_ingestion_user` role
    - Test RuntimeError raised on subprocess failure
    - Test stdout/stderr captured and logged
    - Mock subprocess.run for unit testing
    - _Requirements: 3.4, 3.5_

## 6. dbt Assets

_Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8_

- [x] 6.1 Create `dagster_orchestration/src/dagster_orchestration/assets/dbt.py`
    - Import `dagster-dbt` classes: `DbtCliResource`, `dbt_assets`, `DbtProject`
    - Create `DbtProject` instance pointing to `/dbt` directory
    - Call `dbt_project.prepare_if_dev()` to parse manifest
    - Define `dbt_project_assets` function with `@dbt_assets` decorator
        - Pass `manifest=dbt_project.manifest_path`
        - Set `name="dbt_models"`, `group_name="dbt"`
        - Execute `dbt.cli(["build"])` and yield from stream
    - Add Google-style docstring documenting incremental model support
    - _Requirements: 4.1, 4.2, 4.4, 4.5, 4.6_

- [x] 6.2 Create `dagster_orchestration/tests/unit/test_dbt_assets.py`
    - Test `DbtProject` initialized with correct project_dir
    - Test `dbt_project_assets` calls `dbt.cli(["build"])`
    - Mock `DbtCliResource` for unit testing
    - _Requirements: 4.1, 4.5_

## 7. Job Definitions

_Requirements: 7.1, 7.2, 7.5_

- [x] 7.1 Create `dagster_orchestration/src/dagster_orchestration/jobs.py`
    - Import `define_asset_job`, `AssetSelection`
    - Define `full_pipeline` job
        - Use `AssetSelection.all()`
        - Add description: "Execute complete data pipeline: fetch data from Wikidata, then run dbt transformations"
    - Define `data_ingestion_only` job
        - Use `AssetSelection.groups("data_ingestion")`
        - Add description: "Execute data fetchers only (continents, countries, airports)"
    - Define `dbt_only` job
        - Use `AssetSelection.groups("dbt")`
        - Add description: "Execute dbt models only (assumes bronze data already loaded)"
    - _Requirements: 7.1, 7.2, 7.5_

- [x] 7.2 Create `dagster_orchestration/tests/unit/test_jobs.py`
    - Test `full_pipeline` selects all assets
    - Test `data_ingestion_only` selects data_ingestion group
    - Test `dbt_only` selects dbt group
    - _Requirements: 7.1, 7.5_

## 8. Definitions Module

_Requirements: 1.4, 1.5, 1.6, 2.1, 2.5, 3.7, 4.7_

- [x] 8.1 Create `dagster_orchestration/src/dagster_orchestration/definitions.py`
    - Import `Definitions`, `load_assets_from_modules`
    - Import config classes, resources, jobs
    - Load settings from environment (DbSettings, DagsterSettings, etc.)
    - Create `data_ingestion_db_resource` with DataIngestionSettings
    - Create `dbt_resource` with DbtSettings
    - Load all assets from `assets` module
    - Create `Definitions` object with assets, jobs, and resources
    - Export `defs` for Dagster to discover
    - _Requirements: 1.4, 2.1, 2.5, 3.7, 4.7_

- [x] 8.2 Create `dagster_orchestration/tests/unit/test_definitions.py`
    - Test `Definitions` object created with correct assets
    - Test resources registered correctly
    - Test jobs registered correctly
    - _Requirements: 1.4_

## 9. Dagster Workspace Configuration

_Requirements: 1.4, 2.1_

- [x] 9.1 Create `dagster_orchestration/workspace.yaml`
    - Define code location loading from `dagster_orchestration` package
    - Set working_directory to `/app`
    - _Requirements: 1.4_

- [x] 9.2 Create `dagster_orchestration/dagster.yaml`
    - Configure Postgres storage with environment variable references
    - Set run_launcher to DefaultRunLauncher
    - Set run_coordinator to DefaultRunCoordinator
    - Configure compute_logs to LocalComputeLogManager at `/app/logs`
    - Disable telemetry
    - _Requirements: 2.1_

## 10. Dagster Dockerfile

_Requirements: 1.2, 1.4, 1.5_

- [x] 10.1 Create `dagster_orchestration/Dockerfile`
    - Use `ghcr.io/astral-sh/uv:python3.14-bookworm-slim` as builder base
    - Copy `pyproject.toml` and `uv.lock` in builder stage
    - Run `uv sync --frozen --no-dev`
    - Copy source code
    - Use same base image for runtime stage
    - Create `app` user and group
    - Copy `.venv` from builder stage as `app` user
    - Copy source code as `app` user
    - Set USER to `app`
    - Set PATH to include `.venv/bin`
    - Set DAGSTER_HOME to `/app`
    - Expose port 3000
    - Set CMD to `["dagster", "dev", "-h", "0.0.0.0", "-p", "3000"]`
    - _Requirements: 1.2, 1.4_

- [x] 10.2 Create `dagster_orchestration/.dockerignore`
    - Ignore `.venv`, `__pycache__`, `.pytest_cache`, `.ruff_cache`, `reports/`, `logs/`
    - _Requirements: 1.2_

## 11. Docker Compose Integration

_Requirements: 1.4, 1.5, 1.6, 1.7, 5.3, 5.4, 5.5, 5.6, 5.7, 5.8, 6.1, 6.2, 6.3, 6.4_

- [x] 11.1 Update `docker-compose.yaml` to add `dagster` service
    - Set build context to `./dagster`
    - Set container_name to `dagster_container`
    - Expose port `3000:3000`
    - Add `DAGSTER_POSTGRES_*` environment variables
    - Add `DATA_INGESTION_DB_*` environment variables
    - Add `DBT_*` environment variables
    - Mount `./dbt:/dbt:ro` volume
    - Mount `./data_ingestion:/data_ingestion:ro` volume
    - Set depends_on `flyway-init` with `condition: service_completed_successfully`
    - _Requirements: 1.4, 1.5, 1.6, 1.7, 5.3_

- [x] 11.2 Update `docker-compose.yaml` to modify `dbt-docs` service
    - Remove dependency on `dbt` service
    - Change depends_on to `flyway-init` only
    - Keep existing command: `dbt docs generate && dbt docs serve`
    - _Requirements: 6.1, 6.2, 6.3, 6.4_

- [x] 11.3 Update `docker-compose.yaml` to remove `data-ingestion` service
    - Delete entire `data-ingestion` service block
    - _Requirements: 5.5_

- [x] 11.4 Update `docker-compose.yaml` to remove `dbt` service
    - Delete entire `dbt` service block
    - _Requirements: 5.6_

- [x] 11.5 Verify `semantic_layer_server` service unchanged
    - Ensure depends_on is still `flyway-init` only (not `dbt`)
    - _Requirements: 5.4_

## 12. Dagster Documentation

_Requirements: 1.2, 9.1, 9.2_

- [x] 12.1 Create `dagster_orchestration/AGENTS.md`
    - Add purpose section describing orchestration service
    - Document architecture: config, resources, assets, jobs, definitions
    - List standards and conventions (Python 3.14.6, uv, ruff, ty, pytest, taskipy)
    - Document Docker image structure
    - Add section on adding new assets
    - _Requirements: 1.2, 9.1_

- [x] 12.2 Create `dagster_orchestration/README.md`
    - Add features section: manual execution, run history, error diagnostics, retry, lineage
    - Add architecture section: assets, jobs, resources, storage
    - Add usage section: starting service, manual execution, re-executing failures
    - Add development section: setup, running locally
    - Add future enhancements section: schedules, sensors, partitions
    - _Requirements: 1.2, 9.2_

## 13. Repository Documentation Updates

_Requirements: 10.1, 10.2, 10.3, 10.4, 10.5_

- [x] 13.1 Update repository root `AGENTS.md`
    - Update service topology section with new startup sequence
    - Add `dagster_orchestration/` to sub-project list
    - Document removal of `data-ingestion` and `dbt` services
    - Update cross-cutting conventions if needed
    - _Requirements: 10.1, 10.2_

- [x] 13.2 Update repository root `README.md`
    - Add "Running the Stack" section with docker compose commands
    - Add "Manual Pipeline Execution" section with Dagster UI instructions
    - Document service URLs: Dagster UI (3000), dbt Docs (8080), MCP (8000)
    - Add pipeline execution order documentation
    - _Requirements: 10.3_

- [x] 13.3 Update repository root `CHANGELOG.md`
    - Add new version entry with date
    - Document additions: Dagster service, metadata storage, dbt-docs service
    - Document changes: manual execution model, docker-compose modifications
    - Document removals: automatic pipeline execution, data-ingestion/dbt services
    - _Requirements: 10.4_

- [x] 13.4 Update repository root `VERSION` file
    - Increment version following semantic versioning (likely minor bump)
    - _Requirements: 10.5_

## 14. Testing and Validation

_Requirements: All_

- [x] 14.1 Run Dagster unit tests
    - Execute `uv run task tests` from `dagster_orchestration/` directory
    - Verify 80% coverage threshold met
    - Fix any failing tests
    - _Requirements: All (validation)_

- [x] 14.2 Run pre-commit hooks
    - Execute `uv run task install-hooks` from `dagster_orchestration/` directory
    - Run `pre-commit run --all-files`
    - Fix any linting/formatting issues
    - _Requirements: 1.2_

- [x] 14.3 Build Dagster Docker image
    - Execute `docker compose build dagster`
    - Verify image builds successfully
    - _Requirements: 1.2, 1.4_

- [x] 14.4 Test full docker-compose stack startup
    - Execute `docker compose up --build`
    - Verify all services start successfully
    - Verify postgres starts and passes healthcheck
    - Verify flyway-init completes successfully
    - Verify dagster starts and webserver is accessible
    - Verify dbt-docs starts and serves documentation
    - Verify semantic_layer_server starts
    - _Requirements: 5.1, 5.2, 5.3, 5.4_

- [x] 14.5 Verify Dagster UI accessibility
    - Open http://localhost:3000 in browser
    - Verify Dagster UI loads
    - Verify assets tab shows data ingestion and dbt assets
    - Verify asset dependency graph displays correctly
    - _Requirements: 1.6, 5.8_

- [x] 14.6 Test manual pipeline execution
    - Click "Materialize all" in Dagster UI
    - Verify `fetch_continents` asset executes and succeeds
    - Verify `fetch_countries` asset executes and succeeds
    - Verify `fetch_airports` asset executes and succeeds
    - Verify dbt models execute and succeed
    - Verify run completes with success status
    - _Requirements: 7.1, 7.2, 7.3, 7.4_

- [x] 14.7 Verify bronze layer population
    - Connect to postgres: `psql -h localhost -p 5432 -U postgres`
    - Query `brnz.continent_raw` table and verify data present
    - Query `brnz.country_raw` table and verify data present
    - Query `brnz.airport_raw` table and verify data present
    - _Requirements: 3.4, 3.5_

- [x] 14.8 Verify silver and gold layer population
    - Query `slvr_l1.continent` table and verify data present
    - Query `slvr_l1.country` table and verify data present
    - Query `slvr_l1.airport` table and verify data present
    - Query `slvr_l2.continent` table and verify data present
    - Query `slvr_l2.country` table and verify data present
    - Query `slvr_l2.airport` table and verify data present
    - Query `gold.*` tables/views and verify data present
    - _Requirements: 4.5, 4.6_

- [x] 14.9 Test error handling and retry
    - Simulate failure (e.g., disconnect network during fetch_countries)
    - Verify failed asset marked as failed in UI
    - Verify error message displayed in UI
    - Verify downstream assets skipped
    - Click "Re-execute from failure"
    - Verify only failed asset and downstream execute
    - Verify run succeeds after retry
    - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5_

- [x] 14.10 Verify run history persistence
    - Execute multiple pipeline runs
    - Navigate to Runs tab in Dagster UI
    - Verify all runs listed with timestamps and status
    - Query `dagster.runs` table and verify metadata stored
    - Restart dagster container and verify run history persists
    - _Requirements: 2.1, 8.5_

- [x] 14.11 Verify dbt docs accessibility
    - Open http://localhost:8080 in browser
    - Verify dbt documentation loads
    - Verify model lineage graph displays
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6_

- [x] 14.12 Verify semantic layer server unchanged
    - Open http://localhost:8000 in browser
    - Verify MCP server responds
    - Execute test query against gold schema
    - Verify query succeeds
    - _Requirements: 5.4_

## 15. Checkpoint: Pre-Merge Validation

- [x] 15.1 Run version-check workflow locally
    - Verify `VERSION` file incremented
    - _Requirements: 10.5_

- [x] 15.2 Run data-ingestion tests (unchanged)
    - Execute `uv run task tests` from `data_ingestion/` directory
    - Verify tests still pass
    - _Requirements: 5.5 (validation that removal doesn't break sub-project)_

- [x] 15.3 Run semantic-layer-server tests (unchanged)
    - Execute `uv run task tests` from `semantic_layer_server/` directory
    - Verify tests still pass
    - _Requirements: 5.4 (validation that changes don't break sub-project)_

- [x] 15.4 Review PR checklist from `.github/pull_request_template.md`
    - Tests added: ✓ (dagster unit tests)
    - VERSION incremented: ✓
    - CHANGELOG.md updated: ✓
    - _Requirements: 10.4, 10.5_

## Notes

- **Database roles**: The Dagster service uses three different database roles depending on the operation: `dagster_user`
  for metadata storage, `data_ingestion_user` for fetcher execution (via subprocess), and `dbt_user` for dbt model
  execution (via dagster-dbt)
- **Incremental models**: dbt's merge-based incremental strategy for slvr_l2 entities works without modification through
  Dagster's dbt integration
- **Mount strategy**: The Dagster container mounts `dbt/` and `data_ingestion/` as read-only volumes to execute their
  respective tools without duplicating code
- **Future work**: Scheduled runs, sensors, and partitioned assets can be added incrementally without structural
  refactoring

## Task Dependency Graph

```json
{
  "waves": [
    {
      "id": 0,
      "tasks": [
        "1.1",
        "2.1",
        "2.2"
      ]
    },
    {
      "id": 1,
      "tasks": [
        "1.2",
        "2.3",
        "2.4",
        "2.5",
        "2.6"
      ]
    },
    {
      "id": 2,
      "tasks": [
        "2.7",
        "3.1"
      ]
    },
    {
      "id": 3,
      "tasks": [
        "3.2",
        "5.1"
      ]
    },
    {
      "id": 4,
      "tasks": [
        "3.3",
        "4.1",
        "5.2"
      ]
    },
    {
      "id": 5,
      "tasks": [
        "4.2",
        "5.3",
        "6.1"
      ]
    },
    {
      "id": 6,
      "tasks": [
        "6.2",
        "7.1"
      ]
    },
    {
      "id": 7,
      "tasks": [
        "7.2",
        "8.1"
      ]
    },
    {
      "id": 8,
      "tasks": [
        "8.2",
        "9.1",
        "9.2",
        "10.1"
      ]
    },
    {
      "id": 9,
      "tasks": [
        "10.2",
        "11.1",
        "11.2",
        "11.3",
        "11.4",
        "11.5"
      ]
    },
    {
      "id": 10,
      "tasks": [
        "12.1",
        "12.2"
      ]
    },
    {
      "id": 11,
      "tasks": [
        "13.1",
        "13.2",
        "13.3",
        "13.4"
      ]
    },
    {
      "id": 12,
      "tasks": [
        "14.1",
        "14.2",
        "14.3"
      ]
    },
    {
      "id": 13,
      "tasks": [
        "14.4"
      ]
    },
    {
      "id": 14,
      "tasks": [
        "14.5",
        "14.6"
      ]
    },
    {
      "id": 15,
      "tasks": [
        "14.7",
        "14.8"
      ]
    },
    {
      "id": 16,
      "tasks": [
        "14.9",
        "14.10",
        "14.11",
        "14.12"
      ]
    },
    {
      "id": 17,
      "tasks": [
        "15.1",
        "15.2",
        "15.3",
        "15.4"
      ]
    }
  ]
}
```
