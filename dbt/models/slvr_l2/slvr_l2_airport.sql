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
-- precise/noisy relative to the others for the same airport.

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
