# AGENTS.MD — dagster

Instructions for AI assistants working in this sub-project. Scope: `dagster_orchestration/` only. For
human-oriented documentation see `dagster_orchestration/README.md`. For how this sub-project fits into the wider
repo see `../AGENTS.md`.

## Purpose

Orchestrates data ingestion scripts and dbt transformations via Dagster. Provides a web UI for
manual pipeline execution, run history tracking, and error diagnostics. Stores metadata in a
dedicated `dagster` schema within the Postgres database. Runs as multiple database roles depending
on the operation: `dagster_user` for metadata storage, `data_ingestion_user` for fetcher execution,
and `dbt_user` for dbt model execution.

## Architecture

The package follows a modular, testable design with clear separation of concerns. Read these in
dependency order:

- `src/dagster_orchestration/config.py` — Pydantic settings classes for environment-driven
  configuration of database connections (`DbSettings`, `DagsterSettings`), data ingestion
  (`DataIngestionSettings`), and dbt execution (`DbtSettings`). Kept as independent classes:
  *where metadata is stored*, *where fetchers write*, and *where dbt reads/writes* are orthogonal
  concerns. Don't merge them.
- `src/dagster_orchestration/resources.py` — Dagster `ConfigurableResource` for SQLAlchemy database
  engines with connection pooling (pool_size=5, max_overflow=10, pool_pre_ping=True,
  pool_recycle=3600). Matches `semantic_layer_server` pattern.
- `src/dagster_orchestration/assets/data_ingestion.py` — Dagster assets wrapping `data_ingestion`
  fetcher scripts. Each asset executes a fetcher via subprocess with `data_ingestion_user`
  credentials. Sequential dependencies: continents → countries → airports.
- `src/dagster_orchestration/assets/dbt.py` — Dagster-dbt integration using `dagster-dbt` package.
  Automatically discovers dbt models from `dbt/` manifest, creates one Dagster asset per model, and
  respects dbt's ref()/source() dependencies. Supports incremental models (both TRUNCATE and merge
  strategies) without modification.
- `src/dagster_orchestration/jobs.py` — Job definitions grouping assets for execution:
  `full_pipeline` (all assets), `data_ingestion_only` (fetchers only), `dbt_only` (dbt models
  only).
- `src/dagster_orchestration/definitions.py` — Dagster `Definitions` object wiring together assets,
  jobs, and resources. Entry point for Dagster (discovered via `workspace.yaml`).
- `workspace.yaml` — Code location configuration for Dagster webserver. Points to
  `dagster_orchestration` package at `/app`.
- `dagster.yaml` — Storage and launcher configuration for Dagster daemon. Postgres-backed metadata
  storage in `dagster` schema. Telemetry disabled.

### Adding a new data ingestion asset

Follow the existing pattern; don't duplicate subprocess execution logic:

1. Add a new fetcher script in `../data_ingestion/src/data_ingestion/fetchers/` (see
   `../data_ingestion/AGENTS.md`).
2. Add a new asset function in `assets/data_ingestion.py` (copy `fetch_continents_asset` as
   template: subprocess execution with `DataIngestionSettings.env_dict()`).
3. Add `deps=[...]` for sequential dependencies if needed.
4. Add unit tests in `tests/unit/test_data_ingestion_assets.py` (mock subprocess, verify error
   handling).

### Adding a new Dagster job

Add a new job definition in `jobs.py`:

```python
new_job = define_asset_job(
    name="new_job",
    description="Job description",
    selection=AssetSelection.groups("group_name"),  # or AssetSelection.all(), or custom selection
)
```

Register in `definitions.py`:

```python
defs = Definitions(
    assets=all_assets,
    jobs=[full_pipeline, data_ingestion_only, dbt_only, new_job],  # Add new job here
    resources=resources,
)
```

## Standards and conventions

- **Python version**: `>=3.14.6`. Managed with `uv`; always use `uv sync` / `uv run`, not `pip`
  or a manually activated venv.
- **Versioning**: do not change the `version` in `pyproject.toml`. It stays at `0.1.0`. Releases
  are versioned at repo level in the root `../pyproject.toml` file's `project.version` field, which
  is bumped in each PR (see `../AGENTS.md`).
- **Config is env-driven**: never hard-code DB host/credentials or Dagster storage settings in
  code; add new settings as fields on the existing settings classes instead.
- **Docstrings**: Google-style, required on public modules/functions/classes (ruff's `D` rules are
  enabled except `D100`/`D104`). Match the style already used throughout (`Parameters:`/`Returns:`/`Raises:`).
- **Keyword arguments**: prefer calling functions with keyword arguments (`foo(a=b)`) over
  positional arguments (`foo(b)`) wherever possible, including for a function's first/only
  argument. Only use a positional argument where the function genuinely won't work otherwise
  (e.g. `*args`-style signatures, or third-party APIs that are positional-only). This applies to
  calls into this package's own code and to calls into third-party/stdlib APIs that accept
  keywords.
- **Linting/formatting**: `ruff` with `select = ["ALL"]` minus the ignores listed in
  `pyproject.toml`. Line length 120, double quotes, trailing commas kept. Run
  `uv run task lint` / `uv run task format` before considering a change done; don't hand-tune
  style that ruff would otherwise fix.
- **Type checking**: `ty` (`uv run task check-types`). Keep functions fully type-annotated —
  the existing code has no untyped public signatures.
- **Tests**: `pytest` under `tests/unit/`, one test module per source module (`test_<module>.py`).
  Coverage gate is 80% (`--cov-fail-under=80`); run via `uv run task unit` / `uv run task
  coverage`. Mock subprocess execution in data ingestion asset tests (don't execute real fetchers).
- **Test-file lint exceptions**: `tests/**` has relaxed ruff rules (`D`, magic values, asserts,
  private-member access all allowed) — keep new tests consistent with that, don't add docstrings
  to test functions purely to satisfy a lint rule disabled for tests.
- **Commits**: conventional-commit messages are enforced by a pre-commit hook (`conventional-pre-commit`). Use
  `type(scope): subject` form (`feat:`, `fix:`, `chore:`, etc.).
- **Secrets**: `detect-secrets` runs in pre-commit against `.secrets.baseline.json` (tests
  excluded). If a scan flags a new true secret, do not commit it; if it's a false positive, update
  the baseline via `uv run task audit-secrets`, don't hand-edit the baseline JSON.
- **Task runner**: prefer `uv run task <name>` over invoking the underlying tool directly (see
  `pyproject.toml`'s `[tool.taskipy.tasks]` for the full list: `unit`, `coverage`, `check-lint`,
  `lint`, `check-format`, `format`, `check-types`, `badge`, and the aggregate `tests` task). CI runs
  `uv run task tests` on every pull request and before each release, so keep that task passing.
- **Docker image**: multi-stage build (`builder` resolves deps with `uv sync --frozen`, runtime
  stage copies only the built `.venv` and runs as a non-root `app` user). The `CMD` runs
  `dagster dev` to start both webserver and daemon in a single container (suitable for development/
  local deployment). Don't hardcode configuration in the Dockerfile; all config comes from
  environment variables passed by `docker-compose.yaml` or `docker run`.
- **README badges** (`docs/img/*.svg`) are generated by `uv run task badge` from test/coverage/
  lint/type-check reports — don't hand-edit the SVGs.

## Relationship to other sub-projects

- **flyway**: creates the `dagster` schema and `dagster_user` role that this service uses for
  metadata storage. Flyway migration `V20__Create_dagster_schema.sql` must complete before Dagster
  starts.
- **data_ingestion**: this service executes `data_ingestion` fetcher scripts via subprocess. The
  assets in `assets/data_ingestion.py` wrap those fetchers but don't duplicate their logic.
- **dbt**: this service discovers dbt models from the `dbt/` project manifest and executes them via
  `dagster-dbt` integration. The dbt project is mounted as a read-only volume in docker-compose.

The Dagster service depends on `flyway-init` completing successfully (enforced via `depends_on` in
`docker-compose.yaml`), not just on `postgres` being healthy, to ensure the `dagster` schema exists
before the service starts.
