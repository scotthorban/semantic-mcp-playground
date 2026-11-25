# AGENTS.md — dbt

Instructions for AI assistants working in this sub-project. Scope: `dbt/` only. For how this
sub-project fits into the wider repo see `../AGENTS.md`.

## Purpose

The ELT/ETL layer of the pipeline. dbt reads from the bronze layer (`brnz`) and transforms that
data into the silver (`slvr_l1`, `slvr_l2`) and gold (`gold`) layers. dbt also owns lineage,
through source and model declarations. Today the project declares the bronze tables as sources
and tests them, and has `models/slvr_l1/` models that flatten each bronze table's `payload`
JSONB into typed `slvr_l1` columns (extraction/casting only -- no further normalization). There
are no `slvr_l2`/`gold` models yet.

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

### `models/slvr_l1/` -- flattening bronze payloads

- One model per bronze table (`continent.sql`, `country.sql`, `airport.sql`), each extracting and
  type-casting that table's `payload` JSONB into typed columns, one `slvr_l1` row per bronze
  `record_id`. No deduplication and no further normalization (e.g. splitting WKT coordinates,
  splitting `continent_names`) happens here -- that's `slvr_l2` work.
- **Tags**: every model is tagged `['slvr_l1', 'wikidata']` (via its `config()` block), matching
  the tagging convention `models/bronze/_sources.yml` already uses for the bronze source.
- **Materialization**: every model is configured
  `materialized='incremental', incremental_strategy='append', pre_hook='TRUNCATE TABLE {{ this }}'`.
  This truncates and fully reloads the table on every run (mirroring bronze's own
  truncate-and-reload behaviour) without dbt ever issuing `CREATE`/`DROP` against it, honouring
  the ownership boundary above. **Never run `dbt build --full-refresh` (or `--full-refresh`
  against these models specifically)** -- on an incremental model, `--full-refresh` makes dbt
  attempt to rebuild the relation from scratch, which both violates "dbt never creates schema
  objects" and will fail outright since Flyway, not dbt, owns the table's definition.
- **`inserted_at`**: each `slvr_l1` table has `inserted_at TIMESTAMPTZ NOT NULL DEFAULT now()` in
  its Flyway DDL, but every model also selects `now() AS inserted_at` explicitly. This is required
  because dbt's incremental `append` strategy builds its `INSERT` column list from the *existing
  target table's* columns (via `adapter.get_columns_in_relation`), not just the columns the model
  selects -- relying on the table's own `DEFAULT` silently breaks the insert with a "column does
  not exist" error against the temp relation. The explicit `now()` gives the same "timestamp at
  slvr_l1 load time" semantics the `DEFAULT` would have provided.
- **`record_id`**: carried through unchanged from the source bronze row and used as the primary
  key, giving 1:1 lineage back to `brnz`. It is a plain `BIGINT PRIMARY KEY` in the Flyway DDL,
  not `GENERATED ALWAYS AS IDENTITY` -- dbt supplies the value, Postgres doesn't generate one.
- **Wikidata ID extraction**: `macros/extract_wikidata_id.sql` pulls the numeric QID off the end
  of a Wikidata entity URI (e.g. `.../Q148` -> `148`, cast to `BIGINT`). Reuse this macro for any
  new URI-typed payload field rather than duplicating the regex. Its dbt-docs description and
  argument docs live in `macros/_macros.yml`, not the macro's inline Jinja comment -- dbt docs
  only renders macro descriptions from a `macros:` properties file.
- **Adding a new `slvr_l1` table**: add the Flyway migration first (see `../flyway/AGENTS.md`),
  then add the model under `models/slvr_l1/`, schema/column docs plus `data_tests:` and a
  `unit_tests:` block in `models/slvr_l1/_slvr_l1__models.yml` covering at least one row with
  nulled-out `OPTIONAL` fields.

## Standards and conventions

- **Python version and tooling**: Python 3.13, managed with `uv` (`uv sync`, `uv run dbt ...`).
  `dbt-core` does not yet support the 3.14 interpreter that `data_ingestion` uses, so the two
  sub-projects intentionally differ. `dbt-postgres` is pinned to an exact version in
  `pyproject.toml`; `uv.lock` is committed.
- **Versioning**: do not change the `version` in `pyproject.toml`. Releases are versioned at repo
  level in `../VERSION`.
- **Tests**: use `data_tests:` (not the deprecated `tests:` key).
- **Unit test `expect:` fixture formatting** (`models/slvr_l1/_slvr_l1__models.yml` and any future
  `unit_tests:` blocks): within `expect: rows:` only —
  - Add `_` thousands separators to large integer literals (e.g. `population: 1_400_000_000`,
    `area: 357_022`) for readability. YAML strips underscores before parsing, so this is purely
    cosmetic and never changes the parsed value — verified with PyYAML (what dbt uses here; there
    is no `ruamel.yaml` in this project's venv). Don't apply this to opaque identifiers
    (`record_id`, `*_id` QIDs) — grouping digits only helps with quantities, not IDs.
  - Quote every string scalar (e.g. `data_source: "wikidata"`, not `data_source: wikidata`), even
    though YAML doesn't require it, so that strings and unquoted numeric/null/boolean literals
    stay visually distinct at a glance.
  - Leave `given:` fixture rows alone: the `payload` field there is a quoted JSON string standing
    in for a real Wikidata/SPARQL response, and SPARQL never emits underscore-grouped numbers, so
    reformatting it for readability would reduce its fidelity to real bronze data.
- **Avoid reserved/ambiguous keywords for column aliases**: see "Identifier naming" under
  `../AGENTS.md`'s Cross-cutting conventions. A model's `SELECT ... AS <alias>` has to match a
  column name Flyway already created, so pick that name with the same care as a Flyway migration
  — don't alias a column to `name`, `source`, `id`, `type`, `date`, or similar; use a
  domain-specific name instead (e.g. `AS continent_name`, not `AS name`).
- **Freshness**: bronze is loaded manually or on `docker compose up`, so the freshness threshold
  is a loose 30-day warning. It runs only on `dbt source freshness`, not on `dbt build`.
- **Running locally**: from the repo root, `docker compose up --build dbt` starts Postgres, runs
  the Flyway migrations, then runs `dbt build`. Outside Docker, run `uv run dbt build` from this
  directory with `DB_*` set (`DBT_PROFILES_DIR` defaults to the current directory).
- **`dbt debug`**: the connection check passes, but the `git` check fails inside the Docker image
  because `git` is not installed. It is only needed for `dbt deps` with git-hosted packages.
  Install `git` in the runtime stage if that is ever required.
- **Generated files**: `target/`, `logs/` and `dbt_packages/` are gitignored. Don't commit them.
