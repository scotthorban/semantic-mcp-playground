## semantic-mcp-playground

### 1. Description

A fully local, Docker-Compose-managed data pipeline exploring how scraping, orchestration, data modelling,
semantic layers, and MCP servers fit together in practice.

Currently configured:
- A local postgres database with Flyway schema migrations for the bronze medallion layer.
- A `data_ingestion` package (see `data_ingestion/README.md`) that fetches airport, country and
  continent reference data from Wikidata via SPARQL and loads it into the bronze tables. It runs
  as part of `docker compose up`, after the Flyway migrations complete.
- A `dbt` project (see `dbt/AGENTS.md`) that declares the bronze tables as sources and tests them.
  It runs as a one-off `dbt build` service after the Flyway migrations complete. Transformations
  into the silver and gold layers will be added later.

### 2. Local Run

Services are invoked via Docker compose.

```shell
# To start all services (postgres, flyway migrations, then data ingestion and dbt)
docker compose up --build

# To stop all services
docker compose down

# To teardown all services and clean up (requires image re-download)
docker compose down -v --remove-orphans
```

The `fetch-airports`, `fetch-countries` and `fetch-continents` services connect to Postgres using
`DB_*` environment variables (see `docker-compose.yaml`). To point them at a different database
(e.g. an externally hosted one) instead of the local `postgres` service, override those variables
rather than editing the fetchers themselves.
