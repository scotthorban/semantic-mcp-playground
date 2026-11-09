"""Unit tests for data_ingestion.fetchers.fetch_all."""

from unittest.mock import MagicMock

import pytest

from data_ingestion.fetchers import fetch_airports, fetch_all, fetch_continents, fetch_countries


class TestFetchersOrder:
    """Tests for the FETCHERS registry itself."""

    def test_runs_continents_then_countries_then_airports(self) -> None:
        """Fetchers should be registered in the specific order the user asked for."""
        assert [fetch_continents, fetch_countries, fetch_airports] == fetch_all.FETCHERS


class TestMain:
    """Tests for main()."""

    def test_calls_each_fetcher_main_in_registry_order(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """main() should call every fetcher's main() in the order given by FETCHERS."""
        call_order: list[str] = []
        mock_continents = MagicMock(side_effect=lambda: call_order.append("continents"))
        mock_countries = MagicMock(side_effect=lambda: call_order.append("countries"))
        mock_airports = MagicMock(side_effect=lambda: call_order.append("airports"))

        monkeypatch.setattr(fetch_continents, "main", mock_continents)
        monkeypatch.setattr(fetch_countries, "main", mock_countries)
        monkeypatch.setattr(fetch_airports, "main", mock_airports)

        fetch_all.main()

        assert call_order == ["continents", "countries", "airports"]
        mock_continents.assert_called_once_with()
        mock_countries.assert_called_once_with()
        mock_airports.assert_called_once_with()

    def test_stops_at_first_failure(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """If a fetcher raises, main() should propagate the error and not run later fetchers."""
        mock_continents = MagicMock()
        mock_countries = MagicMock(side_effect=RuntimeError("boom"))
        mock_airports = MagicMock()

        monkeypatch.setattr(fetch_continents, "main", mock_continents)
        monkeypatch.setattr(fetch_countries, "main", mock_countries)
        monkeypatch.setattr(fetch_airports, "main", mock_airports)

        with pytest.raises(RuntimeError, match="boom"):
            fetch_all.main()

        mock_continents.assert_called_once()
        mock_countries.assert_called_once()
        mock_airports.assert_not_called()
