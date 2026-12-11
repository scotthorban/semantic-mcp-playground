# Change Log

All changes to this project will be documented in this file.

This format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
This project adheres to [semantic versioning](https://semver.org/).

## 0.9.0

### Added

- Dagster orchestration service for manual pipeline execution via web UI at http://localhost:3000
- `dagster_orchestration/` sub-project (Python >=3.14.6, managed with uv) with Dagster assets for data ingestion and dbt models
- Postgres-backed Dagster metadata storage in dedicated `dagster` schema (Flyway migration `V20__Create_dagster_schema.sql`)
- `dagster_user` database role with read-write access to `dagster` schema only (least-privilege)
- `dbt-docs` service for browsing data model documentation at http://localhost:8080
- Three Dagster jobs: `full_pipeline` (all assets), `data_ingestion_only` (fetchers only), `dbt_only` (dbt models only)
- Asset-level error capture with retry capabilities via Dagster UI
- Run history tracking with timestamps, duration, and status in Dagster metadata
- Dagster-dbt integration automatically discovers dbt models from manifest and respects ref()/source() dependencies
- Database role switching: Dagster uses `dagster_user` for metadata, `data_ingestion_user` for fetchers, `dbt_user` for dbt execution
- `dagster_orchestration/AGENTS.md` documentation following established sub-project patterns

### Changed

- Replaced automatic data ingestion and dbt execution with manual Dagster-triggered runs
- Modified service startup sequence: postgres → flyway-init → dagster/dbt-docs/semantic_layer_server (parallel)
- `dbt-docs` service no longer depends on `dbt` service completion; starts immediately after flyway-init and generates docs on startup
- `semantic_layer_server` now depends only on flyway-init, not on dbt completion
- Data ingestion and dbt volumes mounted read-only into Dagster container for execution via subprocess/dagster-dbt

### Removed

- Automatic pipeline execution on `docker compose up`
- `data-ingestion` service from docker-compose.yaml (now triggered via Dagster assets)
- `dbt` service from docker-compose.yaml (now triggered via Dagster-dbt integration)

## 0.8.0

- Add `semantic_layer_server` FastMCP-based Model Context Protocol server that validates and executes SQL queries 
  against the gold-layer dimensional model. MCP clients use their own LLM to generate SQL based on semantic layer 
  context provided by the server.
- Implement semantic layer YAML configuration (`semantic_layer.yaml`) describing gold schema entities, columns,
  relationships, and measures. The semantic layer is loaded at startup and exposed to MCP clients via the `get_schema` 
  tool.
- Implement multi-layered SQL validation for client-generated queries: keyword blocking (DDL, forbidden DML, 
  procedural), statement counting (single SELECT only), and syntactic validation. Invalid SQL is rejected before 
  execution.
- Expose two MCP tools: `execute_sql` (validates and executes SQL provided by MCP clients) and `get_schema` (returns 
  semantic layer as JSON for client LLMs to use when generating SQL).
- Add `semantic_layer_server` service to `docker-compose.yaml`, running as `mcp_user` database role with read-only
  access to gold schema, depending on `flyway-init` completion, exposed on port 8000.
- Implement bring-your-own-LLM (BYOLLM) architecture: server operators do not need to configure or pay for LLM API 
  access. MCP clients (Kiro, Claude Desktop, etc.) use their own LLM for text-to-SQL translation.

## 0.7.0

- Add role-based access control with three service-specific database roles (`data_ingestion_user`,
  `dbt_user`, `mcp_user`) implementing least-privilege permissions for the medallion architecture.
- Document the RBAC model in `AGENTS.md` files.

## 0.6.0

- Add view naming and alias convention to `flyway/AGENTS.md`.
- Add an `developer` Kiro agent designed for development.
- Add the following gold database tables & dbt models:
    - `gold.continent`
    - `gold.country`
    - `gold.country_continent`
    - `gold.airport`

## 0.5.0

- Add `slvr_l2.airport` (Flyway migration `V10`, dbt model `slvr_l2_airport`). Change `fetch_airports.rq` to require an
  English `rdfs:label` at source.
- Add `slvr_l2.continent` (Flyway migration `V11`, dbt model `slvr_l2_continent`). Change `fetch_continents.rq` to
  require an English `rdfs:label` at source.
- Add `slvr_l2.country` (Flyway migration `V12`, dbt model `slvr_l2_country`). Rename `slvr_l1` country model to
  `slvr_l1_country`.
- Rename `slvr_l1` dbt models to include a `slvr_l1` prefix.
- Add `slvr_l2.country_continent` as a many-to-many bridge table resolving the relationship between country and
  continent.
- Add `slvr_l2.continent_name_mapping` to handle the "Insular Oceania" case.

## 0.4.0

- Add Flyway migrations `V07`–`V09` creating `slvr_l1.continent`, `slvr_l1.country` and
  `slvr_l1.airport`, each with a plain `record_id BIGINT PRIMARY KEY` carrying 1:1 lineage back to
  the corresponding bronze row (not an independently generated identity).
- Add `dbt` models under `models/slvr_l1/` (`continent.sql`, `country.sql`, `airport.sql`) that
  flatten and type-cast each bronze table's `payload` JSONB into typed `slvr_l1` columns, extracting
  numeric Wikidata QIDs out of entity URIs via the new `extract_wikidata_id` macro. No
  deduplication or further normalization (e.g. splitting WKT coordinates) — that's `slvr_l2` work.
  Models use an incremental `append` strategy with a `pre_hook` `TRUNCATE`, so dbt never issues
  `CREATE`/`DROP` against tables Flyway owns.
- Add `not_null`/`unique` schema tests and dbt unit tests for all three new models, tagged
  `slvr_l1`/`wikidata`, and document the `extract_wikidata_id` macro for `dbt docs`.

## 0.3.0

- Add a `dbt` subproject (dbt-postgres) that declares `brnz.airport_raw`, `brnz.country_raw` and
  `brnz.continent_raw` as sources, with `not_null`/`unique` tests and a loose freshness check on
  `inserted_at`.
- Add a one-off `dbt` service to `docker-compose.yaml` that runs `dbt build` after `flyway-init`
  completes successfully.
- Add an optional `dbt-docs` service to `docker-compose.yaml`, behind the `docs` profile. It
  generates the dbt docs and serves them, including the lineage graph, on http://localhost:8080.

## 0.2.0

- Add a Python-based `data_ingestion` subproject containing data fetchers for continent, country
  and airport data from wikidata. These fetchers load data into the tables in a specified database
  defaulting to the local Postgres instance managed by docker compose.
- Add `brnz.continent_raw` table and drop the `DEFAULT 'wikidata'` on the bronze `source` columns,
  so the fetching process supplies the source explicitly.
- Rename the bronze tables' `source` column to `data_source`, since `source` is a recognised (if
  unreserved) PostgreSQL keyword.

## 0.1.0

- Initialise project.
- Add `docker-compose.yaml` with postgres container and flyway container.
- Add medallion schemas and bronze airport_raw & country_raw table creation to flyway schema
  migration. 
