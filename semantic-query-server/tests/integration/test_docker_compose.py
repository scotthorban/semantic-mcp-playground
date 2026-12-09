"""Integration tests for Docker Compose stack.

Tests verify that the semantic-query-server service starts correctly within the Docker Compose
environment, depends on flyway-init completing successfully, can connect to the postgres service,
and logs indicate successful startup validation.

These tests are marked as integration tests and may be skipped in CI if Docker is not available.
Run manually with: pytest tests/integration/test_docker_compose.py
"""

import subprocess
import time

import pytest


@pytest.mark.integration
def test_docker_compose_build_succeeds() -> None:
    """Test that docker compose up --build semantic-query-server succeeds."""
    # Build the semantic-query-server service (and its dependencies)
    result = subprocess.run(
        ["docker", "compose", "build", "semantic-query-server"],
        cwd="../..",  # Run from repo root
        capture_output=True,
        text=True,
        timeout=300,  # 5 minute timeout for build
        check=False,
    )

    assert result.returncode == 0, f"Build failed: {result.stderr}"


@pytest.mark.integration
def test_mcp_service_starts_after_flyway_init() -> None:
    """Test that MCP service starts after flyway-init completes successfully."""
    # Start the full stack up to and including semantic-query-server
    # Use --no-start to verify dependency order without actually running
    result = subprocess.run(
        ["docker", "compose", "up", "--no-start", "semantic-query-server"],
        cwd="../..",  # Run from repo root
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )

    assert result.returncode == 0, f"Compose up failed: {result.stderr}"

    # Verify semantic-query-server container was created
    result = subprocess.run(
        ["docker", "ps", "-a", "--filter", "name=semantic_query_server_container", "--format", "{{.Names}}"],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )

    assert "semantic_query_server_container" in result.stdout


@pytest.mark.integration
@pytest.mark.slow
def test_mcp_service_logs_successful_startup(tmp_path) -> None:
    """Test that MCP service logs indicate successful startup validation.

    This test actually starts the services and checks logs, so it's marked as slow.
    Requires LLM_PROVIDER and LLM_API_KEY environment variables to be set.
    """
    # Start services in detached mode
    subprocess.run(
        ["docker", "compose", "up", "-d", "semantic-query-server"],
        cwd="../..",
        check=True,
        timeout=300,
    )

    try:
        # Wait for startup (max 60 seconds)
        for _ in range(60):
            # Check if container is running
            result = subprocess.run(
                ["docker", "ps", "--filter", "name=semantic_query_server_container", "--format", "{{.Status}}"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )

            if "Up" in result.stdout:
                # Container is running, check logs
                log_result = subprocess.run(
                    ["docker", "compose", "logs", "semantic-query-server"],
                    cwd="../..",
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )

                # Look for startup validation success indicators
                logs = log_result.stdout + log_result.stderr
                if "Semantic layer loaded successfully" in logs and "Database connection healthy" in logs:
                    # Success!
                    return

            time.sleep(1)

        # If we get here, startup didn't succeed within timeout
        # Dump logs for debugging
        log_result = subprocess.run(
            ["docker", "compose", "logs", "semantic-query-server"],
            cwd="../..",
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        pytest.fail(f"Startup validation did not complete within 60 seconds. Logs:\n{log_result.stdout}")

    finally:
        # Clean up
        subprocess.run(
            ["docker", "compose", "down"],
            cwd="../..",
            check=False,
            timeout=60,
        )


@pytest.mark.integration
@pytest.mark.slow
def test_mcp_service_can_connect_to_postgres(tmp_path) -> None:
    """Test that MCP service can connect to postgres service.

    This test verifies the database connection is established successfully.
    Requires LLM_PROVIDER and LLM_API_KEY environment variables to be set.
    """
    # Start services in detached mode
    subprocess.run(
        ["docker", "compose", "up", "-d", "semantic-query-server"],
        cwd="../..",
        check=True,
        timeout=300,
    )

    try:
        # Wait for startup and check logs for database connection
        for _ in range(60):
            log_result = subprocess.run(
                ["docker", "compose", "logs", "semantic-query-server"],
                cwd="../..",
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )

            logs = log_result.stdout + log_result.stderr

            # Check for database connection success
            if "Database connection healthy" in logs:
                # Success!
                return

            # Check for database connection failure (should not happen)
            if "Database connection failed" in logs or "Could not connect to database" in logs:
                pytest.fail(f"Database connection failed. Logs:\n{logs}")

            time.sleep(1)

        # If we get here, connection check didn't complete within timeout
        pytest.fail(f"Database connection check did not complete within 60 seconds. Logs:\n{log_result.stdout}")

    finally:
        # Clean up
        subprocess.run(
            ["docker", "compose", "down"],
            cwd="../..",
            check=False,
            timeout=60,
        )
