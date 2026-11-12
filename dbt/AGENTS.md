# AGENTS.md — dbt

Instructions for AI assistants working in this sub-project. Scope: `dbt/` only. For how this
sub-project fits into the wider repo see `../AGENTS.md`.

## Purpose

The ELT/ETL layer of the pipeline. dbt reads from the bronze layer (`brnz`) and, in future work,
transforms that data into the silver (`slvr_l1`, `slvr_l2`) and gold (`gold`) layers. dbt also
owns lineage, through source and model declarations. Today the project only declares the bronze
tables as sources and tests them; there are no models yet.

## Ownership boundary with Flyway

Flyway creates every table, in every layer (see `../flyway/AGENTS.md`). dbt never creates schema
objects: it reads from sources and writes data into tables that Flyway has already created. When
you add a model that targets a silver or gold table, add the Flyway migration for that table
first. Do not rely on dbt's default table/view materializations to create it.

## Architecture

- `dbt_project.yml` — project config. Anonymous usage stats are disabled.
- `profiles.yml` — lives in the project directory (not `~/.dbt`). Reads `DB_HOST`, `DB_PORT`,
  `DB_USER`, `DB_PASSWORD`, `DB_DATABASE` with the same defaults as `data_ingestion`. Never
  hard-code connection details here; override the environment variables instead.
- `models/bronze/_sources.yml` — declares `brnz.airport_raw`, `brnz.country_raw` and
  `brnz.continent_raw` as the `brnz` source. All three tables share the same column set (`record_id`, `payload`,
  `data_source`, `inserted_at`), defined once with a YAML anchor. The
  column is `data_source`, not `source` (renamed in Flyway migration `V06`).
- `Dockerfile` — multi-stage build, non-root `app` user, `ENTRYPOINT ["dbt"]`. The Compose
  service supplies the subcommand (`build`). `DBT_PROFILES_DIR` and `DBT_PROJECT_DIR` are set to
  `/app`.

### Adding a bronze table as a source

1. Add the table via a Flyway migration (see `../flyway/AGENTS.md`).
2. Add it under `tables:` in `models/bronze/_sources.yml`, reusing the `*bronze_columns` anchor.

## Standards and conventions

- **Python version and tooling**: Python 3.13, managed with `uv` (`uv sync`, `uv run dbt ...`).
  `dbt-core` does not yet support the 3.14 interpreter that `data_ingestion` uses, so the two
  sub-projects intentionally differ. `dbt-postgres` is pinned to an exact version in
  `pyproject.toml`; `uv.lock` is committed.
- **Versioning**: do not change the `version` in `pyproject.toml`. Releases are versioned at repo
  level in `../VERSION`.
- **Tests**: use `data_tests:` (not the deprecated `tests:` key).
- **Freshness**: bronze is loaded manually or on `docker compose up`, so the freshness threshold
  is a loose 30-day warning. It runs only on `dbt source freshness`, not on `dbt build`.
- **Running locally**: from the repo root, `docker compose up --build dbt` starts Postgres, runs
  the Flyway migrations, then runs `dbt build`. Outside Docker, run `uv run dbt build` from this
  directory with `DB_*` set (`DBT_PROFILES_DIR` defaults to the current directory).
- **`dbt debug`**: the connection check passes, but the `git` check fails inside the Docker image
  because `git` is not installed. It is only needed for `dbt deps` with git-hosted packages.
  Install `git` in the runtime stage if that is ever required.
- **Generated files**: `target/`, `logs/` and `dbt_packages/` are gitignored. Don't commit them.
