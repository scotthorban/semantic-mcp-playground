"""A small client for executing SPARQL queries against the Wikidata query service.

Kept deliberately generic: it knows nothing about airports, countries or continents, only how to
load a `.rq` file from disk and execute it against a SPARQL endpoint, with basic retry/backoff for
transient failures.
"""

import json
from pathlib import Path

import requests
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from data_ingestion.config import WikidataSettings
from data_ingestion.models import SparqlResponse

RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})


def load_query(path: Path) -> str:
    """Read a SPARQL query file from disk.

    Parameters:
        path: Path to a `.rq` file.

    Returns:
        The raw query text.
    """
    return path.read_text(encoding="utf-8")


def _is_retryable_error(exc: BaseException) -> bool:
    """Return True if the given exception represents a transient failure worth retrying."""
    if isinstance(exc, requests.exceptions.Timeout | requests.exceptions.ConnectionError):
        return True
    if isinstance(exc, requests.exceptions.HTTPError):
        response = exc.response
        return response is not None and response.status_code in RETRYABLE_STATUS_CODES
    # Wikidata's public endpoint occasionally aborts an expensive query mid-stream under load,
    # returning HTTP 200 with a truncated body containing a server-side TimeoutException instead
    # of completing the JSON document. This tends to be transient, so it is worth retrying rather
    # than failing the whole fetch outright.
    return isinstance(exc, json.JSONDecodeError)


def run_query(query: str, settings: WikidataSettings | None = None) -> SparqlResponse:
    """Execute a SPARQL query against the configured endpoint and parse the JSON response.

    Transient failures (timeouts, connection errors, and 429/5xx responses) are retried with
    exponential backoff, up to `settings.retry_attempts` attempts in total.

    Parameters:
        query: The raw SPARQL query text to execute.
        settings: Wikidata client settings. Defaults to `WikidataSettings()` (env-driven) if omitted.

    Returns:
        The parsed SPARQL JSON response.

    Raises:
        requests.exceptions.RequestException: If the request ultimately fails after all retries.
    """
    settings = settings or WikidataSettings()

    @retry(
        retry=retry_if_exception(predicate=_is_retryable_error),
        stop=stop_after_attempt(max_attempt_number=settings.retry_attempts),
        wait=wait_exponential(multiplier=settings.retry_backoff_seconds),
        reraise=True,
    )
    def _execute() -> SparqlResponse:
        response = requests.get(
            url=settings.endpoint_url,
            params={"query": query, "format": "json"},
            headers={"User-Agent": settings.user_agent, "Accept": "application/sparql-results+json"},
            timeout=settings.timeout_seconds,
        )
        response.raise_for_status()
        # Some Wikidata labels contain raw control characters (e.g. literal newlines) that are
        # technically invalid in strict JSON. requests/json's default strict parser rejects them,
        # so we parse leniently rather than failing on otherwise well-formed, large responses.
        payload = json.loads(s=response.text, strict=False)
        return SparqlResponse.model_validate(obj=payload)

    return _execute()
