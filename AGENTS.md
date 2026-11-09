# AGENTS.md — semantic-mcp-playground (repository root)

Instructions for AI assistants working in this repository. For human-oriented documentation see `README.md`.

## Purpose

A fully local, Docker-Compose-managed data pipeline exploring how scraping, orchestration, data
modelling, semantic layers, and MCP servers fit together. Currently implemented: a Postgres
database with a Flyway-managed medallion schema, and a `data_ingestion` Python package that
fetches reference data from Wikidata into the bronze layer.

## Repository layout

- `docker-compose.yaml` — orchestrates the whole local stack. Source of truth for how the
  sub-projects are wired together (env vars, startup order, image builds).
- `flyway/` — SQL schema migrations for the Postgres database. See `flyway/AGENTS.md`.
- `data_ingestion/` — Python package that fetches data from external sources (currently Wikidata
  via SPARQL) and loads it into the bronze layer. See `data_ingestion/AGENTS.md`.
- `CHANGELOG.md` — Keep a Changelog format, semantic versioning. Update when making
  user-visible changes to any sub-project.
- `.github/pull_request_template.md` — PR checklist: tests added, `pyproject.toml` version bump,
  `CHANGELOG.md` updated. Treat these as required steps when opening a PR, not optional boilerplate.
- `.idea/` — JetBrains IDE project files. Not relevant to behavior; do not edit as part of feature work.
- There is no top-level `pyproject.toml`; `data_ingestion` is the only Python sub-project and owns
  its own packaging/tooling config. Do not add shared root-level Python config without checking
  whether a second Python sub-project actually exists yet.
- There are no GitHub Actions workflows configured yet. Don't assume CI runs lint/tests/build on
  push; local task runners (see `data_ingestion/AGENTS.md`) are the only automated checks today.

## Service topology (docker-compose.yaml)

Startup order, enforced via `depends_on`:

1. `postgres` — Postgres image, exposed on `5432`, credentials `postgres`/`postgres`. Healthcheck
   via `pg_isready`.
2. `flyway-init` — runs once `postgres` is healthy. Applies every migration in `flyway/init/`
   against the `postgres` database using `flyway/init/flyway.toml`. Must complete successfully
   before `data-ingestion` starts.
3. `data-ingestion` — built from `data_ingestion/Dockerfile`, runs `fetch-all` once
   `flyway-init` has completed successfully. Connects to the `postgres` service using `DB_*`
   env vars set in the compose file.

When adding a new service that reads or writes the database, depend on `flyway-init` completing
successfully, not just on `postgres` being healthy, otherwise it may race the schema migrations.

## Medallion schema

`flyway/init/V01__Create_schemas.sql` creates four schemas: `brnz` (bronze/raw), `slvr_l1`,
`slvr_l2` (silver), and `gold`. Only `brnz` is populated today, by `data_ingestion`. If you add
transformation logic that reads from `brnz` and writes to `slvr_l1`/`slvr_l2`/`gold`, add the
corresponding migrations under `flyway/init/` and keep consuming the same naming convention.

## Cross-cutting conventions

- **Changelog**: update `CHANGELOG.md` for any behavior change in `data_ingestion` or the schema,
  following the existing Keep a Changelog / semver style already used in the file.
- **Versioning**: bump the relevant sub-project's `pyproject.toml` version for any functional
  change, per the PR template checklist.
- **Line endings**: `.gitattributes` enforces LF line endings on all text files. Don't introduce
  CRLF.
- **Local-first**: this project assumes a local Docker Compose stack. Don't add cloud-specific
  assumptions (hard-coded hostnames, managed-service SDKs, etc.) without being asked.

## Running the stack

```shell
docker compose up --build       # start postgres, run migrations, then run data ingestion
docker compose down              # stop services
docker compose down -v --remove-orphans   # full teardown, including volumes
```

To point the pipeline at a different (e.g. externally hosted) Postgres instance, override the
`DB_*` environment variables on the `data-ingestion` service rather than editing
`data_ingestion` source code — see `data_ingestion/AGENTS.md` for the full variable list.
