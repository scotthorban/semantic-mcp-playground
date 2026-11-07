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
