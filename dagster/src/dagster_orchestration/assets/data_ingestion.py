"""Dagster assets for data ingestion fetchers.

This module defines Dagster assets that wrap the data_ingestion package's
fetcher scripts. Each asset executes a fetcher via subprocess with the
data_ingestion_user database role.

Assets execute in sequence: continents → countries → airports

Asset keys are structured to match dbt source definitions (brnz/continent_raw, etc.)
so that dagster-dbt can correctly resolve dependencies between ingestion and dbt models.
"""

import subprocess
import sys

from dagster import AssetExecutionContext, AssetKey, Output, asset

from dagster_orchestration.config import DataIngestionSettings


@asset(
    key=AssetKey(["brnz", "continent_raw"]),
    description="Fetch continent reference data from Wikidata into brnz.continent_raw",
    group_name="data_ingestion",
    compute_kind="python",
)
def fetch_continents_asset(context: AssetExecutionContext) -> Output[None]:
    """Execute the fetch_continents script from data_ingestion package.

    Runs data_ingestion.fetchers.fetch_continents via subprocess with
    data_ingestion_user database credentials. Fetches continent data from
    Wikidata SPARQL endpoint and loads into brnz.continent_raw table.

    Args:
        context: Dagster asset execution context for logging and resources

    Returns:
        Output with None value (asset success indicated by not raising)

    Raises:
        RuntimeError: If subprocess exits with non-zero code
    """
    context.log.info("Starting continent data fetch from Wikidata")

    # Load data ingestion settings from environment
    settings = DataIngestionSettings()

    # Execute data_ingestion console script with subprocess
    result = subprocess.run(
        [sys.executable, "-m", "data_ingestion.fetchers.fetch_continents"],
        env=settings.env_dict(),
        capture_output=True,
        text=True,
        check=False,
    )

    if result.returncode != 0:
        context.log.error(f"Continent fetch failed: {result.stderr}")
        msg = f"fetch_continents failed with exit code {result.returncode}: {result.stderr}"
        raise RuntimeError(msg)

    context.log.info("Continent fetch completed successfully")
    if result.stdout:
        context.log.info(f"Output: {result.stdout}")

    return Output(value=None)


@asset(
    key=AssetKey(["brnz", "country_raw"]),
    description="Fetch country reference data from Wikidata into brnz.country_raw",
    group_name="data_ingestion",
    compute_kind="python",
    deps=[AssetKey(["brnz", "continent_raw"])],
)
def fetch_countries_asset(context: AssetExecutionContext) -> Output[None]:
    """Execute the fetch_countries script from data_ingestion package.

    Runs data_ingestion.fetchers.fetch_countries via subprocess with
    data_ingestion_user database credentials. Fetches country data from
    Wikidata SPARQL endpoint and loads into brnz.country_raw table.

    Depends on fetch_continents completing successfully (sequential dependency).

    Args:
        context: Dagster asset execution context for logging and resources

    Returns:
        Output with None value (asset success indicated by not raising)

    Raises:
        RuntimeError: If subprocess exits with non-zero code
    """
    context.log.info("Starting country data fetch from Wikidata")

    # Load data ingestion settings from environment
    settings = DataIngestionSettings()

    # Execute data_ingestion console script with subprocess
    result = subprocess.run(
        [sys.executable, "-m", "data_ingestion.fetchers.fetch_countries"],
        env=settings.env_dict(),
        capture_output=True,
        text=True,
        check=False,
    )

    if result.returncode != 0:
        context.log.error(f"Country fetch failed: {result.stderr}")
        msg = f"fetch_countries failed with exit code {result.returncode}: {result.stderr}"
        raise RuntimeError(msg)

    context.log.info("Country fetch completed successfully")
    if result.stdout:
        context.log.info(f"Output: {result.stdout}")

    return Output(value=None)


@asset(
    key=AssetKey(["brnz", "airport_raw"]),
    description="Fetch airport reference data from Wikidata into brnz.airport_raw",
    group_name="data_ingestion",
    compute_kind="python",
    deps=[AssetKey(["brnz", "country_raw"])],
)
def fetch_airports_asset(context: AssetExecutionContext) -> Output[None]:
    """Execute the fetch_airports script from data_ingestion package.

    Runs data_ingestion.fetchers.fetch_airports via subprocess with
    data_ingestion_user database credentials. Fetches airport data from
    Wikidata SPARQL endpoint and loads into brnz.airport_raw table.

    Depends on fetch_countries completing successfully (sequential dependency).

    Args:
        context: Dagster asset execution context for logging and resources

    Returns:
        Output with None value (asset success indicated by not raising)

    Raises:
        RuntimeError: If subprocess exits with non-zero code
    """
    context.log.info("Starting airport data fetch from Wikidata")

    # Load data ingestion settings from environment
    settings = DataIngestionSettings()

    # Execute data_ingestion console script with subprocess
    result = subprocess.run(
        [sys.executable, "-m", "data_ingestion.fetchers.fetch_airports"],
        env=settings.env_dict(),
        capture_output=True,
        text=True,
        check=False,
    )

    if result.returncode != 0:
        context.log.error(f"Airport fetch failed: {result.stderr}")
        msg = f"fetch_airports failed with exit code {result.returncode}: {result.stderr}"
        raise RuntimeError(msg)

    context.log.info("Airport fetch completed successfully")
    if result.stdout:
        context.log.info(f"Output: {result.stdout}")

    return Output(value=None)
