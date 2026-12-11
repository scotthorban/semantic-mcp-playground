"""Unit tests for data ingestion assets."""

from unittest.mock import Mock, patch

import pytest
from dagster import Output, build_asset_context

from dagster_orchestration.assets.data_ingestion import (
    fetch_airports_asset,
    fetch_continents_asset,
    fetch_countries_asset,
)


class TestFetchContinentsAsset:
    """Test fetch_continents asset."""

    @patch("dagster_orchestration.assets.data_ingestion.subprocess.run")
    @patch("dagster_orchestration.assets.data_ingestion.DataIngestionSettings")
    def test_successful_execution(self, mock_settings_class, mock_run) -> None:
        """Test successful continent fetch execution."""
        # Mock settings
        mock_settings = Mock()
        mock_settings.env_dict.return_value = {
            "DB_HOST": "postgres",
            "DB_PORT": "5432",
            "DB_USER": "data_ingestion_user",
            "DB_PASSWORD": "data_ingestion_user",
            "DB_DATABASE": "postgres",
        }
        mock_settings_class.return_value = mock_settings

        # Mock subprocess success
        mock_result = Mock()
        mock_result.returncode = 0
        mock_result.stdout = "Fetched 7 continents"
        mock_result.stderr = ""
        mock_run.return_value = mock_result

        # Execute asset
        context = build_asset_context()
        output = fetch_continents_asset(context=context)

        # Verify subprocess called correctly
        mock_run.assert_called_once()
        call_args = mock_run.call_args
        assert call_args.kwargs["env"] == mock_settings.env_dict.return_value
        assert call_args.kwargs["capture_output"] is True
        assert call_args.kwargs["text"] is True
        assert call_args.kwargs["check"] is False

        # Verify output
        assert isinstance(output, Output)
        assert output.value is None

    @patch("dagster_orchestration.assets.data_ingestion.subprocess.run")
    @patch("dagster_orchestration.assets.data_ingestion.DataIngestionSettings")
    def test_failed_execution(self, mock_settings_class, mock_run) -> None:
        """Test failed continent fetch raises RuntimeError."""
        # Mock settings
        mock_settings = Mock()
        mock_settings.env_dict.return_value = {}
        mock_settings_class.return_value = mock_settings

        # Mock subprocess failure
        mock_result = Mock()
        mock_result.returncode = 1
        mock_result.stdout = ""
        mock_result.stderr = "Connection error"
        mock_run.return_value = mock_result

        # Execute asset and expect RuntimeError
        context = build_asset_context()
        with pytest.raises(RuntimeError, match="fetch_continents failed with exit code 1"):
            fetch_continents_asset(context=context)


class TestFetchCountriesAsset:
    """Test fetch_countries asset."""

    @patch("dagster_orchestration.assets.data_ingestion.subprocess.run")
    @patch("dagster_orchestration.assets.data_ingestion.DataIngestionSettings")
    def test_successful_execution(self, mock_settings_class, mock_run) -> None:
        """Test successful country fetch execution."""
        # Mock settings
        mock_settings = Mock()
        mock_settings.env_dict.return_value = {
            "DB_HOST": "postgres",
            "DB_PORT": "5432",
            "DB_USER": "data_ingestion_user",
            "DB_PASSWORD": "data_ingestion_user",
            "DB_DATABASE": "postgres",
        }
        mock_settings_class.return_value = mock_settings

        # Mock subprocess success
        mock_result = Mock()
        mock_result.returncode = 0
        mock_result.stdout = "Fetched 195 countries"
        mock_result.stderr = ""
        mock_run.return_value = mock_result

        # Execute asset
        context = build_asset_context()
        output = fetch_countries_asset(context=context)

        # Verify subprocess called correctly
        mock_run.assert_called_once()
        assert isinstance(output, Output)
        assert output.value is None

    @patch("dagster_orchestration.assets.data_ingestion.subprocess.run")
    @patch("dagster_orchestration.assets.data_ingestion.DataIngestionSettings")
    def test_failed_execution(self, mock_settings_class, mock_run) -> None:
        """Test failed country fetch raises RuntimeError."""
        # Mock settings
        mock_settings = Mock()
        mock_settings.env_dict.return_value = {}
        mock_settings_class.return_value = mock_settings

        # Mock subprocess failure
        mock_result = Mock()
        mock_result.returncode = 1
        mock_result.stdout = ""
        mock_result.stderr = "Timeout error"
        mock_run.return_value = mock_result

        # Execute asset and expect RuntimeError
        context = build_asset_context()
        with pytest.raises(RuntimeError, match="fetch_countries failed with exit code 1"):
            fetch_countries_asset(context=context)


class TestFetchAirportsAsset:
    """Test fetch_airports asset."""

    @patch("dagster_orchestration.assets.data_ingestion.subprocess.run")
    @patch("dagster_orchestration.assets.data_ingestion.DataIngestionSettings")
    def test_successful_execution(self, mock_settings_class, mock_run) -> None:
        """Test successful airport fetch execution."""
        # Mock settings
        mock_settings = Mock()
        mock_settings.env_dict.return_value = {
            "DB_HOST": "postgres",
            "DB_PORT": "5432",
            "DB_USER": "data_ingestion_user",
            "DB_PASSWORD": "data_ingestion_user",
            "DB_DATABASE": "postgres",
        }
        mock_settings_class.return_value = mock_settings

        # Mock subprocess success
        mock_result = Mock()
        mock_result.returncode = 0
        mock_result.stdout = "Fetched 1000 airports"
        mock_result.stderr = ""
        mock_run.return_value = mock_result

        # Execute asset
        context = build_asset_context()
        output = fetch_airports_asset(context=context)

        # Verify subprocess called correctly
        mock_run.assert_called_once()
        assert isinstance(output, Output)
        assert output.value is None

    @patch("dagster_orchestration.assets.data_ingestion.subprocess.run")
    @patch("dagster_orchestration.assets.data_ingestion.DataIngestionSettings")
    def test_failed_execution(self, mock_settings_class, mock_run) -> None:
        """Test failed airport fetch raises RuntimeError."""
        # Mock settings
        mock_settings = Mock()
        mock_settings.env_dict.return_value = {}
        mock_settings_class.return_value = mock_settings

        # Mock subprocess failure
        mock_result = Mock()
        mock_result.returncode = 1
        mock_result.stdout = ""
        mock_result.stderr = "Database error"
        mock_run.return_value = mock_result

        # Execute asset and expect RuntimeError
        context = build_asset_context()
        with pytest.raises(RuntimeError, match="fetch_airports failed with exit code 1"):
            fetch_airports_asset(context=context)
