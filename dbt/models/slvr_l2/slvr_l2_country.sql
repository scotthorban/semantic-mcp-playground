{{
    config(
        materialized='incremental',
        incremental_strategy='merge',
        unique_key='country_id',
        alias='country',
        schema='slvr_l2',
        tags=['slvr_l2', 'wikidata']
    )
}}

-- Transforms slvr_l1_country into a data-quality and normalization layer: renames area to
-- area_km2 for unit clarity, rounds population to 4 significant figures for readability, and
-- switches from record_id (1:1 bronze lineage) to country_id (business key) as the primary key.
--
-- continent_names from slvr_l1_country is intentionally dropped: the country-to-continent
-- relationship is normalized into the slvr_l2.country_continent bridge table (see
-- slvr_l2_country_continent.sql) instead of being stored as a comma-separated string.
--
-- No deduplication is needed: fetch_countries.rq's GROUP BY ensures one row per country_id in
-- bronze, so slvr_l1_country already has one row per country_id (unlike slvr_l1_airport, which
-- has multiple bronze-derived rows per airport_id due to OPTIONAL clauses).
--
-- The country_name IS NOT NULL filter is defensive: fetch_countries.rq uses the label service
-- to provide English labels, so this should never actually drop a row, but keeping the filter
-- here matches the defensive pattern used in slvr_l2_airport/slvr_l2_continent and guards
-- against any future change to the source query.
--
-- Materialization: incremental merge strategy. On each run, dbt compares the source data to the
-- existing table by country_id and performs a SQL MERGE: INSERT new countries, UPDATE changed
-- countries. The inserted_at timestamp is preserved on UPDATEs (via LEFT JOIN to existing_data)
-- and only set to now() on INSERTs.
--
-- Model name is layer-prefixed (slvr_l2_country, not country) because slvr_l1_country also
-- exists and dbt model names must be unique project-wide. alias='country' plus
-- schema='slvr_l2' keep the physical relation as the plain slvr_l2.country table Flyway created
-- (V12) -- schema='slvr_l2' only resolves correctly because of the generate_schema_name macro
-- override. See dbt/AGENTS.md's "Layer-prefixed model naming" section.

{% if is_incremental() %}
WITH existing_data AS (
    SELECT
        country_id,
        inserted_at
    FROM {{ this }}
),
source_data AS (
{% else %}
WITH source_data AS (
{% endif %}
    SELECT
        country_id,
        country_name,
        iso2,
        iso3,
        area AS area_km2,
        {{ round_to_sig_figs('population', 4) }} AS population,
        data_source
    FROM {{ ref('slvr_l1_country') }}
    WHERE country_name IS NOT NULL
)

SELECT
    source_data.country_id,
    source_data.country_name,
    source_data.iso2,
    source_data.iso3,
    source_data.area_km2,
    source_data.population,
    source_data.data_source,
    {% if is_incremental() %}
        COALESCE(existing_data.inserted_at, now())
    {% else %}
        now()
    {% endif %} AS inserted_at
FROM source_data
{% if is_incremental() %}
LEFT JOIN existing_data
    ON source_data.country_id = existing_data.country_id
{% endif %}
