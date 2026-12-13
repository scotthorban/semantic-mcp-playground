# AGENTS.md — semantic-mcp-playground (repository root)

Instructions for AI assistants working in this repository. For human-oriented documentation see `README.md`.

## Purpose

A fully local, Docker-Compose-managed data pipeline exploring how scraping, orchestration, data
modelling, semantic layers, and MCP servers fit together. Currently implemented: a Postgres
database with a Flyway-managed medallion schema, a `data_ingestion` Python package that fetches
reference data from Wikidata into the bronze layer, a `dbt` project that transforms bronze data
through silver layers (`slvr_l1`, `slvr_l2`) into the gold layer, and a ``
FastMCP-based service that accepts natural language questions about the gold layer and returns
query results.

## Repository layout

- `docker-compose.yaml` — orchestrates the whole local stack. Source of truth for how the
  sub-projects are wired together (env vars, startup order, image builds).
- `flyway/` — SQL schema migrations for the Postgres database. See `flyway/AGENTS.md`.
- `data_ingestion/` — Python package that fetches data from external sources (currently Wikidata
  via SPARQL) and loads it into the bronze layer. See `data_ingestion/AGENTS.md`.
- `dbt/` — dbt project that reads the bronze layer and transforms it into the silver (`slvr_l1`,
  `slvr_l2`) and gold layers. See `dbt/AGENTS.md`.
- `dagster_orchestration/` — Dagster orchestration service that coordinates execution of data ingestion scripts
  and dbt transformations. Provides a web UI for manual pipeline triggering, run history tracking,
  and error diagnostics. Stores metadata in a dedicated `dagster` schema within the Postgres
  database. See `dagster_orchestration/AGENTS.md`.
- `semantic_layer_server/` — FastMCP-based Model Context Protocol server that validates and executes
  SQL queries against the gold layer. MCP clients use their own LLM to generate SQL based on the
  semantic layer context provided by the server, then submit it for validation and execution. The
  server validates queries for safety (no DDL, no data modification, single SELECT only) and
  executes read-only queries against the gold schema. See `semantic_layer_server/AGENTS.md`.
- `pyproject.toml` — the root-level project configuration containing the single repo-level version
  number in the `project.version` field (`MAJOR.MINOR.PATCH`, no prefix). It is the source of truth
  for Git tags and GitHub releases. See Versioning under Cross-cutting conventions.
- `CHANGELOG.md` — Keep a Changelog format, semantic versioning. Update when making
  user-visible changes to any sub-project.
- `.github/pull_request_template.md` — PR checklist: tests added, version incremented in
  `pyproject.toml`, `CHANGELOG.md` updated. Treat these as required steps when opening a PR, not
  optional boilerplate.
- `.github/workflows/` — `data-ingestion-tests.yaml` runs `uv run task tests` for `data_ingestion/` on pull
  requests, and `release.yaml` calls it on pushes to `main`. `semantic_layer_server-tests.yaml` runs
  `uv run task tests` for `semantic_layer_server/` on pull requests, and `release.yaml` calls it on pushes to
  `main`. `dagster-tests.yaml` runs `uv run task tests` for `dagster_orchestration/` on pull requests, and
  `release.yaml` calls it on pushes to `main`. `version-check.yaml` fails pull requests to `main` that do not
  increment the version in `pyproject.toml`. `release.yaml` creates the `v<VERSION>` tag and GitHub release
  after the tests pass, unless that release already exists.
- `.idea/` — JetBrains IDE project files. Not relevant to behavior; do not edit as part of feature work.
- There is no top-level `pyproject.toml`; `data_ingestion`, `dbt`, `dagster`, and `semantic_layer_server` are
  separate Python sub-projects that each own their packaging/tooling config. Do not add shared
  root-level Python config.
- CI runs the `data_ingestion`, `semantic_layer_server`, and `dagster_orchestration` test tasks and the
  version checks. There are no lint, build, or deploy workflows outside those tasks, and none for `dbt`, so check
  those locally (see `data_ingestion/AGENTS.md`, `semantic_layer_server/AGENTS.md`, `dbt/AGENTS.md`, and
  `dagster_orchestration/AGENTS.md`).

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
4. `dbt-docs` — built from `dbt/Dockerfile`, serves dbt documentation on port 8080. Runs
   `dbt docs generate && dbt docs serve`. No longer depends on automatic dbt execution;
   documentation generated on startup.
5. `semantic_layer_server` — built from `semantic_layer_server/Dockerfile`, starts the FastMCP
   server once `flyway-init` has completed successfully. Runs as the `mcp_user` database role with
   read-only access to the gold schema. MCP clients use their own LLM to generate SQL based on the
   semantic layer context. Exposed on port `8000`.

**Removed services**: `data-ingestion` and `dbt` services have been removed from automatic
execution. Data ingestion and dbt transformations are now triggered manually via the Dagster UI
at http://localhost:3000.

When adding a new service that reads or writes the database, depend on `flyway-init` completing
successfully, not just on `postgres` being healthy, otherwise it may race the schema migrations.

## Medallion schema

`flyway/init/V01__Create_schemas.sql` creates four schemas: `brnz` (bronze/raw), `slvr_l1`,
`slvr_l2` (silver), and `gold`. `brnz` is populated by `data_ingestion`. `slvr_l1` has
`continent`, `country` and `airport` tables, created by Flyway (`V07`–`V09`) and populated by dbt
models under `dbt/models/slvr_l1/` that flatten and type-cast each corresponding bronze table's
`payload` JSONB. `slvr_l2` has deduplicated, normalized entity tables (`continent`, `country`,
`airport`) and bridge tables (`country_continent`, `continent_name_mapping`). `gold` has the final
dimensional model (`continent`, `country`, `country_continent`, `airport`) used by the
`` for natural language queries. Flyway creates every table; dbt only reads
from bronze and silver and writes data into tables Flyway has created. If you add transformation
logic that reads from `brnz`/`slvr_l1` and writes to `slvr_l1`/`slvr_l2`/`gold`, add the
corresponding migrations under `flyway/init/` and keep consuming the same naming convention.

## Cross-cutting conventions

- **Database Roles and Permissions**: the database uses a least-privilege role-based access
  control model with four service-specific roles, created by Flyway migrations `V19` and `V20`:
    - `data_ingestion_user` — read-write access to `brnz` schema only. Used by the Dagster
      service when executing data ingestion fetcher scripts to load reference data from external
      sources into bronze tables.
    - `dbt_user` — read-only access to `brnz`, read-write access to `slvr_l1`, `slvr_l2`, and
      `gold` schemas. Used by the Dagster service when executing dbt models to transform bronze
      data into silver/gold layers. Includes `TRUNCATE` privilege required by dbt models using the
      `pre_hook='TRUNCATE TABLE'` strategy.
    - `dagster_user` — read-write access to `dagster` schema only. Used by the Dagster service to
      store run history, event logs, and metadata. Created by Flyway migration `V20`.
    - `mcp_user` — read-only access to `gold` schema (tables and views). Used by the
      `semantic_layer_server` to expose the gold layer for semantic queries.
    - Flyway continues running as the `postgres` superuser (required for schema DDL and migrations).
      Each service role has only the permissions it requires; a misconfigured query or bug cannot
      access data outside the service's intended scope. Default privileges ensure future tables
      created by Flyway automatically inherit the correct permissions for each role. To override a
      service's role (e.g., to use `postgres` for administrative tasks), set the `DB_USER` and
      `DB_PASSWORD` environment variables for that service in `docker-compose.yaml` or locally.
- **Changelog**: update `CHANGELOG.md` for any behaviour change in `data_ingestion` or the schema,
  following the existing Keep a Changelog / semver style already used in the file. Each release
  needs a `## <VERSION>` heading (for example `## 0.2.0`) that matches the version in
  `pyproject.toml`. The release workflow uses that section as the GitHub release notes and fails if
  it is missing or empty.
- **Versioning**: the repo version in the root `pyproject.toml` file's `project.version` field is
  the only release version. Increment it using semver in every PR that makes a functional change.
  `version-check.yaml` enforces this for PRs to `main`. Do not bump sub-project
  `pyproject.toml` versions in `data_ingestion`, `semantic_layer_server`, or
  `dagster_orchestration`; their `version` fields stay at `0.1.0` as fixed placeholders and do not
  track releases.
- **Line endings**: `.gitattributes` enforces LF line endings on all text files. Don't introduce
  CRLF.
- **Local-first**: this project assumes a local Docker Compose stack. Don't add cloud-specific
  assumptions (hard-coded hostnames, managed-service SDKs, etc.) without being asked.
- **Identifier naming**: avoid PostgreSQL reserved or built-in keywords when naming a table,
  column, or SQL alias — including "non-reserved" ones that still collide with a built-in type or
  function name (e.g. `name`, which is also a built-in Postgres type) or that read as generic SQL
  vocabulary (e.g. `source`). These don't always error outright, but they can force unexpected
  quoting, produce confusing error messages, or collide with tooling that assumes the word is a
  keyword. Precedent in this repo: Flyway `V06` renamed the bronze tables' `source` column to
  `data_source` for exactly this reason; the `slvr_l1` tables use `continent_name`/
  `country_name`/`airport_name` instead of a bare `name`, and `continent_id`/`country_id`/
  `airport_id` instead of a bare `id`. Prefer a short, descriptive, domain-specific name (e.g.
  `<entity>_name`, `<entity>_id`) over a bare generic word for any new table, column, or query
  alias — this applies to Flyway DDL (see `flyway/AGENTS.md`) and to dbt model column aliases (see `dbt/AGENTS.md`)
  alike, since a dbt `SELECT ... AS <alias>` ultimately has to match a
  column name Flyway already created. When in doubt, check the current PostgreSQL keyword list
  (https://www.postgresql.org/docs/current/sql-keywords-appendix.html) before picking a name.

## Running the stack

```shell
docker compose up --build       # start postgres, run migrations, then run data ingestion
docker compose down              # stop services
docker compose down -v --remove-orphans   # full teardown, including volumes
```

To point the pipeline at a different (e.g. externally hosted) Postgres instance, override the
`DB_*` environment variables on the `data-ingestion` service rather than editing
`data_ingestion` source code — see `data_ingestion/AGENTS.md` for the full variable list.
