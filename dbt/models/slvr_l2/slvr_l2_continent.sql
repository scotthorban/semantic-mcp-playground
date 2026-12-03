{{
    config(
        materialized='incremental',
        incremental_strategy='merge',
        unique_key='continent_id',
        alias='continent',
        schema='slvr_l2',
        tags=['slvr_l2', 'wikidata']
    )
}}

-- Transforms slvr_l1_continent into a data-quality and normalization layer: renames area to
-- area_km2 for unit clarity, rounds population to 4 significant figures for readability, and
-- switches from record_id (1:1 bronze lineage) to continent_id (business key) as the primary key.
--
-- fetch_continents.rq hardcodes exactly 7 continents via VALUES and doesn't GROUP BY, so there
-- are no duplicates to deduplicate here (unlike slvr_l2_airport) -- this is purely data quality.
--
-- The continent_name IS NOT NULL filter is defensive: fetch_continents.rq now requires an English
-- label at the SPARQL source, so this should never actually drop a row, but keeping the filter
-- here guards against any future change to the source query.
--
-- Materialization: incremental merge strategy. On each run, dbt compares the source data to the
-- existing table by continent_id and performs a SQL MERGE: INSERT new continents, UPDATE changed
-- continents. The inserted_at timestamp is preserved on UPDATEs (via LEFT JOIN to existing_data)
-- and only set to now() on INSERTs.
--
-- Model name is layer-prefixed (slvr_l2_continent, not continent) because slvr_l1_continent also
-- exists and dbt model names must be unique project-wide. alias='continent' plus
-- schema='slvr_l2' keep the physical relation as the plain slvr_l2.continent table Flyway created
-- (V11) -- schema='slvr_l2' only resolves correctly because of the generate_schema_name macro
-- override. See dbt/AGENTS.md's "Layer-prefixed model naming" section.

{% if is_incremental() %}
WITH existing_data AS (
    SELECT
        continent_id,
        inserted_at
    FROM {{ this }}
),
source_data AS (
{% else %}
WITH source_data AS (
{% endif %}
    SELECT
        continent_id,
        continent_name,
        area AS area_km2,
        {{ round_to_sig_figs('population', 4) }} AS population,
        data_source
    FROM {{ ref('slvr_l1_continent') }}
    WHERE continent_name IS NOT NULL
)

SELECT
    source_data.continent_id,
    source_data.continent_name,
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
    ON source_data.continent_id = existing_data.continent_id
{% endif %}
