"""Orchestrates a single fetch-parse-load run: SPARQL query -> Postgres bronze table.

This is the one piece of logic shared by every dataset-specific fetcher script. Each script in
`data_ingestion.fetchers` only needs to supply *which* query, table and source label to use;
everything else (HTTP retry, response parsing, truncate-and-load) lives here, so adding a new
dataset means adding a new ~10-line script rather than duplicating this logic.
"""

from pathlib import Path

from common_py.logger import get_logger

from data_ingestion.config import DbSettings, WikidataSettings
from data_ingestion.db import bronze_table, create_db_engine, truncate_and_load
from data_ingestion.models import flatten_bindings
from data_ingestion.sparql_client import load_query, run_query

logger = get_logger(name=__name__)


def run_fetch_pipeline(
    query_path: Path,
    table_name: str,
    source: str,
    db_settings: DbSettings | None = None,
    wikidata_settings: WikidataSettings | None = None,
) -> int:
    """Fetch a SPARQL query's results from Wikidata and load them into a bronze table.

    Parameters:
        query_path: Path to the `.rq` file to execute.
        table_name: Name of the bronze table to truncate and load, e.g. "airport_raw".
        source: Value to record in the table's `data_source` column, e.g. "wikidata".
        db_settings: Database connection settings. Defaults to `DbSettings()` (env-driven).
        wikidata_settings: Wikidata client settings. Defaults to `WikidataSettings()` (env-driven).

    Returns:
        The number of rows loaded into the bronze table.
    """
    logger.info("Loading query from %s", query_path)
    query = load_query(path=query_path)

    logger.info("Querying Wikidata for table %s", table_name)
    response = run_query(query=query, settings=wikidata_settings)
    rows = flatten_bindings(bindings=response.results.bindings)
    logger.info("Received %d row(s) from Wikidata", len(rows))

    engine = create_db_engine(settings=db_settings)
    table = bronze_table(name=table_name)
    inserted = truncate_and_load(engine=engine, table=table, rows=rows, source=source)
    logger.info("Loaded %d row(s) into %s.%s", inserted, table.schema, table.name)

    return inserted
