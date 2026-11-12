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

| Version | Description                                                  |
|---------|--------------------------------------------------------------|
| `V01`   | Create the `brnz`, `slvr_l1`, `slvr_l2` and `gold` schemas   |
| `V02`   | Create `brnz.airport_raw`                                    |
| `V03`   | Create `brnz.country_raw`                                    |
| `V04`   | Drop the `DEFAULT 'wikidata'` on the bronze `source` columns |
| `V05`   | Create `brnz.continent_raw`                                  |
| `V06`   | Rename the bronze tables' `source` column to `data_source`   |

Every bronze (`*_raw`) table shares the same column layout: an identity primary key, a JSONB
`payload` column (so the source data's shape can evolve without a migration), a `data_source`
label, and an `inserted_at` timestamp.

### 3. Usage

Migrations are applied automatically as part of the repository's Docker Compose stack: the
`flyway-init` service runs `flyway migrate` against the `postgres` service once it's healthy, and
`data-ingestion` waits for `flyway-init` to complete successfully before it starts.

```shell
# From the repository root
docker compose up --build

# Inspect migration output for just this service
docker compose logs flyway-init
```

To add a new migration, add a new `V<NN>__<Description>.sql` file to `init/` with the next version
number — never edit a migration that has already been applied.
