# semantic-mcp-playground

## 1. Description

A fully local, Docker-Compose-managed data pipeline exploring how scraping, orchestration, data modelling,
semantic layers, and MCP servers fit together. The pipeline implements a medallion architecture (bronze → silver → gold)
and exposes the gold layer through a FastMCP-based natural language query interface.

### Architecture Overview

```mermaid
graph TB
    WIKIDATA[Wikidata<br/>SPARQL API]
    CLIENT[AI Assistant<br/>MCP Client]

    subgraph "Docker Compose Stack"
        DAGSTER[Dagster Orchestration<br/>Web UI :3000<br/>Pipeline execution & monitoring]
        DBT_DOCS[dbt Documentation<br/>:8080<br/>Model docs & lineage]
        MCP[Semantic Layer Server<br/>FastMCP :8000<br/>Natural language queries]
        DB[(PostgreSQL<br/>Medallion Architecture<br/>Bronze → Silver → Gold)]
    end

    WIKIDATA -->|Fetch reference data| DAGSTER
    DAGSTER -->|Ingest & transform| DB
    DB -.->|Documents| DBT_DOCS
    CLIENT <-->|MCP protocol| MCP
    MCP -->|Query gold layer| DB

    classDef external fill:#FF6B6B,stroke:#fff,stroke-width:2px,color:#fff
    classDef service fill:#50C878,stroke:#fff,stroke-width:2px,color:#fff
    classDef database fill:#326CE5,stroke:#fff,stroke-width:2px,color:#fff

    class WIKIDATA,CLIENT external
    class DAGSTER,DBT_DOCS,MCP service
    class DB database
```

### Components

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

See `AGENTS.md` for detailed architecture documentation and sub-project `README.md` files for component-specific
details.

## 2. Local Run

### 2.1 Pre-requisites

Ensure the following software is installed for running the playground locally:

- [Docker](https://www.docker.com/) (Desktop or CLI)
- [git](https://git-scm.com/)
- An AI assistant with the ability to connect to MCP servers

For development, also install the following:

- [uv](https://docs.astral.sh/uv/getting-started/installation/)

### 2.2 Start All Services via Docker Compose

```shell
# Start all services (postgres, migrations, Dagster, dbt-docs, semantic layer server)
docker compose up --build

# Stop all services
docker compose down

# Full teardown (removes volumes)
docker compose down -v --remove-orphans
```

The initialisation of the postgres database will occur automatically, as will the flyway migrations. From there, the
following services are available via localhost:

- **Dagster UI**: http://localhost:3000 — trigger and monitor data pipelines
- **dbt Docs**: http://localhost:8080 — browse data model documentation and lineage
- **Semantic Layer Server**: http://localhost:8000 — MCP server for natural language queries

### 2.3 Execute Pipeline via Dagster UI

To populate the database tables:

1. Open the Dagster UI at http://localhost:3000
2. Navigate to "Lineage" in the sidebar
3. Click the "Materialize all" button in the top right corner to execute the full pipeline, or
4. Right-click individual assets or groups and click "Materialize"

The pipeline executes in dependency order:

- `fetch_continents` → `fetch_countries` → `fetch_airports` (populate bronze layer)
- dbt models (transform bronze → silver → gold layers)

Run history, logs, and error details are visible in the Dagster UI.

## 2.4. Connecting an AI Assistant to the Semantic Layer Server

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

See this project's pre-configured mcp server for Kiro at [mcp.json](.kiro/settings/mcp.json). Other AI assistants will
require different configuration to connect to the MCP server.

An example prompt to query the data model might be:

> Use the connected MCP server to tell me which European countries have the top 5 most airports.

The AI assistant will call the `get_schema` tool via MCP, its LLM will translate the user's query from natural language
to SQL, then the AI assistant will call the `execute_sql` tool via MCP to obtain the results.

See `semantic_layer_server/README.md` for detailed configuration options and examples.

## 3. Development

### 3.1 Initialisation

Use uv to create virtual environments within each of the python-managed subprojects:

```shell
# Dagster initial setup
cd dagster_orchestration
uv venv --python 3.14
uv run task tests
cd ..

# Data Ingestion initial setup
cd data_ingestion
uv venv --python 3.14
uv run task tests
cd ..

# dbt initial setup
cd dbt
uv venv --python 3.13
dbt build # Will fail if dagster materializations have not loaded data to bronze tables
cd ..

# Semantic Layer Server setup
cd semantic_layer_server
uv venv --python 3.14
uv run task tests
cd ..

# Parent uv project setup
uv venv --python 3.14
# Install prek pre-commit hooks
uv run task install-hooks
uv run task test-all
```

### 3.2 Agentic development

The top-level project and subprojects are set up for agentic development following the [agents.md](https://agents.md/)
manifesto. Many AI assistants will load these steering instructions as context automatically.

For [Kiro](https://kiro.dev/) IDE or CLI users, a custom [developer](.kiro/agents/developer.json) agent will
be automatically available within this workspace. This agent comes with a pre-defined set of permissions for agentic
development and explicitly loads all `AGENTS.md` files to ensure full project context is provided.

See the `AGENTS.md` and `README.md` files within each subproject for a more detailed explanation of each subproject.

### 3.3 GitHub

If a new feature, task or bug is required, open an issue
with [GitHub issues](https://github.com/scotthorban/semantic-mcp-playground/issues). Once the issue has been created,
use the "create a branch" option then follow the instructions.

When development for the issue is complete, raise a GitHub Pull Request with the target branch set to `main` and review
all code before merging. 
