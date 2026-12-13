# Multi-stage build for Dagster orchestration service
# Stage 1: Builder - resolve dependencies with uv
FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim AS builder

WORKDIR /app

# Install git for common-py dependency
RUN apt-get update && apt-get install -y git && rm -rf /var/lib/apt/lists/*

# Copy dagster_orchestration project files for uv sync
COPY dagster_orchestration/README.md dagster_orchestration/pyproject.toml dagster_orchestration/uv.lock ./

# Copy dagster_orchestration source code (needed for package installation)
COPY dagster_orchestration/src ./src

# Sync dependencies and install the package (excluding dev dependencies)
RUN uv sync --frozen --no-dev

# Install data_ingestion dependencies into the venv
# Copy the full data_ingestion project to allow uv to resolve dependencies from pyproject.toml
COPY data_ingestion/pyproject.toml data_ingestion/uv.lock /tmp/data_ingestion/
COPY data_ingestion/README.md /tmp/data_ingestion/
COPY data_ingestion/src /tmp/data_ingestion/src

# Install data_ingestion package and all its dependencies (including common-py from git)
# This installs the package into dagster's venv, but since the source is volume-mounted,
# the runtime will use the mounted version
WORKDIR /tmp/data_ingestion
RUN uv pip install --python /app/.venv/bin/python .

# Return to app directory
WORKDIR /app

# Stage 2: Runtime - minimal image with built venv
FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim

WORKDIR /app

# Create non-root user
RUN groupadd -r app && useradd -r -g app app

# Create logs directory with correct ownership
RUN mkdir -p /app/logs && chown -R app:app /app/logs

# Copy virtual environment from builder
COPY --from=builder --chown=app:app /app/.venv /app/.venv

# Copy dagster_orchestration source code and configuration (but not .venv which exists from builder)
COPY --chown=app:app dagster_orchestration/src ./src
COPY --chown=app:app dagster_orchestration/workspace.yaml dagster_orchestration/dagster.yaml dagster_orchestration/README.md ./

# Switch to non-root user
USER app

# Add venv to PATH
ENV PATH="/app/.venv/bin:$PATH"

# Add data_ingestion source to PYTHONPATH (mounted at runtime from volume)
ENV PYTHONPATH="/data_ingestion/src:$PYTHONPATH"

# Set Dagster home directory
ENV DAGSTER_HOME="/app"

# Expose Dagster webserver port
EXPOSE 3000

# Run Dagster webserver and daemon via `dagster dev`
# This is suitable for development and local deployment
# For production, separate webserver and daemon into different containers
CMD ["dagster", "dev", "-h", "0.0.0.0", "-p", "3000"]
