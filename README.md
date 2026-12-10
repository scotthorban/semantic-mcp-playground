## semantic-mcp-playground

### 1. Description

A fully local, Docker-Compose-managed data pipeline exploring how scraping, orchestration, data modelling,
semantic layers, and MCP servers fit together. The pipeline implements a medallion architecture
(bronze → silver → gold) and exposes the gold layer through a FastMCP-based natural language query interface.

**Components:**
- **Postgres database** with Flyway-managed schema migrations for all medallion layers (bronze, silver, gold)
- **Dagster orchestration** (Python 3.14.6): Dagster-based service providing manual pipeline execution via
  web UI. Coordinates data ingestion fetchers and dbt transformations with run history tracking and retry
  capabilities
- **data_ingestion** package (Python 3.14.6): Fetches airport, country, and continent reference data from
  Wikidata via SPARQL and loads it into bronze tables. Executed via Dagster assets.
- **dbt project** (Python 3.13): Transforms bronze data through silver layers (`slvr_l1`, `slvr_l2`) into
  the gold dimensional model (continents, countries, airports, relationships). Executed via Dagster-dbt
  integration.
- **dbt docs** (Python 3.13): Web interface for browsing dbt model documentation and lineage
- **semantic_layer_server** (Python 3.14.6): FastMCP-based Model Context Protocol server that validates
  and executes SQL queries against the gold layer. MCP clients use their own LLM to generate SQL based on
  semantic layer context (supports any MCP client: Kiro, Claude Desktop, etc.)

See `AGENTS.md` for detailed architecture documentation and sub-project `README.md` files for component-specific details.

### 2. Local Run

```shell
# Start all services (postgres, migrations, Dagster, dbt-docs, semantic layer server)
docker compose up --build

# Stop all services
docker compose down

# Full teardown (removes volumes)
docker compose down -v --remove-orphans
```

After startup, access:
- **Dagster UI**: http://localhost:3000 — trigger and monitor data pipelines
- **dbt Docs**: http://localhost:8080 — browse data model documentation
- **Semantic Layer Server**: http://localhost:8000 — MCP server for natural language queries

### 3. Manual Pipeline Execution

The data pipeline no longer runs automatically on startup. To populate the database:

1. Open the Dagster UI at http://localhost:3000
2. Navigate to "Assets" in the sidebar
3. Click "Materialize all" to execute the full pipeline, or
4. Select individual assets (fetchers or dbt models) and click "Materialize"

The pipeline executes in dependency order:
- `fetch_continents` → `fetch_countries` → `fetch_airports` (populate bronze layer)
- dbt models (transform bronze → silver → gold layers)

Run history, logs, and error details are visible in the Dagster UI.

### 4. Connecting an AI Assistant to the Semantic Layer Server

The semantic layer server runs as a stdio-based FastMCP server. To connect an AI assistant:

**Prerequisites:**
- The full pipeline must be running: `docker compose up --build` completes successfully

**Using Kiro or other MCP clients:**

The semantic layer server follows a bring-your-own-LLM (BYOLLM) architecture:

1. The MCP client calls `get_schema()` to retrieve the semantic layer (entities, columns, relationships)
2. The client's own LLM generates SQL based on the user's question and semantic layer context
3. The client calls `execute_sql(sql="...")` with the generated SQL
4. The server validates the SQL (no DDL/DML, single SELECT only) and executes it
5. Results are returned to the client

**Available MCP tools:**
- `execute_sql(sql: str)` — Validates and executes SQL provided by the client
- `get_schema()` — Returns semantic layer schema (entities, relationships, measures)

**Example MCP client configuration:**

```json
{
  "mcpServers": {
    "semantic-layer": {
      "command": "docker",
      "args": [
        "run",
        "--rm",
        "-i",
        "--network", "semantic-mcp-playground_default",
        "-e", "DB_HOST=postgres",
        "-e", "DB_PORT=5432",
        "-e", "DB_USER=mcp_user",
        "-e", "DB_PASSWORD=mcp_user",
        "-e", "DB_DATABASE=postgres",
        "semantic-mcp-playground-semantic_layer_server"
      ]
    }
  }
}
```

See `semantic_layer_server/README.md` for detailed configuration options and examples.
