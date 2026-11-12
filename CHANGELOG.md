# Change Log

All changes to this project will be documented in this file.

This format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
This project adheres to [semantic versioning](https://semver.org/).

## 0.3.0

- Add a `dbt` subproject (dbt-postgres) that declares `brnz.airport_raw`, `brnz.country_raw` and
  `brnz.continent_raw` as sources, with `not_null`/`unique` tests and a loose freshness check on
  `inserted_at`.
- Add a one-off `dbt` service to `docker-compose.yaml` that runs `dbt build` after `flyway-init`
  completes successfully.
- Add an optional `dbt-docs` service to `docker-compose.yaml`, behind the `docs` profile. It
  generates the dbt docs and serves them, including the lineage graph, on http://localhost:8080.

## 0.2.0

- Add a Python-based `data_ingestion` subproject containing data fetchers for continent, country
  and airport data from wikidata. These fetchers load data into the tables in a specified database
  defaulting to the local Postgres instance managed by docker compose.
- Add `brnz.continent_raw` table and drop the `DEFAULT 'wikidata'` on the bronze `source` columns,
  so the fetching process supplies the source explicitly.
- Rename the bronze tables' `source` column to `data_source`, since `source` is a recognised (if
  unreserved) PostgreSQL keyword.

## 0.1.0

- Initialise project.
- Add `docker-compose.yaml` with postgres container and flyway container.
- Add medallion schemas and bronze airport_raw & country_raw table creation to flyway schema 
  migration. 
