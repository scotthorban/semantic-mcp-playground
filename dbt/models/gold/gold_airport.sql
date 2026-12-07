{{
    config(
        materialized='incremental',
        incremental_strategy='merge',
        unique_key='airport_id',
        alias='airport',
        schema='gold',
        tags=['gold', 'wikidata']
    )
}}

-- Reads from slvr_l2.airport and populates the gold.airport fact table with one row per airport.
--
-- This is a fact table in the Kimball dimensional model, containing detailed airport information
-- with foreign key reference to gold.country. The model uses incremental merge strategy to
-- preserve inserted_at timestamps on updates.
--
-- Airports without a country_id, without valid coordinates (longitude/latitude), or whose
-- country_id does not exist in gold.country are excluded (the NOT NULL and foreign key constraints
-- require valid references).

{% if is_incremental() %}
WITH existing_data AS (
    SELECT
        airport_id,
        inserted_at
    FROM {{ this }}
),
source_data AS (
{% else %}
WITH source_data AS (
{% endif %}
    SELECT
        a.airport_id,
        a.airport_name,
        a.iata_code,
        a.longitude,
        a.latitude,
        a.country_id,
        a.data_source
    FROM {{ ref('slvr_l2_airport') }} a
    INNER JOIN {{ ref('gold_country') }} c
        ON a.country_id = c.country_id
    WHERE a.country_id IS NOT NULL
      AND a.longitude IS NOT NULL
      AND a.latitude IS NOT NULL
)

SELECT
    source_data.airport_id,
    source_data.airport_name,
    source_data.iata_code,
    source_data.longitude,
    source_data.latitude,
    source_data.country_id,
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
