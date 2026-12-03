{{
    config(
        materialized='incremental',
        incremental_strategy='merge',
        unique_key='airport_id',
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
-- Materialization: incremental merge strategy. On each run, dbt compares the source data to the
-- existing table by airport_id and performs a SQL MERGE: INSERT new airports, UPDATE changed
-- airports. The dedup logic (ROW_NUMBER ranking) applies to the incremental slice only when
-- is_incremental() is true, meaning it only considers new/changed airports from slvr_l1 on
-- incremental runs. The inserted_at timestamp is preserved on UPDATEs (via LEFT JOIN to
-- existing_data) and only set to now() on INSERTs.
--
-- Model name is layer-prefixed (slvr_l2_airport, not airport) because slvr_l1_airport also
-- exists and dbt model names must be unique project-wide. alias='airport' plus
-- schema='slvr_l2' keep the physical relation as the plain slvr_l2.airport table Flyway created
-- (V10) -- schema='slvr_l2' only resolves correctly because of the generate_schema_name macro
-- override. See dbt/AGENTS.md's "Layer-prefixed model naming" section.

{% if is_incremental() %}
WITH existing_data AS (
    SELECT
        airport_id,
        inserted_at
    FROM {{ this }}
),
ranked_airports AS (
{% else %}
WITH ranked_airports AS (
{% endif %}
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
,

source_data AS (
    SELECT
        airport_id,
        airport_name,
        country_id,
        iata_code,
        {{ parse_wkt_point_longitude('coordinates') }} AS longitude,
        {{ parse_wkt_point_latitude('coordinates') }} AS latitude,
        data_source
    FROM ranked_airports
    WHERE precision_rank = 1
)

SELECT
    source_data.airport_id,
    source_data.airport_name,
    source_data.country_id,
    source_data.iata_code,
    source_data.longitude,
    source_data.latitude,
    source_data.data_source,
    {% if is_incremental() %}
        COALESCE(existing_data.inserted_at, now())
    {% else %}
        now()
    {% endif %} AS inserted_at
FROM source_data
{% if is_incremental() %}
LEFT JOIN existing_data
    ON source_data.airport_id = existing_data.airport_id
{% endif %}
