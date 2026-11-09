"""Unit tests for data_ingestion.sparql_client."""

from pathlib import Path

import pytest
import requests
import requests_mock as requests_mock_lib

from data_ingestion.config import WikidataSettings
from data_ingestion.sparql_client import load_query, run_query

SAMPLE_JSON = {
    "head": {"vars": ["continent"]},
    "results": {"bindings": [{"continent": {"type": "uri", "value": "http://www.wikidata.org/entity/Q15"}}]},
}


@pytest.fixture
def fast_settings() -> WikidataSettings:
    """Settings with a tiny backoff so retry tests run quickly."""
    return WikidataSettings(retry_attempts=3, retry_backoff_seconds=0.01, timeout_seconds=1.0)


class TestLoadQuery:
    """Tests for load_query()."""

    def test_reads_query_file_contents(self, tmp_path: Path) -> None:
        """load_query should return the raw text of the given file."""
        query_path = tmp_path / "fetch_example.rq"
        query_path.write_text("SELECT * WHERE { ?s ?p ?o }", encoding="utf-8")

        assert load_query(path=query_path) == "SELECT * WHERE { ?s ?p ?o }"


class TestRunQuery:
    """Tests for run_query()."""

    def test_successful_response_is_parsed(
        self, requests_mock: requests_mock_lib.Mocker, fast_settings: WikidataSettings
    ) -> None:
        """A 200 response should be parsed into a SparqlResponse without retrying."""
        requests_mock.get(fast_settings.endpoint_url, json=SAMPLE_JSON)

        response = run_query(query="SELECT ?continent WHERE { ... }", settings=fast_settings)

        assert response.head.vars == ["continent"]
        assert response.results.bindings[0]["continent"].value == "http://www.wikidata.org/entity/Q15"
        assert requests_mock.call_count == 1

    def test_sets_user_agent_header(
        self, requests_mock: requests_mock_lib.Mocker, fast_settings: WikidataSettings
    ) -> None:
        """The request should include the configured User-Agent header, per Wikidata's usage policy."""
        requests_mock.get(fast_settings.endpoint_url, json=SAMPLE_JSON)

        run_query(query="SELECT ?continent WHERE { ... }", settings=fast_settings)

        assert requests_mock.last_request is not None
        assert requests_mock.last_request.headers["User-Agent"] == fast_settings.user_agent

    def test_transient_failure_then_success_is_retried(
        self, requests_mock: requests_mock_lib.Mocker, fast_settings: WikidataSettings
    ) -> None:
        """A 503 followed by a 200 should succeed after one retry."""
        requests_mock.get(
            fast_settings.endpoint_url,
            [
                {"status_code": 503},
                {"json": SAMPLE_JSON, "status_code": 200},
            ],
        )

        response = run_query(query="SELECT ?continent WHERE { ... }", settings=fast_settings)

        assert response.results.bindings[0]["continent"].value == "http://www.wikidata.org/entity/Q15"
        assert requests_mock.call_count == 2

    def test_exhausted_retries_raises(
        self, requests_mock: requests_mock_lib.Mocker, fast_settings: WikidataSettings
    ) -> None:
        """Persistent 503s should exhaust all retry attempts and raise."""
        requests_mock.get(fast_settings.endpoint_url, status_code=503)

        with pytest.raises(requests.exceptions.HTTPError):
            run_query(query="SELECT ?continent WHERE { ... }", settings=fast_settings)

        assert requests_mock.call_count == fast_settings.retry_attempts

    def test_response_with_raw_control_character_in_a_literal_is_still_parsed(
        self, requests_mock: requests_mock_lib.Mocker, fast_settings: WikidataSettings
    ) -> None:
        """Some Wikidata labels contain raw control characters (e.g. literal newlines/tabs).

        These are technically invalid per strict JSON but should still be parsed leniently rather
        than failing the whole fetch, since the rest of the response is well-formed.
        """
        raw_body = (
            '{"head": {"vars": ["continent"]}, "results": {"bindings": '
            '[{"continent": {"type": "literal", "value": "Weird\tLabel"}}]}}'
        )
        requests_mock.get(fast_settings.endpoint_url, text=raw_body)

        response = run_query(query="SELECT ?continent WHERE { ... }", settings=fast_settings)

        assert response.results.bindings[0]["continent"].value == "Weird\tLabel"

    def test_truncated_response_with_embedded_server_timeout_is_retried(
        self, requests_mock: requests_mock_lib.Mocker, fast_settings: WikidataSettings
    ) -> None:
        """Wikidata can return HTTP 200 with a truncated body + embedded TimeoutException under load.

        This should be treated as a transient failure and retried, rather than raising immediately.
        """
        truncated_body = (
            '{"head": {"vars": ["continent"]}, "results": {"bindings": [{"continent": '
            "java.util.concurrent.TimeoutException\n\tat java.util.concurrent.FutureTask"
        )
        requests_mock.get(
            fast_settings.endpoint_url,
            [
                {"text": truncated_body, "status_code": 200},
                {"json": SAMPLE_JSON, "status_code": 200},
            ],
        )

        response = run_query(query="SELECT ?continent WHERE { ... }", settings=fast_settings)

        assert response.results.bindings[0]["continent"].value == "http://www.wikidata.org/entity/Q15"
        assert requests_mock.call_count == 2

    def test_non_retryable_error_raises_immediately(
        self, requests_mock: requests_mock_lib.Mocker, fast_settings: WikidataSettings
    ) -> None:
        """A 400 Bad Request (malformed query) is not transient, so it should raise without retrying."""
        requests_mock.get(fast_settings.endpoint_url, status_code=400)

        with pytest.raises(requests.exceptions.HTTPError):
            run_query(query="SELECT ?continent WHERE { ... }", settings=fast_settings)

        assert requests_mock.call_count == 1
