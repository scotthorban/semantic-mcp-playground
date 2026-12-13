## dbt Sub-Project

### 1. Description

A [dbt](https://docs.getdbt.com/) project (`dbt-postgres`) that reads from the bronze layer and, in
future, will transform it into the silver and gold layers. Today it declares the bronze tables (`brnz.airport_raw`,
`brnz.country_raw`, `brnz.continent_raw`) as sources and tests them.

Flyway creates every table. dbt never creates schema objects: it reads from sources and writes
data into tables that Flyway has already created.

### 2. Prerequisites

- [Docker](https://docs.docker.com/get-docker/) with Compose, to run Postgres and the Flyway migrations.
- [uv](https://docs.astral.sh/uv/getting-started/installation/), to install dbt and run it locally. uv downloads Python
  3.13 for you if you don't have it.
- A running database with the bronze tables created and populated. From the repository root:
  ```shell
  docker compose up --build        # postgres, flyway migrations, data ingestion, dbt
  ```
  Leave the stack running so Postgres is reachable on `localhost:5432`. To start only what dbt
  needs, run `docker compose up --build dbt`.

### 3. Installation

```shell
cd dbt
uv sync
```

### 4. Usage

Run these from the `dbt/` directory.

```shell
uv run dbt debug                 # check the database connection
uv run dbt build                 # run all models and tests (what the Compose service runs)
uv run dbt test                  # run only the tests
uv run dbt source freshness      # check how recently each bronze table was loaded
```

Connection settings come from environment variables, so no files need editing to point dbt at
another database:

| Variable      | Default     | Description            |
|---------------|-------------|------------------------|
| `DB_HOST`     | `localhost` | Postgres host          |
| `DB_PORT`     | `5432`      | Postgres port          |
| `DB_USER`     | `postgres`  | Postgres user          |
| `DB_PASSWORD` | `postgres`  | Postgres password      |
| `DB_DATABASE` | `postgres`  | Postgres database name |

`dbt debug` reports a failed `git` check inside the Docker image because git is not installed
there. It is only needed to install git-hosted dbt packages, which this project does not use.

### 5. Viewing the docs and lineage

With the stack running, the docs server can run in Docker, with no local uv install needed:

```shell
docker compose --profile docs up dbt-docs
```

Or, from `dbt/`, run it locally:

```shell
uv run dbt docs generate         # writes target/catalog.json and target/manifest.json
uv run dbt docs serve --port 8080
```

Open http://localhost:8080 and select a table from the left-hand tree. Click the blue lineage
button in the bottom-right corner to see the lineage graph. While there are only sources and no
models, the graph shows the three bronze tables with no connections. Stop the server with Ctrl+C.

### 6. Other useful commands

```shell
uv run dbt ls --resource-type source   # list the sources dbt knows about
uv run dbt ls --select tag:bronze      # select resources by tag
uv run dbt build --select source:brnz.airport_raw+   # one table, plus anything downstream of it
uv run dbt compile                     # render SQL into target/ without running it
```

Where things live:

| Path                         | Purpose                                                                 |
|------------------------------|-------------------------------------------------------------------------|
| `dbt_project.yml`            | Project configuration                                                   |
| `profiles.yml`               | Database connection, read from the `DB_*` variables                     |
| `models/bronze/_sources.yml` | Source declarations, descriptions, tags and tests for the bronze tables |

To add a bronze table, add a Flyway migration first, then add it under `tables:` in
`models/bronze/_sources.yml`.
