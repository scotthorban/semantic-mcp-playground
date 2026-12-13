## Flyway Sub-Project

### 1. Description

SQL schema migrations for the project's Postgres database, applied with
[Flyway](https://flywaydb.org/). Defines the medallion-architecture schemas (`brnz`, `slvr_l1`,
`slvr_l2`, `gold`) and the bronze (`brnz`) tables that the `data_ingestion` package (see
`data_ingestion/README.md`) loads Wikidata reference data into.

### 2. Structure

```
flyway/
└── init/
    ├── flyway.toml           # Flyway config: migration location, environment, schemas
    └── V<NN>__<Description>.sql   # versioned migrations, applied in order
```

Each migration file is named `V<NN>__<Description>.sql`, where `<NN>` is a strictly increasing
version number. Flyway tracks which versions have already been applied and only runs new ones, in
order, on every `migrate`.

Current migration history:

| Version     | Description                                                                                                   |
|-------------|---------------------------------------------------------------------------------------------------------------|
| `V01`       | Create the `brnz`, `slvr_l1`, `slvr_l2` and `gold` schemas                                                    |
| `V02`       | Create `brnz.airport_raw`                                                                                     |
| `V03`       | Create `brnz.country_raw`                                                                                     |
| `V04`       | Drop the `DEFAULT 'wikidata'` on the bronze `source` columns                                                  |
| `V05`       | Create `brnz.continent_raw`                                                                                   |
| `V06`       | Rename the bronze tables' `source` column to `data_source`                                                    |
| `V07`–`V09` | Create `slvr_l1.continent`, `slvr_l1.country`, and `slvr_l1.airport` tables                                   |
| `V10`–`V14` | Create `slvr_l2` tables: `airport`, `continent`, `country`, `country_continent`, and `continent_name_mapping` |
| `V15`–`V18` | Create `gold` layer tables: `continent`, `country`, `country_continent`, and `airport`                        |
| `V19`       | Create service-specific database roles and grant least-privilege permissions                                  |
| `V20`       | Create `dagster` schema for orchestration metadata                                                            |
| `V21`       | Set `search_path` for `dagster_user` role                                                                     |

### Bronze Layer

Every bronze (`*_raw`) table shares the same column layout: an identity primary key, a JSONB
`payload` column (so the source data's shape can evolve without a migration), a `data_source`
label, and an `inserted_at` timestamp.

```sql
record_id
BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
payload     JSONB       NOT NULL,
data_source TEXT        NOT NULL,
inserted_at TIMESTAMPTZ NOT NULL DEFAULT now()
```

### Silver and Gold Layers

The `slvr_l1` layer flattens and type-casts the JSONB `payload` from bronze tables. The `slvr_l2`
layer contains deduplicated, normalized entity tables and bridge tables for many-to-many
relationships. The `gold` layer provides the final dimensional model used by the
`semantic_layer_server` for natural language queries.

### Database Roles and Permissions

The database uses a least-privilege role-based access control model with four service-specific roles:

- **`data_ingestion_user`** — read-write access to `brnz` schema only
- **`dbt_user`** — read-only access to `brnz`, read-write access to `slvr_l1`, `slvr_l2`, and `gold`
- **`dagster_user`** — read-write access to `dagster` schema only
- **`mcp_user`** — read-only access to `gold` schema (tables and views)

Flyway runs as the `postgres` superuser for schema DDL and migrations. Each service role has only
the permissions it requires; default privileges ensure future tables automatically inherit the
correct permissions.

### 3. Usage

Migrations are applied automatically as part of the repository's Docker Compose stack: the
`flyway-init` service runs `flyway migrate` against the `postgres` service once it's healthy.
Other services (`dagster`, `dbt-docs`, `semantic_layer_server`) wait for `flyway-init` to complete
successfully before they start, ensuring the schema is fully initialized.

```shell
# From the repository root
docker compose up --build

# Inspect migration output for just this service
docker compose logs flyway-init
```

To add a new migration, add a new `V<NN>__<Description>.sql` file to `init/` with the next version
number — never edit a migration that has already been applied.

### 4. Important Conventions

- **View naming**: ALL database views MUST use the `vw_` prefix to distinguish them from physical
  tables (e.g., `gold.vw_airport_geography`, not `gold.airport_geography`).

- **Identifier naming**: Avoid PostgreSQL reserved or built-in keywords when naming tables,
  columns, or SQL aliases. Use domain-specific names (e.g., `continent_name` not `name`,
  `data_source` not `source`, `continent_id` not `id`). See the main `AGENTS.md` for the full
  identifier naming convention.

- **Append-only history**: Never edit a migration that has already been committed/applied. Flyway
  checksums applied migrations and will fail on mismatch. To change something from a past
  migration, add a new migration with `ALTER` statements.

For more detailed conventions and standards, see `AGENTS.md` in this directory.
