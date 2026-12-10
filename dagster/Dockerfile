# Multi-stage build for Dagster orchestration service
# Stage 1: Builder - resolve dependencies with uv
FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim AS builder

WORKDIR /app

# Install git for common-py dependency
RUN apt-get update && apt-get install -y git && rm -rf /var/lib/apt/lists/*

# Copy all necessary files for uv sync
COPY README.md pyproject.toml uv.lock ./

# Copy source code (needed for package installation)
COPY src ./src

# Sync dependencies and install the package (excluding dev dependencies)
RUN uv sync --frozen --no-dev

# Stage 2: Runtime - minimal image with built venv
FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim

WORKDIR /app

# Create non-root user
RUN groupadd -r app && useradd -r -g app app

# Copy virtual environment from builder
COPY --from=builder --chown=app:app /app/.venv /app/.venv

# Copy source code and configuration
COPY --chown=app:app . .

# Switch to non-root user
USER app

# Add venv to PATH
ENV PATH="/app/.venv/bin:$PATH"

# Set Dagster home directory
ENV DAGSTER_HOME="/app"

# Expose Dagster webserver port
EXPOSE 3000

# Run Dagster webserver and daemon via `dagster dev`
# This is suitable for development and local deployment
# For production, separate webserver and daemon into different containers
CMD ["dagster", "dev", "-h", "0.0.0.0", "-p", "3000"]
