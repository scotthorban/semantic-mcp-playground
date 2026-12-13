# Change Log

All changes to this project will be documented in this file.

This format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
This project adheres to [semantic versioning](https://semver.org/).

## 1.0.0

- Final fixes and tweaks for Dockerfiles and subproject `pyproject.toml` dependencies.
- More info added to all `AGENTS.md` and `README.md` files.
- Added architecture SVG diagram and embedded in project-level `README.md`.

## 0.9.3

- Add project-root level `pyproject.toml` file storing repo-wide tooling e.g. secrets scanning, pre-commit hooks (via
  `prek`) and uv taskipy tasks for running subproject test suites.
- Remove `VERSION` file.
- Remove `detect-secrets` and `pre-commit` from python subprojects.
- Update PR template, AGENTS.md and GitHub Actions workflows to reference `pyproject.toml` version instead of `VERSION`
  file.

## 0.9.2

- Rename data ingestion uv project name from `data-ingestion` to `data_ingestion` for consistency with other
  subprojects.

## 0.9.1

- Add Docker Compose resource constraints (memory limits and CPU share weighting) to all services for local development
  safety.

## 0.9.0

- Add Dagster orchestration service, including:
    - web UI available at http://localhost:3000
    - add `dagster_orchestration/` sub-project (Python >=3.14.6, managed with uv) with Dagster assets for data ingestion
      and dbt models
- Add Postgres-backed Dagster metadata storage in dedicated `dagster` schema (Flyway migration
  `V20__Create_dagster_schema.sql`)
- Added `dagster_user` database role with read-write access to `dagster` schema only (least-privilege)
- Remove `data_ingestion` and `dbt` services from `docker-compose.yaml` as these are now manual Dagster-triggered runs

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
