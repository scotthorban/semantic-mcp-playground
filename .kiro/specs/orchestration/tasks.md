# Implementation Plan: Dagster Orchestration Integration

## Overview

This implementation plan adds Dagster as the orchestration layer for the semantic-mcp-playground data pipeline. The plan
creates a new `dagster/` sub-project with asset definitions wrapping existing data ingestion scripts and dbt models,
adds a Dagster service to `docker-compose.yaml`, and removes the automatic execution model (one-shot `data-ingestion`and
`dbt` services). After implementation, users will start the stack with `docker compose up`, then manually trigger
pipeline execution through the Dagster web UI on port 3000.

The implementation is organized into 11 major phases: project setup, asset definitions (bronze and dbt), repository
configuration, containerization, Docker Compose integration, database connection validation, unit tests, documentation
updates, integration testing, and version/changelog updates. The dependency graph at the end specifies the order in
which tasks must be completed.

## Tasks

## 1. Dagster Project Setup

- [ ] 1.1 Create `dagster/` directory structure
    - _Requirements: 1.1, 1.5_

- [ ] 1.2 Create `dagster/pyproject.toml` with Python 3.14, uv configuration, dagster and dagster-dbt dependencies
    - _Requirements: 1.1, 3.1_

- [ ] 1.3 Run `uv sync` to generate `dagster/uv.lock`
    - _Requirements: 1.1_

- [ ] 1.4 Create `dagster/workspace.yaml` pointing to `dagster_project` module
    - _Requirements: 1.1_

- [ ] 1.5 Create `dagster_project/__init__.py` with empty `Definitions` stub
    - _Requirements: 1.1_

- [ ] 1.6 Create `dagster_project/constants.py` for shared configuration (env var names, paths)
    - _Requirements: 6.3_

## 2. Bronze Asset Definitions

- [ ] 2.1 Create `dagster_project/assets/__init__.py`
    - _Requirements: 2.1_

- [ ] 2.2 Create `dagster_project/assets/bronze_assets.py` with `bronze_continent` asset wrapping
  `fetch_continents.main()`
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5_

- [ ] 2.3 Add `bronze_country` asset wrapping `fetch_countries.main()`
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5_

- [ ] 2.4 Add `bronze_airport` asset wrapping `fetch_airports.main()`
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5_

- [ ] 2.5 Ensure bronze assets use `AssetKey(["bronze", "<table>"])` format for dbt source compatibility
    - _Requirements: 5.1_

- [ ] 2.6 Set `group_name="bronze"` and `compute_kind="python"` on all bronze assets
    - _Requirements: 2.1_

## 3. dbt Asset Integration

- [ ] 3.1 Create `dagster_project/assets/dbt_assets.py`
    - _Requirements: 3.1_

- [ ] 3.2 Configure `DbtProject` to point to `/workspace/dbt` (mounted volume path)
    - _Requirements: 3.1_

- [ ] 3.3 Define `@dbt_assets` function that discovers all dbt models from manifest
    - _Requirements: 3.1, 3.2, 3.3_

- [ ] 3.4 Configure dbt CLI invocation to use `dbt build` for selected models
    - _Requirements: 3.4_

- [ ] 3.5 Verify dbt source declarations in `models/bronze/_sources.yml` match bronze asset keys
    - _Requirements: 5.1_

## 4. Dagster Repository Configuration

- [ ] 4.1 Update `dagster_project/__init__.py` to register all bronze assets in `Definitions`
    - _Requirements: 2.1, 4.1_

- [ ] 4.2 Add dbt assets to `Definitions`
    - _Requirements: 3.2, 4.1_

- [ ] 4.3 Add `DbtCliResource` to `Definitions.resources` with dbt project configuration
    - _Requirements: 3.4_

- [ ] 4.4 Verify no schedules or sensors are attached to any asset
    - _Requirements: 2.4, 3.6, 4.1_

## 5. Dockerfile and Container Configuration

- [ ] 5.1 Create `dagster/Dockerfile` with multi-stage build (builder + runtime)
    - _Requirements: 1.5_

- [ ] 5.2 Add `uv` installation and dependency sync in builder stage
    - _Requirements: 1.5_

- [ ] 5.3 Create non-root `dagster` user in runtime stage
    - _Requirements: 1.5_

- [ ] 5.4 Copy venv and project code to runtime stage with correct ownership
    - _Requirements: 1.5_

- [ ] 5.5 Set `DAGSTER_HOME` environment variable and create directory
    - _Requirements: 7.5_

- [ ] 5.6 Set CMD to `dagster dev -h 0.0.0.0 -p 3000 -w workspace.yaml`
    - _Requirements: 1.4, 1.6_

- [ ] 5.7 Expose port 3000
    - _Requirements: 1.4_

## 6. Docker Compose Integration

- [ ] 6.1 Add `dagster` service to `docker-compose.yaml`
    - _Requirements: 1.1, 1.2_

- [ ] 6.2 Configure service to build from `./dagster`
    - _Requirements: 1.1, 1.5_

- [ ] 6.3 Map port 3000:3000 for web UI access
    - _Requirements: 1.4_

- [ ] 6.4 Add `depends_on` for `flyway-init` with `condition: service_completed_successfully`
    - _Requirements: 1.2_

- [ ] 6.5 Set environment variables: `DAGSTER_HOME`, `DB_HOST`, `DB_PORT`, `DB_DATABASE`, `DATA_INGESTION_USER`,
  `DATA_INGESTION_PASSWORD`, `DBT_USER`, `DBT_PASSWORD`
    - _Requirements: 1.3, 6.3, 6.4_

- [ ] 6.6 Mount `./data_ingestion:/workspace/data_ingestion:ro` volume for library import
    - _Requirements: 2.5_

- [ ] 6.7 Mount `./dbt:/workspace/dbt:ro` volume for dbt project access
    - _Requirements: 3.1_

- [ ] 6.8 Remove `data-ingestion` service from `docker-compose.yaml`
    - _Requirements: 4.2_

- [ ] 6.9 Remove `dbt` service from `docker-compose.yaml`
    - _Requirements: 4.2_

- [ ]*6.10 Remove `dbt-docs` service from `docker-compose.yaml` (optional service, can be re-added later)

- _Requirements: 4.2_

- [ ] 6.11 Add health check to `dagster` service: `curl -f http://localhost:3000/server_info`
    - _Requirements: 1.6_

## 7. Database Connection Configuration

- [ ] 7.1 Verify `data_ingestion` package reads `DB_USER` and `DB_PASSWORD` from environment
    - _Requirements: 2.3, 6.1_

- [ ] 7.2 Verify `dbt/profiles.yml` reads `DB_USER` and `DB_PASSWORD` from environment
    - _Requirements: 3.5, 6.2_

- [ ] 7.3 Document environment variable override mechanism for Dagster service
    - _Requirements: 6.4_

## 8. Unit Tests

- [ ] 8.1 Create `dagster/tests/` directory structure
    - _Requirements: Testing strategy from design_

- [ ] 8.2 Create `dagster/tests/test_bronze_assets.py` with asset definition tests
    - _Requirements: Testing strategy from design_

- [ ] 8.3 Write test verifying `bronze_continent` asset has no upstream dependencies
    - _Requirements: Testing strategy from design, Property 2_

- [ ] 8.4 Write test verifying `bronze_continent` asset group is "bronze"
    - _Requirements: 2.1_

- [ ] 8.5 Create `dagster/tests/test_dbt_assets.py` with dbt integration tests
    - _Requirements: Testing strategy from design_

- [ ] 8.6 Write test verifying dbt models are discovered and have correct dependencies (e.g., `slvr_l1_continent`depends
  on `bronze_continent`)
    - _Requirements: 5.1, Property 3_

- [ ] 8.7 Write test verifying no schedules or sensors are attached to any asset
    - _Requirements: 2.4, 3.6, Property 2_

- [ ] 8.8 Add `dagster/tests/test_definitions.py` to verify `Definitions` object loads successfully
    - _Requirements: Testing strategy from design_

## 9. Documentation Updates

- [ ] 9.1 Create `dagster/AGENTS.md` documenting project structure, asset definitions, and how to add new assets
    - _Requirements: 8.2_

- [ ] 9.2 Document manual execution workflow in `dagster/AGENTS.md`
    - _Requirements: 8.2_

- [ ] 9.3 Document testing approach in `dagster/AGENTS.md`
    - _Requirements: 8.2_

- [ ] 9.4 Update repository root `AGENTS.md` to remove `data-ingestion` and `dbt` service documentation
    - _Requirements: 8.1_

- [ ] 9.5 Add `dagster` service to service topology section in `AGENTS.md`
    - _Requirements: 8.1_

- [ ] 9.6 Update "Running the stack" section in `AGENTS.md` with Dagster UI instructions
    - _Requirements: 8.1_

- [ ] 9.7 Update `README.md` with Dagster UI access instructions and manual execution workflow
    - _Requirements: 8.4_

- [ ] 9.8 Add "Data Pipeline" section to `README.md` explaining bronze/silver/gold flow
    - _Requirements: 8.4_

- [ ] 9.9 Update `CHANGELOG.md` with Dagster addition and removal of automatic execution
    - _Requirements: 8.5_

- [ ] 9.10 Add inline comments to `docker-compose.yaml` explaining Dagster service configuration
    - _Requirements: 8.3_

## 10. Integration Testing and Validation

- [ ] 10.1 Build Dagster Docker image: `docker compose build dagster`
    - _Requirements: Testing strategy from design_

- [ ] 10.2 Start Docker Compose stack: `docker compose up dagster`
    - _Requirements: Testing strategy from design, Property 1_

- [ ] 10.3 Verify Dagster UI is accessible at `http://localhost:3000`
    - _Requirements: 1.4, Property 1_

- [ ] 10.4 Verify asset graph displays all bronze assets (continent, country, airport)
    - _Requirements: 2.1, 4.3_

- [ ] 10.5 Verify asset graph displays all dbt models (slvr_l1, slvr_l2, gold)
    - _Requirements: 3.2, 4.3_

- [ ] 10.6 Verify dependencies are correct (bronze → slvr_l1 → slvr_l2 → gold)
    - _Requirements: 5.1, 5.2, 5.3, 5.4_

- [ ] 10.7 Verify no assets are materialized on startup
    - _Requirements: 4.1, Property 1_

- [ ] 10.8 Manually materialize `bronze_continent` asset via UI
    - _Requirements: 4.4_

- [ ] 10.9 Verify `brnz.continent` table is populated in Postgres
    - _Requirements: 2.2_

- [ ] 10.10 Verify execution logs show `fetch_continents` output
    - _Requirements: 7.2_

- [ ] 10.11 Materialize `slvr_l1_continent` asset
    - _Requirements: 3.4, 4.5_

- [ ] 10.12 Verify `slvr_l1.continent` table is populated
    - _Requirements: 3.4_

- [ ] 10.13 Attempt to materialize `slvr_l1_continent` without materializing `bronze_continent` first (after clearing
  data)
    - _Requirements: 5.5, Property 3_

- [ ] 10.14 Verify materialization fails with dependency error
    - _Requirements: 5.5, Property 3_

- [ ] 10.15 Materialize all assets and verify full pipeline succeeds
    - _Requirements: 4.5, 5.1, 5.2, 5.3_

## 11. Version and Changelog

- [ ] 11.1 Increment `VERSION` file according to semantic versioning (likely minor version bump: X.Y.0 → X.(Y+1).0)
    - _Requirements: Repository conventions from AGENTS.md_

- [ ] 11.2 Ensure `CHANGELOG.md` entry matches new version in `VERSION`
    - _Requirements: 8.5_

## Notes

- **Optional task 6.10**: Removing the `dbt-docs` service is optional. If users want to keep the documentation server,
  task 6.10 can be skipped, though it will need to be updated to remove its dependency on the `dbt` service (change to
  depend on `flyway-init` and manually trigger docs generation through Dagster instead).
- **Testing dependencies**: Tasks 10.8-10.15 (integration tests) must be run sequentially, not in parallel, as each test
  builds on the state left by the previous one.
- **Volume mounts**: The read-only volume mounts in task 6.6 and 6.7 allow Dagster to import `data_ingestion` as a
  library and access the dbt project without copying files into the image, simplifying development iterations.
- **Python version alignment**: The `dagster/` project uses Python 3.14 to match `data_ingestion`. The `dbt/` project
  uses Python 3.13 (dbt-core limitation), but this is not a conflict since dbt runs in its own process via CLI, not as
  an imported library.
- **Asset key format**: Bronze asset keys must match the format dbt expects for sources (e.g.,
  `AssetKey(["bronze", "continent"])` matches `source('brnz', 'continent')` after `dagster-dbt` maps schema names to
  asset key prefixes).

## Task Dependency Graph

```json
{
  "waves": [
    {
      "id": 0,
      "tasks": [
        "1.1",
        "1.2"
      ]
    },
    {
      "id": 1,
      "tasks": [
        "1.3",
        "1.4",
        "1.5",
        "1.6"
      ]
    },
    {
      "id": 2,
      "tasks": [
        "2.1",
        "3.1"
      ]
    },
    {
      "id": 3,
      "tasks": [
        "2.2",
        "2.3",
        "2.4",
        "3.2",
        "3.3"
      ]
    },
    {
      "id": 4,
      "tasks": [
        "2.5",
        "2.6",
        "3.4",
        "3.5"
      ]
    },
    {
      "id": 5,
      "tasks": [
        "4.1",
        "4.2",
        "4.3",
        "4.4"
      ]
    },
    {
      "id": 6,
      "tasks": [
        "5.1",
        "5.2",
        "5.3",
        "5.4",
        "5.5",
        "5.6",
        "5.7"
      ]
    },
    {
      "id": 7,
      "tasks": [
        "6.1",
        "6.2",
        "6.3",
        "6.4",
        "6.5",
        "6.6",
        "6.7",
        "6.8",
        "6.9",
        "6.11"
      ]
    },
    {
      "id": 8,
      "tasks": [
        "7.1",
        "7.2",
        "7.3"
      ]
    },
    {
      "id": 9,
      "tasks": [
        "8.1",
        "8.2",
        "8.3",
        "8.4",
        "8.5",
        "8.6",
        "8.7",
        "8.8"
      ]
    },
    {
      "id": 10,
      "tasks": [
        "9.1",
        "9.2",
        "9.3",
        "9.4",
        "9.5",
        "9.6",
        "9.7",
        "9.8",
        "9.9",
        "9.10"
      ]
    },
    {
      "id": 11,
      "tasks": [
        "10.1",
        "10.2",
        "10.3",
        "10.4",
        "10.5",
        "10.6",
        "10.7"
      ]
    },
    {
      "id": 12,
      "tasks": [
        "10.8",
        "10.9",
        "10.10",
        "10.11",
        "10.12"
      ]
    },
    {
      "id": 13,
      "tasks": [
        "10.13",
        "10.14"
      ]
    },
    {
      "id": 14,
      "tasks": [
        "10.15"
      ]
    },
    {
      "id": 15,
      "tasks": [
        "11.1",
        "11.2"
      ]
    }
  ]
}
```
