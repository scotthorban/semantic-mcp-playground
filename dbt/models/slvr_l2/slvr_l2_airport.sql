{{
    config(
        materialized='incremental',
        incremental_strategy='append',
        pre_hook='TRUNCATE TABLE {{ this }}',
        alias='airport',
        schema='slvr_l2',
        tags=['slvr_l2', 'wikidata']
    )
}}

-- Collapses slvr_l1_airport's multiple bronze-derived rows per airport_id down to one row per
-- airport, and splits the raw WKT "Point(lon lat)" coordinates string into typed
-- longitude/latitude columns (see parse_wkt_point_longitude/parse_wkt_point_latitude).
--
-- Dedup rule: where an airport has multiple coordinate statements (varying precision), keep the
-- LEAST precise one (shortest WKT string) -- some Wikidata coordinate statements are overly
-- precise/noisy relative to the others for the same airport. Ties (equal-length strings) are
-- broken deterministically by the lowest record_id, so the result is stable across runs.
--
-- The airport_name IS NOT NULL filter is defensive: fetch_airports.rq now requires an English
-- label at the SPARQL source, so this should never actually drop a row, but keeping the filter
-- here matches the dedup query this model is based on and guards against any future change to
-- the source query.
--
-- Model name is layer-prefixed (slvr_l2_airport, not airport) because slvr_l1_airport also
-- exists and dbt model names must be unique project-wide. alias='airport' plus
-- schema='slvr_l2' keep the physical relation as the plain slvr_l2.airport table Flyway created
-- (V10) -- schema='slvr_l2' only resolves correctly because of the generate_schema_name macro
-- override. See dbt/AGENTS.md's "Layer-prefixed model naming" section.
WITH ranked_airports AS (
    SELECT
        airport_id,
        airport_name,
        country_id,
        iata_code,
        coordinates,
        data_source,
        ROW_NUMBER() OVER (
            PARTITION BY airport_id
            ORDER BY LENGTH(coordinates) NULLS LAST, record_id
        ) AS precision_rank
    FROM {{ ref('slvr_l1_airport') }}
    WHERE airport_name IS NOT NULL
)

SELECT
    airport_id,
    airport_name,
    country_id,
    iata_code,
    {{ parse_wkt_point_longitude('coordinates') }} AS longitude,
    {{ parse_wkt_point_latitude('coordinates') }} AS latitude,
    data_source,
    now() AS inserted_at
FROM ranked_airports
WHERE precision_rank = 1
