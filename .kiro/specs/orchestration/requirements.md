# Requirements Document

## Introduction

This document specifies the requirements for integrating Dagster as an orchestration service into the
semantic-mcp-playground project. Currently, the project uses Docker Compose to run data ingestion scripts and dbt
transformations as one-time batch services that execute automatically on startup. This approach has limitations: it
re-runs the entire pipeline every time `docker compose up` is executed, even when data already exists in the database,
and provides no visibility into execution status, lineage, or failure recovery.

The Dagster integration will replace the automatic execution model with a manual, user-triggered workflow. Users will
start the Docker Compose stack to initialize all services, including Dagster's web UI, but no data ingestion or
transformation will occur until the user explicitly materializes assets through the Dagster interface. This provides
control over when pipelines run, visibility into asset dependencies (bronze → silver → gold), and observability through
logs and execution history.

The implementation will wrap existing data ingestion Python scripts and dbt models as Dagster assets, preserving the
current code and database schema while adding orchestration capabilities. The Dagster service will run as a single
Docker container alongside the existing Postgres, Flyway, and semantic layer server services.

## Glossary

- **Dagster**: An open-source data orchestrator for building, scheduling, and monitoring data pipelines using a
  software-defined asset model.
- **Asset**: In Dagster, a versioned unit of data (e.g., a database table, file, or model) that is produced by a
  computation and tracked through its lineage.
- **Materialization**: The act of computing and persisting an asset by running its associated code or transformation
  logic.
- **Bronze Layer**: The raw data layer in the medallion architecture, populated by data ingestion scripts fetching data
  from external sources (currently Wikidata via SPARQL).
- **Silver Layer**: The intermediate transformation layer consisting of `slvr_l1` (flattened, type-cast data) and
  `slvr_l2` (deduplicated, normalized entities) schemas.
- **Gold Layer**: The final dimensional model layer exposed to downstream consumers like the semantic layer MCP server.
- **dbt**: Data build tool, used to transform bronze data into silver and gold layers through SQL models.
- **Docker Compose Stack**: The local development environment defined in `docker-compose.yaml`, orchestrating Postgres,
  Flyway migrations, data ingestion, dbt, and the semantic layer server.
- **Data Ingestion Scripts**: Python scripts in the `data_ingestion/` package that fetch reference data from external
  sources and load it into the bronze schema tables.
- **Flyway**: Database migration tool that manages schema DDL for the bronze, silver, and gold layers.
- **Manual Triggering**: A workflow pattern where pipelines do not execute automatically on service startup but require
  explicit user action to run.

## Requirements

### Requirement 1: Dagster Service Integration

**User Story:**
As a developer, I want Dagster added to the Docker Compose stack so that I can orchestrate data pipelines through a
unified interface without leaving the local development environment.

#### Acceptance Criteria

1.1 THE system SHALL add a Dagster service to `docker-compose.yaml` that runs the Dagster web UI and daemon in a single
container.

1.2 WHEN the Dagster service starts, THE system SHALL depend on the successful completion of the `flyway-init` service
to ensure database schemas exist before Dagster attempts to connect.

1.3 THE Dagster service SHALL connect to the Postgres database using environment variables (`DB_HOST`, `DB_PORT`,
`DB_NAME`, `DB_USER`, `DB_PASSWORD`) consistent with other services in the stack.

1.4 THE Dagster web UI SHALL be accessible on a host-mapped port (e.g., `3000:3000`) once the service is healthy.

1.5 THE system SHALL build the Dagster service from a Dockerfile located in a new `dagster/` directory at the repository
root.

1.6 THE Dagster service SHALL remain running continuously (not exit after a single execution) to serve the web UI and
respond to user-triggered materializations.

### Requirement 2: Asset Definition for Data Ingestion

**User Story:**
As a developer, I want data ingestion scripts wrapped as Dagster assets so that I can manually trigger data loads and
track their execution status.

#### Acceptance Criteria

2.1 THE system SHALL define Dagster assets that wrap the existing data ingestion fetch scripts (`fetch_continents`,
`fetch_countries`, `fetch_airports`) from the `data_ingestion` package.

2.2 WHEN a data ingestion asset is materialized, THE system SHALL execute the corresponding fetch script and load data
into the bronze layer tables (`brnz.continent`, `brnz.country`, `brnz.airport`).

2.3 THE system SHALL use the `data_ingestion_user` database role (read-write access to `brnz` schema only) when
executing data ingestion assets, consistent with the existing role-based access control model.

2.4 THE data ingestion assets SHALL NOT execute automatically on Dagster service startup or on a schedule.

2.5 THE system SHALL preserve the existing `data_ingestion` Python code without modification, importing it as a library
dependency within the Dagster project.

### Requirement 3: Asset Definition for dbt Models

**User Story:**
As a developer, I want dbt models exposed as Dagster assets so that I can manually trigger transformations and visualize
dependencies between bronze, silver, and gold layers.

#### Acceptance Criteria

3.1 THE system SHALL integrate the existing dbt project located at `dbt/` into Dagster using Dagster's dbt integration
library.

3.2 THE system SHALL automatically discover dbt models and expose each as a Dagster asset with a name derived from the
dbt model name (e.g., `dbt_model_slvr_l1_continent`).

3.3 THE system SHALL infer asset dependencies from dbt model dependencies such that upstream models must materialize
successfully before downstream models can run.

3.4 WHEN a dbt asset is materialized, THE system SHALL execute the corresponding `dbt run` command for that model
against the Postgres database.

3.5 THE system SHALL use the `dbt_user` database role (read-only access to `brnz`, read-write access to `slvr_l1`,
`slvr_l2`, `gold`) when executing dbt assets, consistent with the existing role-based access control model.

3.6 THE dbt assets SHALL NOT execute automatically on Dagster service startup or on a schedule.

### Requirement 4: Manual Execution Workflow

**User Story:**
As a user, I want to start the Docker Compose stack without automatically running data pipelines so that I can control
when data loads occur and avoid redundant execution when data already exists.

#### Acceptance Criteria

4.1 WHEN the user runs `docker compose up --build`, THE system SHALL start all services (Postgres, Flyway, Dagster,
semantic layer server) without executing data ingestion scripts or dbt models.

4.2 THE system SHALL remove or disable the standalone `data-ingestion` and `dbt` service definitions from
`docker-compose.yaml` to prevent automatic execution on startup.

4.3 THE Dagster web UI SHALL display all defined assets (data ingestion and dbt models) in an unmaterialized state on
first startup.

4.4 THE user SHALL trigger asset materialization manually through the Dagster web UI by selecting one or more assets and
clicking a "Materialize" or equivalent action button.

4.5 WHEN the user materializes an asset with upstream dependencies, THE system SHALL automatically materialize upstream
assets first if they are not already up-to-date.

### Requirement 5: Asset Dependency and Lineage

**User Story:**
As a developer, I want Dagster to understand and enforce dependencies between ingestion scripts and dbt models so that
transformations only run after their source data is available.

#### Acceptance Criteria

5.1 THE system SHALL define dependencies such that dbt assets reading from bronze tables depend on the corresponding
data ingestion assets (e.g., `dbt_model_slvr_l1_continent` depends on `bronze_continent`).

5.2 THE system SHALL define dependencies such that dbt models in silver layers depend on models in bronze or prior
silver layers according to the dbt project's model DAG.

5.3 THE system SHALL define dependencies such that dbt models in the gold layer depend on models in the `slvr_l2` layer.

5.4 THE Dagster web UI SHALL display a visual asset graph showing all dependencies between data ingestion assets, silver
layer assets, and gold layer assets.

5.5 WHEN a user attempts to materialize a downstream asset, THE system SHALL prevent execution if upstream dependencies
have not been successfully materialized.

### Requirement 6: Database Connection and Role Configuration

**User Story:**
As a developer, I want Dagster to use the least-privilege database roles established by Flyway migrations so that the
orchestration layer respects the existing security model.

#### Acceptance Criteria

6.1 THE system SHALL configure data ingestion assets to connect to Postgres as the `data_ingestion_user` role with
read-write access to the `brnz` schema only.

6.2 THE system SHALL configure dbt assets to connect to Postgres as the `dbt_user` role with read-only access to `brnz`
and read-write access to `slvr_l1`, `slvr_l2`, and `gold` schemas.

6.3 THE system SHALL pass database connection parameters (`DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`) to
Dagster via environment variables in `docker-compose.yaml`.

6.4 THE system SHALL allow overriding the database user and password for Dagster via environment variables to support
administrative or debugging workflows.

### Requirement 7: Observability and Logging

**User Story:**
As a user, I want to see execution logs and status for each asset materialization so that I can debug failures and
understand what transformations have run.

#### Acceptance Criteria

7.1 THE Dagster web UI SHALL display the execution status (not started, in progress, succeeded, failed) for each asset.

7.2 WHEN an asset materialization completes, THE system SHALL capture and display stdout and stderr logs from the
ingestion script or dbt command in the Dagster UI.

7.3 WHEN an asset materialization fails, THE system SHALL display the error message and stack trace in the Dagster UI.

7.4 THE Dagster UI SHALL provide a historical view of past materializations, including timestamps, duration, and
success/failure status.

7.5 THE system SHALL persist execution history in Dagster's internal storage (e.g., SQLite or Postgres metadata
database) so that history survives service restarts.

### Requirement 8: Documentation and Developer Guidance

**User Story:**
As a developer, I want updated documentation that explains how to use Dagster within the project so that I can onboard
new contributors and understand the orchestration workflow.

#### Acceptance Criteria

8.1 THE system SHALL update the repository-root `AGENTS.md` to document the addition of the Dagster service, including
its purpose, startup order, and manual execution model.

8.2 THE system SHALL create a `dagster/AGENTS.md` file that explains the Dagster project structure, how to define new
assets, and how to trigger materializations locally.

8.3 THE system SHALL update `docker-compose.yaml` with inline comments explaining the Dagster service configuration and
its dependencies.

8.4 THE system SHALL update the repository-root `README.md` to include instructions for accessing the Dagster web UI and
manually running pipelines.

8.5 THE system SHALL update `CHANGELOG.md` following the Keep a Changelog format to document the addition of Dagster
orchestration in the next release version.
