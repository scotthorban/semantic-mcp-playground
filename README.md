## semantic-mcp-playground

### 1. Description

A fully local, Docker-Compose-managed data pipeline exploring how scraping, orchestration, data modelling,
semantic layers, and MCP servers fit together in practice.

Currently, only the postgres database and flyway schema migration is configured.

### 2. Local Run

Services are invoked via Docker compose.

```shell
# To start all services
docker compose up

# To stop all services
docker compose down

# To teardown all services and clean up (requires image re-download)
docker compose down -v --remove-orphans
```
