# AGENTS.md — flyway

Instructions for AI assistants working in this sub-project. Scope: `flyway/` only. There is no
human-oriented README for this sub-project yet; this file is the only documentation. For how this
sub-project fits into the wider repo see `../AGENTS.md`.

## Purpose

Owns the Postgres schema for the whole repo, applied via Flyway versioned SQL migrations. This is
the single source of truth for database structure — `data_ingestion` (and any future consumer)
reads/writes tables defined here; it never creates or alters schema itself.

## Architecture

- `init/` — the only migration location, mapped to `flyway.toml`'s
  `locations = ["filesystem:/flyway/init"]` (that path is inside the `flyway-init` container; on
  disk it's `flyway/init/`, mounted read-only-in-spirit by `docker-compose.yaml`'s
  `./flyway/init:/flyway/init` volume).
- `init/flyway.toml` — Flyway config. `mixed = true` allows a single migration to mix transactional
  and non-transactional statements. The `[environments.init]` block sets `user = "postgres"` and
  `schemas = ["public"]`; `password` and the `-environment=init` selector are passed on the CLI by
  the `flyway-init` service in `docker-compose.yaml`, not stored here, to keep credentials out of
  version control.
- `init/V<NN>__<Description>.sql` — one file per migration, applied in strictly increasing
  numeric order by Flyway, tracked via Flyway's own schema history table. Current history:
    - `V01` — creates the four medallion schemas: `brnz`, `slvr_l1`, `slvr_l2`, `gold`.
    - `V02`, `V03` — create `brnz.airport_raw` and `brnz.country_raw`, each with a `source TEXT
      NOT NULL DEFAULT 'wikidata'` column.
    - `V04` — drops the `DEFAULT 'wikidata'` on those `source` columns, pushing the responsibility
      for supplying the source onto the caller instead of the schema.
    - `V05` — creates `brnz.continent_raw`, already without a default on `source` (i.e. new tables
      should be created in their final shape when the pattern is already known, not replicate a
      default that a later migration will just drop again).
    - `V06` — renames `source` to `data_source` on all three bronze tables, because `source` is a
      reserved-adjacent PostgreSQL keyword.
    - `V07`, `V08`, `V09` — create `slvr_l1.continent`, `slvr_l1.country` and `slvr_l1.airport`.
      Unlike bronze, `record_id` here is a plain `BIGINT PRIMARY KEY`, not `GENERATED ALWAYS AS
      IDENTITY`: dbt supplies the exact `record_id` of the source bronze row (1:1 lineage), rather
      than Postgres generating an independent value. See `../dbt/AGENTS.md` for how these tables
      are populated.
    - `V10`–`V14` — create `slvr_l2` tables: `airport`, `continent`, `country`,
      `country_continent` (bridge table), and `continent_name_mapping`. These tables store
      deduplicated, normalized entity data. See `../dbt/AGENTS.md` for how they are populated.
    - `V15`–`V18` — create `gold` layer tables: `continent`, `country`, `country_continent`, and
      `airport`. These form the final dimensional model exposed by the `semantic_layer_server` for
      natural language queries.
    - `V19` — creates the four service-specific database roles (`data_ingestion_user`, `dbt_user`,
      `mcp_user`, `dagster_user`) and grants them least-privilege access to their respective
      schemas. Sets up default privileges so future tables automatically inherit the correct
      permissions. See "Database Roles and Permissions" under `../AGENTS.md` for the full
      access control model.
    - `V20` — creates the `dagster` schema for Dagster orchestration metadata (run history, event
      logs) and grants read-write access to `dagster_user`.
    - `V21` — sets the `search_path` for `dagster_user` to prioritize the `dagster` schema,
      allowing Dagster to operate without schema-qualifying every table reference.

## The bronze table shape

Every `brnz.*_raw` table has exactly this shape, and `data_ingestion/src/data_ingestion/db.py`'s
`bronze_table()` hard-codes this same shape in SQLAlchemy Core:

```sql
record_id
BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
payload     JSONB       NOT NULL,
data_source TEXT        NOT NULL,
inserted_at TIMESTAMPTZ NOT NULL DEFAULT now()
```

`payload` deliberately stores the whole entity as JSONB rather than individual typed columns, so
the source schema can evolve without a migration. If you add a new bronze table, match this exact
column set and types unless you have a specific, stated reason to diverge — a mismatch will break
`bronze_table()`/`truncate_and_load()` on the Python side silently (wrong column assumed, not a
type error).

## Standards and conventions

- **View naming**: ALL database views MUST use the `vw_` prefix to distinguish them from physical
  tables. This applies to views in every schema (`brnz`, `slvr_l1`, `slvr_l2`, `gold`). For
  example, a denormalized airport geography view in the gold layer would be named
  `gold.vw_airport_geography`, not `gold.airport_geography`. The `vw_` prefix provides visual
  distinction at a glance between views (virtual, computed on query) and tables (physical,
  persisted storage), which is critical when reasoning about performance, storage, and
  dependencies. When creating a view, use `CREATE VIEW <schema>.vw_<entity> AS ...`.
- **File naming**: `V<NN>__<Description>.sql`, where `<NN>` is a zero-padded, strictly sequential
  integer (`V01`, `V02`, ... `V09`, next is `V10`) and `<Description>` uses
  `Underscore_Separated_Words` describing the change (e.g. `Create_brnz_country_table`,
  `Rename_brnz_source_columns_to_data_source`). Never reuse or renumber an existing version.
- **Append-only history**: never edit a migration that has already been committed/applied.
  Flyway checksums applied migrations and will fail the next `migrate` run on checksum mismatch.
  To change something a past migration did, add a new migration (`ALTER`/follow-up), as `V04` and
  `V06` do for earlier tables.
- **One logical change per migration**: don't bundle unrelated schema changes into one file.
  The existing history keeps "create table", "drop a default", and "rename a column" as separate
  migrations even when touching the same tables.
- **Comment the "why", not the "what"**: every existing migration has a header comment explaining
  the reasoning (e.g. why `payload` is JSONB, why the default was dropped, why `source` was
  renamed). Follow this pattern for new migrations — a reviewer or future agent should be able to
  understand intent without archaeology through later migrations.
- **Schema naming**: use the existing medallion schemas (`brnz`, `slvr_l1`, `slvr_l2`, `gold`) for
  any new table; don't introduce a new top-level schema without a stated reason, and don't create
  tables in `public`.
- **Avoid reserved/ambiguous keywords for identifiers**: see "Identifier naming" under
  `../AGENTS.md`'s Cross-cutting conventions. Concretely for DDL here: don't name a column `name`,
  `source`, `id`, `type`, `date`, or similar generic/keyword-adjacent words — use a
  domain-specific name instead (e.g. `continent_name` not `name`, `data_source` not `source`,
  `continent_id` not `id`), as every table from `V06` onward already does.
- **Keep this in sync with the Python side**: if a migration changes a bronze table's column
  names or types, a matching change is almost certainly needed in
  `../data_ingestion/src/data_ingestion/db.py` (`bronze_table()`) — check `../data_ingestion/AGENTS.md`.
- **Testing a migration locally**: there's no unit-test harness for SQL here; validate by running
  `docker compose up --build` from the repo root and confirming `flyway-init` exits 0 (`docker
  compose logs flyway-init`), then inspecting the resulting schema with `psql` or similar against
  the `postgres` service.
