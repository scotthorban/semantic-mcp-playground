# syntax=docker/dockerfile:1

# --- Builder stage -----------------------------------------------------------------------------
# Resolves and installs dependencies (and the project itself, non-editable) into a venv that gets
# copied into the slim runtime image below, so build tools and caches never ship in the final image.
FROM python:3.14-slim AS builder

# Install git for cloning git-based dependencies during uv sync
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.11.27 /uv /uvx /bin/

ENV UV_PYTHON_DOWNLOADS=0 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_DEV=1

WORKDIR /app

# Install dependencies first, separately from the project source, so this layer is cached across
# builds as long as uv.lock doesn't change.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --frozen --no-install-project --no-editable

COPY . /app

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-editable

# --- Runtime stage -------------------------------------------------------------------------------
FROM python:3.14-slim

RUN groupadd --system app && useradd --system --gid app --uid 1000 --create-home app

COPY --from=builder --chown=app:app /app/.venv /app/.venv
COPY --from=builder --chown=app:app /app/src /app/src
COPY --from=builder --chown=app:app /app/semantic_layer.yaml /app/semantic_layer.yaml

ENV PATH="/app/.venv/bin:$PATH"

USER app
WORKDIR /app

# Default command runs the FastMCP server
CMD ["python", "-m", "semantic_layer.server"]
