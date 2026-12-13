# AGENTS.md — data_ingestion

Instructions for AI assistants working in this sub-project. Scope: `data_ingestion/` only. For
human-oriented documentation see `data_ingestion/README.md`. For how this sub-project fits into
the wider repo see `../AGENTS.md`.

## Purpose

Fetches reference data from external sources (currently Wikidata, via its public SPARQL endpoint)
and loads it into the Postgres bronze layer (`brnz` schema) created by the `flyway` migrations.
Every fetcher does a full truncate-and-reload of its target table on each run; there is no
incremental/append logic.

The service runs as the `data_ingestion_user` database role, which has read-write access to the
`brnz` schema only (least-privilege). It cannot access silver or gold layers. See `../AGENTS.md`
for the full database role model.

## Architecture

The package follows a shared-pipeline-plus-thin-fetchers design. Read these in dependency order:

- `src/data_ingestion/config.py` — `DbSettings` (`DB_*` env vars) and `WikidataSettings`
  (`WIKIDATA_*` env vars), both `pydantic-settings`. Kept as two independent classes on purpose:
  *where data is written* is orthogonal to *how the source is queried*. Don't merge them.
- `src/data_ingestion/sparql_client.py` — generic SPARQL client. Knows nothing about airports,
  countries, or continents. `run_query()` wraps `requests.get` with `tenacity` retry/backoff on
  transient failures: timeouts, connection errors, HTTP 429/500/502/503/504, and
  `json.JSONDecodeError` (Wikidata's public endpoint sometimes aborts an expensive query mid-stream
  with a truncated HTTP 200 body — this is treated as retryable, not fatal). JSON is parsed with
  `strict=False` because some Wikidata labels contain raw control characters.
- `src/data_ingestion/models.py` — Pydantic models for the generic SPARQL 1.1 Query Results JSON
  Format (the W3C-standard response envelope: `head`/`results`/`bindings`), not per-dataset
  models. `flatten_bindings()` reduces typed bindings to plain `{var: value}` dicts for storage.
- `src/data_ingestion/db.py` — SQLAlchemy Core only, no ORM. `bronze_table()` builds the one
  `Table` shape shared by every bronze table (`record_id`, `payload` JSONB, `data_source`,
  `inserted_at`). `truncate_and_load()` truncates and bulk-inserts inside a single transaction.
- `src/data_ingestion/pipeline.py` — `run_fetch_pipeline()` wires the above together: load a
  `.rq` file, run it, flatten the bindings, truncate-and-load into a named bronze table. This is
  the one place fetch/parse/load logic lives.
- `src/data_ingestion/fetchers/` — one ~10-line script per dataset (`fetch_airports.py`,
  `fetch_countries.py`, `fetch_continents.py`), each just supplying a query path, table name, and
  source label to `run_fetch_pipeline()`. `fetch_all.py` runs every fetcher module listed in its
  `FETCHERS` list, in order, within a single process.
- `src/data_ingestion/sparql_queries/*.rq` — the actual SPARQL queries, one per dataset.
- `definitions.py` — `PROJECT_ROOT_DIR` constant, nothing else. Keep repo-root-relative path
  logic here, not scattered across modules.

### Adding a new Wikidata dataset

Follow the existing pattern; do not duplicate fetch/parse/load logic or add a new Docker Compose
service:

1. Add a `.rq` query file under `sparql_queries/`.
2. Add a thin fetcher script under `fetchers/` (copy `fetch_continents.py` as a template: define
   `QUERY_PATH`, `TABLE_NAME`, `SOURCE`, and a `main()` calling `run_fetch_pipeline`).
3. Add a `[project.scripts]` entry in `pyproject.toml` (`fetch-<name> = "data_ingestion.fetchers.fetch_<name>:main"`).
4. Append the new module to the `FETCHERS` list in `fetch_all.py`.
5. Add the corresponding bronze table via a new Flyway migration in `../flyway/init/` (see
   `../flyway/AGENTS.md`), matching the existing `record_id`/`payload`/`data_source`/`inserted_at`
   column shape that `bronze_table()` assumes.

### Logging

Uses `common_py.logger.get_logger` — an external dependency (`common-py`, pinned via a git
revision in `[tool.uv.sources]` in `pyproject.toml`). Use this logger, not `logging.getLogger` or
`print`, for consistency with the rest of the package.

## Standards and conventions

- **Python version**: `>=3.14.6`. Managed with `uv`; always use `uv sync` / `uv run`, not `pip`
  or a manually activated venv.
- **Versioning**: do not change the `version` in `pyproject.toml`. It stays at `0.1.0`. Releases
  are versioned at repo level in the root `../pyproject.toml` file's `project.version` field, which
  is bumped in each PR (see `../AGENTS.md`).
- **No ORM**: use SQLAlchemy Core via `db.py`'s `bronze_table()`/`truncate_and_load()` helpers for
  any new bronze table rather than hand-rolling a new table class.
- **Config is env-driven**: never hard-code DB host/credentials or SPARQL endpoint settings in
  code; add new settings as fields on `DbSettings`/`WikidataSettings` instead.
- **Docstrings**: Google-style, required on public modules/functions/classes (ruff's `D` rules are
  enabled except `D100`/`D104`). Match the style already used throughout (`Parameters:`/`Returns:`/`Raises:`).
- **Keyword arguments**: prefer calling functions with keyword arguments (`foo(a=b)`) over
  positional arguments (`foo(b)`) wherever possible, including for a function's first/only
  argument. Only use a positional argument where the function genuinely won't work otherwise
  (e.g. `*args`-style signatures, or third-party APIs that are positional-only). This applies to
  calls into this package's own code and to calls into third-party/stdlib APIs that accept
  keywords.
- **Linting/formatting**: `ruff` with `select = ["ALL"]` minus the ignores listed in
  `pyproject.toml`. Line length 120, double quotes, 120-char lines, trailing commas kept. Run
  `uv run task lint` / `uv run task format` before considering a change done; don't hand-tune
  style that ruff would otherwise fix.
- **Type checking**: `ty` (`uv run task check-types`). Keep functions fully type-annotated —
  the existing code has no untyped public signatures.
- **Tests**: `pytest` under `tests/unit/`, one test module per source module (`test_<module>.py`). Coverage gate is 80%
  (`--cov-fail-under=80`); run via
  `uv run task unit` / `uv run task coverage`. `requests-mock` is the established way to stub
  HTTP calls to the SPARQL endpoint — don't hit the real Wikidata endpoint from tests.
- **Test-file lint exceptions**: `tests/**` has relaxed ruff rules (`D`, magic values, asserts,
  private-member access all allowed) — keep new tests consistent with that, don't add docstrings
  to test functions purely to satisfy a lint rule disabled for tests.
- **Commits**: conventional-commit messages are enforced by a pre-commit hook (`conventional-pre-commit`). Use
  `type(scope): subject` form (`feat:`, `fix:`, `chore:`, etc.).
- **Secrets**: `detect-secrets` runs in pre-commit against `.secrets.baseline.json`
  (tests excluded). If a scan flags a new true secret, do not commit it; if it's a false
  positive, update the baseline via `uv run task audit-secrets`, don't hand-edit the baseline JSON.
- **Task runner**: prefer `uv run task <name>` over invoking the underlying tool directly (see
  `pyproject.toml`'s `[tool.taskipy.tasks]` for the full list: `unit`, `coverage`, `check-lint`,
  `lint`, `check-format`, `format`, `check-types`, `badge`, and the aggregate `tests` task). CI runs
  `uv run task tests` on every pull request and before each release (`../.github/workflows/data-ingestion-tests.yaml`),
  so keep that task passing.
- **Docker image**: multi-stage build (`builder` resolves deps with `uv sync --frozen`, runtime
  stage copies only the built `.venv` and runs as a non-root `app` user). There is no default
  `CMD` — the console script to run (`fetch-airports`, `fetch-countries`, `fetch-continents`,
  `fetch-all`) is supplied by the caller (Compose service or `docker run`). Don't bake a default
  command into the image.
- **README badges** (`docs/img/*.svg`) are generated by `uv run task badge` from test/coverage/
  lint/type-check reports — don't hand-edit the SVGs.
