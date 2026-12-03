# AGENTS.md — dbt

Instructions for AI assistants working in this sub-project. Scope: `dbt/` only. For how this
sub-project fits into the wider repo see `../AGENTS.md`.

## Purpose

The ELT/ETL layer of the pipeline. dbt reads from the bronze layer (`brnz`) and transforms that
data into the silver (`slvr_l1`, `slvr_l2`) and gold (`gold`) layers. dbt also owns lineage,
through source and model declarations. Today the project declares the bronze tables as sources
and tests them, has `models/slvr_l1/` models that flatten each bronze table's `payload` JSONB
into typed `slvr_l1` columns (extraction/casting only -- no further normalization), and has a
first `models/slvr_l2/` model (`slvr_l2_airport`) that deduplicates and further normalizes a
`slvr_l1` model's output. There are no `gold` models yet, and `slvr_l1`/`slvr_l2` for `continent`
and `country` are still pending.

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
- `packages.yml`/`package-lock.yml` — third-party dbt package dependencies, currently
  `dbt-labs/dbt_utils` (pinned to an exact version, matching this project's exact-pin
  convention). Installed via `dbt deps`, baked into the Docker image at build time (see
  `Dockerfile` below) rather than fetched at container start.
- `macros/generate_schema_name.sql` — overrides dbt's default schema-naming behaviour so a
  model's `config(schema=...)` is used exactly, instead of being concatenated onto the target's
  default schema. Required for any model materializing outside `slvr_l1` (the default schema in
  `profiles.yml`) — see "Layer-prefixed model naming" below.
- `Dockerfile` — multi-stage build, non-root `app` user, `ENTRYPOINT ["dbt"]`. The Compose
  service supplies the subcommand (`build`). `DBT_PROFILES_DIR` and `DBT_PROJECT_DIR` are set to
  `/app`. Runs `dbt deps` during the image build (as the `app` user, after `COPY`), so
  `dbt_packages/` is present without a runtime network dependency.

### Adding a bronze table as a source

1. Add the table via a Flyway migration (see `../flyway/AGENTS.md`).
2. Add it under `tables:` in `models/bronze/_sources.yml`, reusing the `*bronze_columns` anchor.

### `models/slvr_l1/` and `models/slvr_l2/` -- flattening, deduplicating and normalizing

- One model per bronze table in `models/slvr_l1/` (`continent.sql`, `country.sql`,
  `slvr_l1_airport.sql`), each extracting and type-casting that table's `payload` JSONB into
  typed columns, one `slvr_l1` row per bronze `record_id`. `models/slvr_l2/` models (currently
  just `slvr_l2_airport.sql`) build on a `slvr_l1` model's output to deduplicate and/or further
  normalize it (e.g. splitting WKT coordinates into `longitude`/`latitude`) into one row per
  business entity.
- **Tags**: every model is tagged with its layer plus `'wikidata'` (via its `config()` block),
  e.g. `['slvr_l1', 'wikidata']` or `['slvr_l2', 'wikidata']`, matching the tagging convention
  `models/bronze/_sources.yml` already uses for the bronze source.
- **Materialization**: every model is configured
  `materialized='incremental', incremental_strategy='append', pre_hook='TRUNCATE TABLE {{ this }}'`.
  This truncates and fully reloads the table on every run (mirroring bronze's own
  truncate-and-reload behaviour) without dbt ever issuing `CREATE`/`DROP` against it, honouring
  the ownership boundary above. **Never run `dbt build --full-refresh` (or `--full-refresh`
  against these models specifically)** -- on an incremental model, `--full-refresh` makes dbt
  attempt to rebuild the relation from scratch, which both violates "dbt never creates schema
  objects" and will fail outright since Flyway, not dbt, owns the table's definition.
- **`inserted_at`**: each `slvr_l1`/`slvr_l2` table has `inserted_at TIMESTAMPTZ NOT NULL
  DEFAULT now()` in its Flyway DDL, but every model also selects `now() AS inserted_at`
  explicitly. This is required because dbt's incremental `append` strategy builds its `INSERT`
  column list from the *existing target table's* columns (via `adapter.get_columns_in_relation`),
  not just the columns the model selects -- relying on the table's own `DEFAULT` silently breaks
  the insert with a "column does not exist" error against the temp relation. The explicit `now()`
  gives the same "timestamp at load time" semantics the `DEFAULT` would have provided.
- **`record_id`** (`slvr_l1` only): carried through unchanged from the source bronze row and used
  as the primary key, giving 1:1 lineage back to `brnz`. It is a plain `BIGINT PRIMARY KEY` in the
  Flyway DDL, not `GENERATED ALWAYS AS IDENTITY` -- dbt supplies the value, Postgres doesn't
  generate one. A `slvr_l2` model that deduplicates multiple `slvr_l1` rows down to one per
  business entity typically drops `record_id` entirely and uses the entity's own business key
  (e.g. `airport_id`) as the primary key instead, since `record_id` stops identifying a unique
  row once rows are collapsed -- see `slvr_l2_airport.sql`.
- **Layer-prefixed model naming**: dbt model names must be unique across the whole project, not
  just per-folder (`ref()` resolves by name regardless of directory). Any entity that has a model
  in more than one medallion layer must therefore prefix its model name (and file name) with that
  layer, e.g. `slvr_l1_airport.sql`/`slvr_l2_airport.sql` for the `airport` entity, or
  `slvr_l1_continent.sql`/`slvr_l2_continent.sql` for the `continent` entity. This is why both
  `airport` and `continent` use this convention today, while `country` does not -- `country`
  hasn't been migrated to this convention yet, since it doesn't have a `slvr_l2` counterpart yet
  (pending follow-up work).
  - **`alias`**: every layer-prefixed model sets `config(alias='<entity>')` (e.g.
    `alias='airport'`) so the physical Postgres relation stays the plain entity name Flyway
    created (`slvr_l1.airport`, `slvr_l2.airport`) -- the layer prefix exists only in the dbt
    model name/file, for `ref()` and docs-lineage disambiguation. The alias is visible explicitly
    in dbt docs' relation details, not hidden.
  - **`schema`**: any model materializing outside the profile's default schema (`slvr_l1`, per
    `profiles.yml`) must set `config(schema='<schema>')`, e.g. `schema='slvr_l2'`. This only
    resolves to the schema given, rather than being concatenated onto the default
    (`slvr_l1_slvr_l2`, which doesn't exist), because of the `generate_schema_name` macro
    override in `macros/generate_schema_name.sql` -- don't remove or bypass that macro while any
    model relies on a non-default `schema`.

### Reference data models

- `slvr_l2_continent_name_mapping`: A reference data model that maps source continent names (as
  they appear in Wikidata/slvr_l1.country.continent_names) to canonical continent names (as they
  exist in slvr_l2.continent). Most mappings are identity mappings (e.g., "Africa" -> "Africa"),
  but some handle Wikidata subcategories (e.g., "Insular Oceania" -> "Oceania").
- The mapping data is hard-coded in the model file as a SELECT...FROM VALUES statement (8 rows).
- To add or update a mapping: edit `models/slvr_l2/slvr_l2_continent_name_mapping.sql`, add a new
  VALUES row, and run `dbt build`.
- Dependency chain: `slvr_l2_continent` (populated) → `slvr_l2_continent_name_mapping` (FK
  validated) → `slvr_l2_country_continent` (joins both).
- The model truncates and reloads on every run (no versioning/history).

- **Wikidata ID extraction**: `macros/extract_wikidata_id.sql` pulls the numeric QID off the end
  of a Wikidata entity URI (e.g. `.../Q148` -> `148`, cast to `BIGINT`). Reuse this macro for any
  new URI-typed payload field rather than duplicating the regex. Its dbt-docs description and
  argument docs live in `macros/_macros.yml`, not the macro's inline Jinja comment -- dbt docs
  only renders macro descriptions from a `macros:` properties file.
- **WKT point parsing**: `macros/parse_wkt_point_longitude.sql` and
  `macros/parse_wkt_point_latitude.sql` split a raw WKT `"Point(lon lat)"` string (as stored in
  `slvr_l1_airport.coordinates`) into typed decimal-degree columns, using the same
  `SUBSTRING(... FROM 'pattern')` idiom as `extract_wikidata_id`. Reuse these for any other
  WKT-point-typed field rather than duplicating the regex.
- **Significant-figure rounding**: `macros/round_to_sig_figs.sql` rounds a numeric value to N
  significant figures for readability of large numbers (e.g. population: 1,234,567,890 ->
  1,235,000,000 for 4 sig figs), using logarithmic scaling. Handles NULL/zero/negative inputs
  defensively (see the macro's inline comment). Used by `slvr_l2_continent.sql` to round
  `population`.
- **Adding a new `slvr_l1` or `slvr_l2` model**: add the Flyway migration first (see
  `../flyway/AGENTS.md`), then the model, with the naming/`alias`/`schema` conventions above
  applied if the entity already has a model in another layer, plus schema/column docs,
  `data_tests:` and a `unit_tests:` block in that layer's `_<layer>__models.yml` covering at
  least one row with nulled-out `OPTIONAL` fields (for `slvr_l1`) or a dedup/edge-case fixture
  (for `slvr_l2`).

## Standards and conventions

- **Python version and tooling**: Python 3.13, managed with `uv` (`uv sync`, `uv run dbt ...`).
  `dbt-core` does not yet support the 3.14 interpreter that `data_ingestion` uses, so the two
  sub-projects intentionally differ. `dbt-postgres` is pinned to an exact version in
  `pyproject.toml`; `uv.lock` is committed.
- **Versioning**: do not change the `version` in `pyproject.toml`. Releases are versioned at repo
  level in `../VERSION`.
- **Tests**: use `data_tests:` (not the deprecated `tests:` key).
- **Unit test `expect:` fixture formatting** (`models/slvr_l1/_slvr_l1__models.yml`,
  `models/slvr_l2/_slvr_l2__models.yml`, and any future `unit_tests:` blocks): within
  `expect: rows:` only —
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
  because `git` is not installed. This doesn't block `dbt deps`: `dbt-labs/dbt_utils` (see
  `packages.yml`) installs from dbt Hub over HTTPS, not git. `git` is only needed for `dbt deps`
  with git-hosted packages — install it in the runtime stage if that's ever required.
- **Generated files**: `target/`, `logs/` and `dbt_packages/` are gitignored. Don't commit them.
