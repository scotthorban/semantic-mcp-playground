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
