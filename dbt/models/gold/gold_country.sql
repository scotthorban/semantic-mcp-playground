{{
    config(
        materialized='incremental',
        incremental_strategy='merge',
        unique_key='country_id',
        alias='country',
        schema='gold',
        tags=['gold', 'wikidata']
    )
}}

-- Populates the gold.country dimension table from slvr_l2.country. This is a Kimball-style
-- dimension table in the gold layer's star/snowflake schema. The incremental merge strategy
-- preserves inserted_at timestamps on updates while allowing data quality improvements to flow
-- through from upstream silver layers. The relationship to gold.continent is modeled via the
-- gold.country_continent bridge table, not via a direct foreign key on this table.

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
        area_km2,
        population,
        data_source
    FROM {{ ref('slvr_l2_country') }}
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
