## Data Ingestion Sub-Project

![](data_ingestion/docs/img/python.svg)
![](data_ingestion/docs/img/unittest.svg)
![](data_ingestion/docs/img/coverage.svg)
![](data_ingestion/docs/img/ruff.svg)
![](data_ingestion/docs/img/ty.svg)
![](data_ingestion/docs/img/release.svg)

### 1. Description

Utilities to fetch data from various sources such as wikidata and ingest them into the semantic mcp playground db.

### 2. Installation

```shell
# Install dependencies using uv
uv sync --all-extras

# Install pre-commit hooks
uv run task install-hooks

# View other uv tasks
uv run task --list
```

### 3. Usage

Three fetchers pull reference data from Wikidata's public SPARQL endpoint and load it into the
bronze layer (`brnz.airport_raw`, `brnz.country_raw`, `brnz.continent_raw`), truncating and
reloading each table on every run. Each can be run individually:

```shell
uv run fetch-continents
uv run fetch-countries
uv run fetch-airports
```

Or all together, in sequence within a single process, via `fetch-all`:

```shell
uv run fetch-all
```

Each fetcher is a thin script (`src/data_ingestion/fetchers/`) built on a shared, reusable
pipeline (`sparql_client.py` + `models.py` + `db.py` + `pipeline.py`), so adding a new Wikidata
dataset means adding a `.rq` query, a ~10-line fetcher script, and one entry to the `FETCHERS`
list in `fetch_all.py` — not duplicating fetch/parse/load logic or adding a new Docker Compose
service.

Configuration is environment-driven (via `pydantic-settings`), so no code changes are needed to
point at a different database:

| Variable                         | Default                             | Description                                      |
|----------------------------------|-------------------------------------|--------------------------------------------------|
| `DB_HOST`                        | `localhost`                         | Postgres host                                    |
| `DB_PORT`                        | `5432`                              | Postgres port                                    |
| `DB_USER`                        | `postgres`                          | Postgres user                                    |
| `DB_PASSWORD`                    | `postgres`                          | Postgres password                                |
| `DB_DATABASE`                    | `postgres`                          | Postgres database name                           |
| `WIKIDATA_ENDPOINT_URL`          | `https://query.wikidata.org/sparql` | SPARQL endpoint to query                         |
| `WIKIDATA_TIMEOUT_SECONDS`       | `30.0`                              | Per-request HTTP timeout                         |
| `WIKIDATA_RETRY_ATTEMPTS`        | `3`                                 | Max attempts per query, with exponential backoff |
| `WIKIDATA_RETRY_BACKOFF_SECONDS` | `1.0`                               | Base backoff delay between retries               |

When run via `docker compose up` at the repository root, a single `fetch-all` service runs all
three fetchers in sequence (continents, then countries, then airports) once the Flyway migrations
complete.
