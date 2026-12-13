# syntax=docker/dockerfile:1

# --- Builder stage -----------------------------------------------------------------------------
# Installs dependencies into a venv that gets copied into the slim runtime image below, so build
# tools and caches never ship in the final image.
FROM python:3.13-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.11.27 /uv /uvx /bin/

ENV UV_PYTHON_DOWNLOADS=0 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_DEV=1

WORKDIR /app

# This project is a dbt project, not an installable package, so only dependencies are installed.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --frozen --no-install-project --no-editable

# --- Runtime stage -------------------------------------------------------------------------------
FROM python:3.13-slim

RUN groupadd --system app && useradd --system --gid app --create-home app

COPY --from=builder --chown=app:app /app/.venv /app/.venv
COPY --chown=app:app . /app

ENV PATH="/app/.venv/bin:$PATH" \
    DBT_PROFILES_DIR=/app \
    DBT_PROJECT_DIR=/app

USER app
WORKDIR /app

# Fetches packages (e.g. dbt-labs/dbt_utils, see packages.yml) at build time rather than at
# container start, so running the stack doesn't need network access on every `docker compose up`.
# dbt Hub packages are fetched over HTTPS, not git, so this doesn't require installing git here.
RUN dbt deps

# The Compose service (or `docker run <image> <args>`) supplies the dbt subcommand, e.g. `build`.
ENTRYPOINT ["dbt"]
