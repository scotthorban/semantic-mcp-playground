# Dagster Orchestration Service

Dagster-based orchestration service for the semantic-mcp-playground data pipeline.

## Features

- **Manual Pipeline Execution**: Trigger data ingestion and dbt transformations via web UI
- **Run History**: Track pipeline execution history with timestamps, duration, and status
- **Error Diagnostics**: View detailed error messages and stack traces for failed runs
- **Retry Capabilities**: Re-execute failed assets without re-running successful upstream dependencies
- **Asset Lineage**: Visualize data flow from bronze → silver → gold layers

## Architecture

- **Assets**: Dagster assets wrap data_ingestion fetcher scripts and dbt models
- **Jobs**: Pre-defined jobs for full pipeline, data ingestion only, and dbt only
- **Resources**: Database connections for different service roles (data_ingestion_user, dbt_user)
- **Storage**: Postgres-backed metadata storage in `dagster` schema

## Usage

### Starting the Service

```shell
docker compose up --build dagster
```

Access the Dagster UI at http://localhost:3000

### Manual Pipeline Execution

1. Navigate to "Assets" in the sidebar
2. Click "Materialize all" to execute the full pipeline
3. Monitor execution in real-time
4. View run history in "Runs" tab

### Re-executing Failed Runs

1. Navigate to the failed run in "Runs" tab
2. Click "Re-execute from failure" to resume from the failed asset
3. Or click "Re-execute" to start the full run from scratch

## Development

### Setup

```shell
uv sync
uv run task tests
```

### Running Locally

```shell
uv run dagster dev
```

## Future Enhancements

- **Scheduled Runs**: Add Dagster schedules for automatic daily/weekly pipeline execution
- **Sensors**: Monitor bronze layer for new data and trigger dbt transformations automatically
- **Partitioned Assets**: Support date-based partitioning for incremental data loads
