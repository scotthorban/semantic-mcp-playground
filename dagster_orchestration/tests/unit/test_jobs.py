"""Unit tests for job definitions."""

from dagster_orchestration.jobs import (
    data_ingestion_only,
    dbt_only,
    full_pipeline,
)


class TestJobDefinitions:
    """Test job definitions."""

    def test_full_pipeline_has_correct_name_and_description(self) -> None:
        """Test full_pipeline job has correct name and description."""
        assert full_pipeline.name == "full_pipeline"
        assert (
            full_pipeline.description
            == "Execute complete data pipeline: fetch data from Wikidata, then run dbt transformations"
        )

    def test_data_ingestion_only_has_correct_name_and_description(self) -> None:
        """Test data_ingestion_only job has correct name and description."""
        assert data_ingestion_only.name == "data_ingestion_only"
        assert data_ingestion_only.description == "Execute data fetchers only (continents, countries, airports)"

    def test_dbt_only_has_correct_name_and_description(self) -> None:
        """Test dbt_only job has correct name and description."""
        assert dbt_only.name == "dbt_only"
        assert dbt_only.description == "Execute dbt models only (assumes bronze data already loaded)"
