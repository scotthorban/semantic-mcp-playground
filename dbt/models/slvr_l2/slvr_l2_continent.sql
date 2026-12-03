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
