{{
    config(
        materialized='incremental',
        incremental_strategy='append',
        pre_hook='TRUNCATE TABLE {{ this }}',
        alias='country',
        tags=['slvr_l1', 'wikidata']
    )
}}

-- Flattens brnz.country_raw.payload into typed columns. Same incremental+truncate+append
-- pattern as slvr_l1_continent.sql (see models/slvr_l1/slvr_l1_continent.sql for the rationale).
--
-- continent_names is passed through as-is: it's a raw comma-separated string straight from the
-- bronze payload. Splitting it into a proper relationship is slvr_l2 work, not slvr_l1.

SELECT
    record_id,
    {{ extract_wikidata_id("payload->>'country'") }} AS country_id,
    payload->>'countryLabel' AS country_name,
    payload->>'iso2' AS iso2,
    payload->>'iso3' AS iso3,
    CAST(payload->>'area' AS NUMERIC) AS area,
    CAST(payload->>'latestPopulation' AS NUMERIC) AS population,
    payload->>'continentLabels' AS continent_names,
    data_source,
    now() AS inserted_at
FROM {{ source('brnz', 'country_raw') }}
