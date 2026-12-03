# Change Log

All changes to this project will be documented in this file.

This format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
This project adheres to [semantic versioning](https://semver.org/).

## 0.5.0

- Change `fetch_airports.rq` to require an English `rdfs:label` (previously `OPTIONAL`), so
  airports with no usable name are excluded at the Wikidata source instead of being filtered by
  every downstream consumer.
- Add Flyway migration `V10` creating `slvr_l2.airport`: one row per `airport_id` (a plain
  primary key, unlike `slvr_l1.airport`'s 1:1-with-bronze `record_id`), with the raw
  `coordinates` WKT string split into `longitude`/`latitude` `NUMERIC(9,6)` columns, each with a
  `CHECK` constraint enforcing a valid range.
- Add the `dbt` model `models/slvr_l2/slvr_l2_airport.sql` (aliased to the `slvr_l2.airport`
  relation), which deduplicates `slvr_l1_airport`'s multiple bronze-derived rows per `airport_id`
  down to one, keeping the row with the least precise coordinate statement (shortest WKT string,
  ties broken by the lowest `record_id`), and splits `coordinates` into `longitude`/`latitude`
  via two new macros (`parse_wkt_point_longitude`, `parse_wkt_point_latitude`).
- Rename the `slvr_l1` airport dbt model to `slvr_l1_airport` (aliased back to the `slvr_l1.airport`
  relation, so the physical table is unchanged), since dbt model names must be unique
  project-wide and `airport` is now also used by `models/slvr_l2/`. Add a `generate_schema_name`
  macro override so a model's `schema` config routes to that schema exactly, rather than being
  concatenated onto the profile's default (`slvr_l1`) — required for `slvr_l2_airport` to land in
  `slvr_l2`.
- Add the `dbt-labs/dbt_utils` package (pinned to `1.3.0`) for its `accepted_range` generic test,
  used to validate `slvr_l2_airport.longitude`/`latitude`, alongside the database-level `CHECK`
  constraints. `dbt deps` now runs at Docker image build time, so no network access is needed at
  container start.
- Add `not_null`/`unique`/`dbt_utils.accepted_range` schema tests and a dbt unit test for
  `slvr_l2_airport`, tagged `slvr_l2`/`wikidata`.
- Change `fetch_continents.rq` to require an English `rdfs:label` (previously via the label
  service), so continents with no usable name are excluded at the Wikidata source for consistency
  with the defensive pattern used in `fetch_airports.rq`.
- Add Flyway migration `V11` creating `slvr_l2.continent`: one row per `continent_id` (business
  key as PK, unlike `slvr_l1.continent`'s 1:1-with-bronze `record_id`), with `area` renamed to
  `area_km2` for unit clarity, `population` rounded to 4 significant figures for readability, and
  `continent_name TEXT NOT NULL` enforced. Both `area_km2` and `population` have `CHECK`
  constraints enforcing positive values when not null.
- Add the `dbt` model `models/slvr_l2/slvr_l2_continent.sql` (aliased to the `slvr_l2.continent`
  relation), which passes through `slvr_l1_continent`'s one-row-per-continent data with area
  renamed and population rounded via the new `round_to_sig_figs` macro.
- Rename the `slvr_l1` continent dbt model to `slvr_l1_continent` (aliased back to the
  `slvr_l1.continent` relation, so the physical table is unchanged), following the layer-prefixed
  naming convention established for airport. Add the `round_to_sig_figs` macro (with defensive
  edge-case handling for NULL/zero/negative inputs) for population rounding.
- Add `not_null`/`unique`/`dbt_utils.accepted_range` schema tests and a dbt unit test for
  `slvr_l2_continent`, tagged `slvr_l2`/`wikidata`.

## 0.4.0

- Add Flyway migrations `V07`–`V09` creating `slvr_l1.continent`, `slvr_l1.country` and
  `slvr_l1.airport`, each with a plain `record_id BIGINT PRIMARY KEY` carrying 1:1 lineage back to
  the corresponding bronze row (not an independently generated identity).
- Add `dbt` models under `models/slvr_l1/` (`continent.sql`, `country.sql`, `airport.sql`) that
  flatten and type-cast each bronze table's `payload` JSONB into typed `slvr_l1` columns, extracting
  numeric Wikidata QIDs out of entity URIs via the new `extract_wikidata_id` macro. No
  deduplication or further normalization (e.g. splitting WKT coordinates) — that's `slvr_l2` work.
  Models use an incremental `append` strategy with a `pre_hook` `TRUNCATE`, so dbt never issues
  `CREATE`/`DROP` against tables Flyway owns.
- Add `not_null`/`unique` schema tests and dbt unit tests for all three new models, tagged
  `slvr_l1`/`wikidata`, and document the `extract_wikidata_id` macro for `dbt docs`.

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
