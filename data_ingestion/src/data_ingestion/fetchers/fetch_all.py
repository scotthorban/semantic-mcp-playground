"""Runs every Wikidata fetcher in sequence, within a single process.

This exists so that a growing number of fetchers doesn't require a growing number of Docker
Compose services (one per fetcher, each needing its own depends_on chain): adding a new dataset
means adding one entry to FETCHERS below, not editing docker-compose.yaml or the Dockerfile.

Each fetcher listed here remains independently runnable on its own (e.g. `uv run fetch-airports`,
or as a standalone task in a future orchestrator such as Airflow) -- this module only adds a thin
composition layer on top, it doesn't replace them.
"""

from types import ModuleType

from common_py.logger import get_logger

from data_ingestion.fetchers import fetch_airports, fetch_continents, fetch_countries

logger = get_logger(name=__name__)

FETCHERS: list[ModuleType] = [fetch_continents, fetch_countries, fetch_airports]
"""Fetcher modules to run, in order. Append new fetcher modules here to include them."""


def main() -> None:
    """Entry point: run every fetcher in FETCHERS, in order, stopping at the first failure."""
    for module in FETCHERS:
        logger.info("Running %s", module.__name__)
        module.main()


if __name__ == "__main__":
    main()
