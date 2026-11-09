"""Unit tests for the thin per-dataset fetcher scripts in data_ingestion.fetchers.

Each script should only be responsible for naming its query file, table and source, delegating
all actual work to run_fetch_pipeline(). These tests assert exactly that wiring.
"""

from types import ModuleType
from unittest.mock import MagicMock

import pytest

from data_ingestion.fetchers import fetch_airports, fetch_continents, fetch_countries

FETCHER_MODULES = [fetch_airports, fetch_countries, fetch_continents]


@pytest.mark.parametrize("fetcher_module", FETCHER_MODULES, ids=lambda m: m.__name__)
class TestFetcherScripts:
    """Parametrized tests shared by every fetcher script."""

    def test_main_delegates_to_run_fetch_pipeline(
        self, fetcher_module: ModuleType, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """main() should call run_fetch_pipeline with this script's query path, table and source."""
        mock_run_fetch_pipeline = MagicMock()
        monkeypatch.setattr(f"{fetcher_module.__name__}.run_fetch_pipeline", mock_run_fetch_pipeline)

        fetcher_module.main()

        mock_run_fetch_pipeline.assert_called_once_with(
            query_path=fetcher_module.QUERY_PATH,
            table_name=fetcher_module.TABLE_NAME,
            source=fetcher_module.SOURCE,
        )

    def test_query_path_points_to_an_existing_rq_file(self, fetcher_module: ModuleType) -> None:
        """QUERY_PATH should resolve to an actual .rq file shipped alongside the package."""
        assert fetcher_module.QUERY_PATH.exists()
        assert fetcher_module.QUERY_PATH.suffix == ".rq"

    def test_source_is_wikidata(self, fetcher_module: ModuleType) -> None:
        """Every current fetcher pulls from Wikidata."""
        assert fetcher_module.SOURCE == "wikidata"
