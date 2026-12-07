{{
    config(
        materialized='incremental',
        incremental_strategy='merge',
        unique_key='continent_id',
        alias='continent',
        schema='gold',
        tags=['gold', 'wikidata']
    )
}}

-- Populates the gold.continent dimension table from slvr_l2.continent. This is a Kimball-style
-- dimension table in the gold layer's star/snowflake schema. The incremental merge strategy
-- preserves inserted_at timestamps on updates while allowing data quality improvements to flow
-- through from upstream silver layers.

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
        area_km2,
        population,
        data_source
    FROM {{ ref('slvr_l2_continent') }}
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
