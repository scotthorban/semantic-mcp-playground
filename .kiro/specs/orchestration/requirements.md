# Requirements Document

## Introduction

This document specifies the requirements for adding a Dagster-based orchestration service to the semantic-mcp-playground repository. The orchestration service will manage the execution of data ingestion scripts and dbt transformations, providing a web UI for manual pipeline execution while maintaining the existing medallion architecture (bronze → silver → gold layers).

Currently, the repository runs data ingestion and dbt transformations sequentially via docker-compose service dependencies. This approach lacks visibility, manual control, retry capabilities, and pipeline observability. The Dagster service will provide an orchestration layer that allows users to manually trigger and monitor pipeline runs through a web interface while preserving the ability to initialize the entire stack with a single `docker compose up --build` command.

### Context

The existing repository structure includes:
- `flyway/` — schema migrations creating `brnz`, `slvr_l1`, `slvr_l2`, and `gold` schemas
- `data_ingestion/` — Python package fetching reference data (continents, countries, airports) from Wikidata into bronze layer
- `dbt/` — dbt project transforming bronze → silver → gold layers
- `semantic_layer_server/` — FastMCP server for natural language queries against the gold layer
- Docker Compose orchestration with service dependencies ensuring proper startup order

## Glossary

- **Dagster**: Open-source data orchestration platform that manages pipeline execution, provides a web UI, and tracks run history
- **Asset**: Dagster's term for a data artifact (table, file, model output) produced by a pipeline step
- **Job**: A Dagster executable unit that defines which assets to materialize
- **Run**: A single execution of a Dagster job, tracked with metadata and logs
- **Sensor**: A Dagster component that polls for conditions and triggers jobs (not used in MVP)
- **Schedule**: A Dagster component that triggers jobs on a time-based schedule (not used in MVP)
- **Medallion Architecture**: Data pipeline pattern with bronze (raw), silver (cleaned/typed), and gold (dimensional model) layers
- **Data Fetcher**: Python scripts in `data_ingestion/src/data_ingestion/fetchers/` that retrieve data from external sources
- **dbt Model**: SQL transformation defined in `dbt/models/` that reads from one layer and writes to another
- **Dagster UI**: Web interface for viewing pipeline structure, triggering runs, and monitoring execution
- **dbt Docs**: Web interface for viewing dbt model documentation and lineage
- **Orchestration Service**: The Dagster-based service that coordinates execution of data fetchers and dbt models
- **Service Role**: Database role with specific schema-level permissions (e.g., `dbt_user`, `data_ingestion_user`)

## Requirements

### Requirement 1: Dagster Service Integration

**User Story:** As a data engineer, I want a Dagster service integrated into the docker-compose stack so that I can orchestrate data pipelines through a web UI.

#### Acceptance Criteria

1.1 THE orchestration service SHALL be implemented as a new Python sub-project under `dagster_orchestration/` at the repository root

1.2 THE `dagster_orchestration/` sub-project SHALL follow the same project structure as `data_ingestion/` and `semantic_layer_server/`, including:
  - `src/` folder for source code
  - `pyproject.toml` with uv package configuration
  - `AGENTS.md` file with AI assistant instructions
  - `README.md` file with human-oriented documentation
  - `.python-version` file specifying Python version
  - `Dockerfile` for containerization

1.3 THE `dagster_orchestration/pyproject.toml` SHALL include the same development tools as `data_ingestion/` and `semantic_layer_server/`: ruff, ty, taskipy, pytest, pytest-cov, and common-py

1.4 THE orchestration service SHALL be added to `docker-compose.yaml` as a new service named `dagster`

1.5 WHEN `docker compose up --build` is executed, THEN THE `dagster` service SHALL start after `flyway-init` completes successfully

1.6 THE `dagster` service SHALL expose the Dagster web UI on port 3000

1.7 THE `dagster` service SHALL connect to the `postgres` service using the same `DB_*` environment variables as other services

### Requirement 2: Dagster Metadata Storage

**User Story:** As a data engineer, I want Dagster's run history and metadata stored in Postgres so that pipeline execution history persists across container restarts.

#### Acceptance Criteria

2.1 THE orchestration service SHALL store Dagster run history, logs, and metadata in the `postgres` database

2.2 THE orchestration service SHALL use a dedicated schema named `dagster` for its metadata storage

2.3 THE `dagster` schema SHALL be created by a new Flyway migration in `flyway/init/`

2.4 THE Dagster metadata schema SHALL be created after the existing schemas (`brnz`, `slvr_l1`, `slvr_l2`, `gold`) in the migration sequence

2.5 THE orchestration service SHALL use a dedicated database role `dagster_user` with read-write access to the `dagster` schema

2.6 THE `dagster_user` role SHALL be created by Flyway migration alongside the `dagster` schema

### Requirement 3: Data Ingestion Orchestration

**User Story:** As a data engineer, I want Dagster to orchestrate the data ingestion fetchers so that I can manually trigger and monitor bronze layer population.

#### Acceptance Criteria

3.1 THE orchestration service SHALL define Dagster assets for each data fetcher: `fetch_continents`, `fetch_countries`, and `fetch_airports`

3.2 THE `fetch_countries` asset SHALL declare a dependency on the `fetch_continents` asset

3.3 THE `fetch_airports` asset SHALL declare a dependency on the `fetch_countries` asset

3.4 WHEN a data fetcher asset is materialized, THEN THE orchestration service SHALL execute the corresponding Python fetcher script from `data_ingestion/src/data_ingestion/fetchers/`

3.5 WHEN a data fetcher asset execution fails, THEN THE orchestration service SHALL mark the asset as failed and halt downstream asset execution

3.6 THE orchestration service SHALL allow failed data fetcher assets to be re-run from the Dagster UI

3.7 THE data fetcher assets SHALL use the `data_ingestion_user` database role when connecting to Postgres

### Requirement 4: dbt Model Orchestration

**User Story:** As a data engineer, I want Dagster to orchestrate dbt model execution so that I can manually trigger and monitor silver and gold layer transformations.

#### Acceptance Criteria

4.1 THE orchestration service SHALL leverage Dagster's built-in dbt integration to define assets for dbt models

4.2 THE orchestration service SHALL discover dbt models from the `dbt/` project directory

4.3 THE dbt assets SHALL declare dependencies on the data fetcher assets (`fetch_continents`, `fetch_countries`, `fetch_airports`)

4.4 THE orchestration service SHALL respect the dependency graph defined in the dbt project's `ref()` and `source()` functions

4.5 WHEN a dbt asset is materialized, THEN THE orchestration service SHALL execute the corresponding dbt model using `dbt run`

4.6 THE orchestration service SHALL support dbt's incremental model capabilities for models configured with `materialized='incremental'`

4.7 THE dbt assets SHALL use the `dbt_user` database role when connecting to Postgres

4.8 WHEN a dbt model execution fails, THEN THE orchestration service SHALL mark the asset as failed and halt downstream asset execution

### Requirement 5: Docker Compose Workflow Changes

**User Story:** As a developer, I want `docker compose up --build` to initialize services without automatically running data pipelines so that I can control pipeline execution through the Dagster UI.

#### Acceptance Criteria

5.1 WHEN `docker compose up --build` is executed, THEN THE `postgres` service SHALL start and pass health checks

5.2 WHEN the `postgres` service is healthy, THEN THE `flyway-init` service SHALL run all migrations including the new `dagster` schema migration

5.3 WHEN `flyway-init` completes successfully, THEN THE `dagster` service SHALL start

5.4 WHEN `flyway-init` completes successfully, THEN THE `semantic_layer_server` service SHALL start

5.5 THE `data-ingestion` service SHALL be removed from `docker-compose.yaml` or reconfigured to not run automatically on startup

5.6 THE `dbt` service SHALL be removed from `docker-compose.yaml` or reconfigured to not run automatically on startup

5.7 THE `docker-compose.yaml` file SHALL continue to define `DB_*` environment variables accessible to the `dagster` service

5.8 WHEN the Dagster web UI is accessed at `http://localhost:3000`, THEN THE user SHALL see the pipeline structure with data fetcher and dbt assets

### Requirement 6: dbt Documentation Service

**User Story:** As a data engineer, I want dbt docs available via a web service so that I can browse model documentation and lineage alongside the Dagster UI.

#### Acceptance Criteria

6.1 THE docker-compose stack SHALL include a new service named `dbt-docs`

6.2 THE `dbt-docs` service SHALL serve the dbt documentation web interface

6.3 THE `dbt-docs` service SHALL start after `flyway-init` completes successfully

6.4 THE `dbt-docs` service SHALL expose the dbt documentation on a port accessible from the host machine

6.5 WHEN the `dbt-docs` service starts, THEN it SHALL run `dbt docs generate` to create the documentation artifacts

6.6 WHEN the `dbt-docs` service starts, THEN it SHALL run `dbt docs serve` to host the documentation web interface

### Requirement 7: Manual Pipeline Execution

**User Story:** As a data engineer, I want to manually execute the complete data pipeline from the Dagster UI so that I can control when data ingestion and transformations occur.

#### Acceptance Criteria

7.1 THE orchestration service SHALL define a Dagster job named `full_pipeline` that includes all data fetcher and dbt assets

7.2 WHEN the `full_pipeline` job is triggered from the Dagster UI, THEN THE orchestration service SHALL execute assets in dependency order: continents → countries → airports → dbt models

7.3 WHEN a job is running, THEN THE Dagster UI SHALL display real-time status for each asset (queued, in progress, succeeded, failed)

7.4 WHEN a job completes, THEN THE Dagster UI SHALL display the total execution time and final status (success, failure, partial success)

7.5 THE Dagster UI SHALL allow users to trigger individual assets or asset subsets independently of the full pipeline job

### Requirement 8: Error Handling and Retries

**User Story:** As a data engineer, I want clear error reporting and retry capabilities so that I can diagnose and recover from pipeline failures.

#### Acceptance Criteria

8.1 WHEN an asset execution fails, THEN THE orchestration service SHALL capture the error message and stack trace

8.2 WHEN an asset execution fails, THEN THE Dagster UI SHALL display the error message and stack trace for that asset

8.3 WHEN an asset fails, THEN THE Dagster UI SHALL allow the user to retry that asset without re-running successful upstream assets

8.4 WHEN an asset is retried and succeeds, THEN THE orchestration service SHALL mark the asset as succeeded and allow downstream assets to execute

8.5 THE orchestration service SHALL log all asset execution attempts, including timestamps, duration, and status

### Requirement 9: Future Scheduling Support

**User Story:** As a data engineer, I want the orchestration service designed to support scheduled pipeline runs in the future so that the system can grow from manual to automated execution.

#### Acceptance Criteria

9.1 THE `dagster_orchestration/` sub-project structure SHALL support adding Dagster schedules and sensors without requiring significant refactoring

9.2 THE `dagster_orchestration/README.md` file SHALL document how to add schedules for automatic pipeline execution

9.3 THE orchestration service configuration SHALL not prevent or inhibit the addition of schedules in future development

### Requirement 10: Repository-Level Documentation Updates

**User Story:** As a developer, I want repository documentation updated to reflect the new orchestration architecture so that the project remains maintainable.

#### Acceptance Criteria

10.1 THE repository root `AGENTS.md` file SHALL be updated to document the `dagster_orchestration/` sub-project and its role in the service topology

10.2 THE repository root `AGENTS.md` file SHALL document the new startup sequence with Dagster replacing direct data-ingestion and dbt service execution

10.3 THE repository root `README.md` file SHALL be updated with instructions for accessing the Dagster UI and manually triggering pipeline runs

10.4 THE repository root `CHANGELOG.md` file SHALL be updated with an entry describing the addition of Dagster orchestration

10.5 THE repository root `VERSION` file SHALL be incremented following semantic versioning conventions
