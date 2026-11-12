"""Unit tests for data_ingestion.pipeline."""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from data_ingestion.models import SparqlResponse
from data_ingestion.pipeline import run_fetch_pipeline

SAMPLE_RESPONSE = SparqlResponse.model_validate(
    obj={
        "head": {"vars": ["continent"]},
        "results": {
            "bindings": [
                {"continent": {"type": "uri", "value": "http://www.wikidata.org/entity/Q15"}},
                {"continent": {"type": "uri", "value": "http://www.wikidata.org/entity/Q46"}},
            ],
        },
    },
)


@pytest.fixture
def mocked_pipeline_dependencies(monkeypatch: pytest.MonkeyPatch) -> dict[str, MagicMock]:
    """Patch every collaborator run_fetch_pipeline calls, so no real I/O happens."""
    mock_load_query = MagicMock(return_value="SELECT ?continent WHERE { ... }")
    mock_run_query = MagicMock(return_value=SAMPLE_RESPONSE)
    mock_engine = MagicMock(name="engine")
    mock_create_db_engine = MagicMock(return_value=mock_engine)
    mock_table = MagicMock(name="table", schema="brnz", name_="continent_raw")
    mock_bronze_table = MagicMock(return_value=mock_table)
    mock_truncate_and_load = MagicMock(return_value=2)

    monkeypatch.setattr("data_ingestion.pipeline.load_query", mock_load_query)
    monkeypatch.setattr("data_ingestion.pipeline.run_query", mock_run_query)
    monkeypatch.setattr("data_ingestion.pipeline.create_db_engine", mock_create_db_engine)
    monkeypatch.setattr("data_ingestion.pipeline.bronze_table", mock_bronze_table)
    monkeypatch.setattr("data_ingestion.pipeline.truncate_and_load", mock_truncate_and_load)

    return {
        "load_query": mock_load_query,
        "run_query": mock_run_query,
        "create_db_engine": mock_create_db_engine,
        "bronze_table": mock_bronze_table,
        "truncate_and_load": mock_truncate_and_load,
        "engine": mock_engine,
        "table": mock_table,
    }


class TestRunFetchPipeline:
    """Tests for run_fetch_pipeline()."""

    def test_calls_collaborators_in_order_with_expected_arguments(
        self, mocked_pipeline_dependencies: dict[str, MagicMock], tmp_path: Path
    ) -> None:
        """The pipeline should load the query, run it, flatten results, then truncate-and-load."""
        query_path = tmp_path / "fetch_continents.rq"

        run_fetch_pipeline(query_path=query_path, table_name="continent_raw", source="wikidata")

        mocked_pipeline_dependencies["load_query"].assert_called_once_with(path=query_path)
        mocked_pipeline_dependencies["run_query"].assert_called_once_with(
            query="SELECT ?continent WHERE { ... }", settings=None
        )
        mocked_pipeline_dependencies["bronze_table"].assert_called_once_with(name="continent_raw")
        mocked_pipeline_dependencies["create_db_engine"].assert_called_once_with(settings=None)

        truncate_call = mocked_pipeline_dependencies["truncate_and_load"]
        truncate_call.assert_called_once()
        call_args = truncate_call.call_args
        assert call_args.kwargs["engine"] is mocked_pipeline_dependencies["engine"]
        assert call_args.kwargs["table"] is mocked_pipeline_dependencies["table"]
        assert call_args.kwargs["rows"] == [
            {"continent": "http://www.wikidata.org/entity/Q15"},
            {"continent": "http://www.wikidata.org/entity/Q46"},
        ]
        assert call_args.kwargs["source"] == "wikidata"

    def test_returns_row_count_from_truncate_and_load(
        self,
        mocked_pipeline_dependencies: dict[str, MagicMock],  # noqa: ARG002
        tmp_path: Path,
    ) -> None:
        """The pipeline should return whatever row count truncate_and_load reports."""
        result = run_fetch_pipeline(
            query_path=tmp_path / "fetch_continents.rq", table_name="continent_raw", source="wikidata"
        )

        assert result == 2
