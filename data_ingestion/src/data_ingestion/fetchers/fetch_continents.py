"""Fetches continent reference data from Wikidata into brnz.continent_raw."""

from pathlib import Path

from data_ingestion.pipeline import run_fetch_pipeline

QUERY_PATH = Path(__file__).resolve().parent.parent / "sparql_queries" / "fetch_continents.rq"
TABLE_NAME = "continent_raw"
SOURCE = "wikidata"


def main() -> None:
    """Entry point: fetch continents from Wikidata and load them into brnz.continent_raw."""
    run_fetch_pipeline(query_path=QUERY_PATH, table_name=TABLE_NAME, source=SOURCE)


if __name__ == "__main__":
    main()
