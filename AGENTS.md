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
- `VERSION` — the single repo-level version number (`MAJOR.MINOR.PATCH`, no prefix). It is the
  source of truth for Git tags and GitHub releases. See Versioning under Cross-cutting conventions.
- `CHANGELOG.md` — Keep a Changelog format, semantic versioning. Update when making
  user-visible changes to any sub-project.
- `.github/pull_request_template.md` — PR checklist: tests added, `VERSION` incremented,
  `CHANGELOG.md` updated. Treat these as required steps when opening a PR, not optional boilerplate.
- `.github/workflows/` — `data-ingestion-tests.yaml` runs `uv run task tests` for `data_ingestion/` on pull
  requests, and `release.yaml` calls it on pushes to `main`. `version-check.yaml` fails pull
  requests to `main` that do not increment `VERSION`. `release.yaml` creates the `v<VERSION>` tag
  and GitHub release after the tests pass, unless that release already exists.
- `.idea/` — JetBrains IDE project files. Not relevant to behavior; do not edit as part of feature work.
- There is no top-level `pyproject.toml`; `data_ingestion` is the only Python sub-project and owns
  its own packaging/tooling config. Do not add shared root-level Python config without checking
  whether a second Python sub-project actually exists yet.
- CI runs only the `data_ingestion` test task and the version checks. There are no lint, build,
  or deploy workflows outside that task, so check those locally (see `data_ingestion/AGENTS.md`).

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
  following the existing Keep a Changelog / semver style already used in the file. Each release
  needs a `## <VERSION>` heading (for example `## 0.2.0`) that matches `VERSION`. The release
  workflow uses that section as the GitHub release notes and fails if it is missing or empty.
- **Versioning**: the repo version in `VERSION` is the only release version. Increment it using
  semver in every PR that makes a functional change. `version-check.yaml` enforces this for PRs
  to `main`. Do not bump `data_ingestion/pyproject.toml`; its `version` stays `0.1.0` as a fixed
  placeholder and does not track releases.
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
