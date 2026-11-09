# Change Log

All changes to this project will be documented in this file.

This format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
This project adheres to [semantic versioning](https://semver.org/).

## 0.2.0

- Add `brnz.continent_raw` table and drop the `DEFAULT 'wikidata'` on the bronze `source` columns,
  so the fetching process supplies the source explicitly.
- Add reusable Wikidata SPARQL fetch-and-load pipeline in `data_ingestion` (`sparql_client`,
  `models`, `db`, `pipeline`), with `tenacity`-based retry/backoff and truncate-and-reload
  semantics into the bronze tables.
- Add `fetch-airports`, `fetch-countries` and `fetch-continents` scripts, each a thin wrapper
  around the shared pipeline, registered as `uv run` console scripts.
- Add a `Dockerfile` for `data_ingestion`.
- Rename the bronze tables' `source` column to `data_source`, since `source` is a recognised
  (if unreserved) PostgreSQL keyword.
- Add `fetch_all.py` / `fetch-all` console script, running `fetch-continents`, `fetch-countries`
  then `fetch-airports` in sequence within a single process. `docker-compose.yaml` now runs a
  single `fetch-all` service after the Flyway migrations complete, instead of one service per
  fetcher, so adding future fetchers only means appending to `FETCHERS` in `fetch_all.py`, not
  adding new Compose services.


## 0.1.0

- Initialise project. 
- Add `docker-compose.yaml` with postgres container and flyway container. 
- Add medallion schemas and bronze airport_raw & country_raw table creation to flyway schema migration. 
