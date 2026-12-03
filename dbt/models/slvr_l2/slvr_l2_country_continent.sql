{{
    config(
        materialized='incremental',
        incremental_strategy='append',
        pre_hook='TRUNCATE TABLE {{ this }}',
        alias='country_continent',
        schema='slvr_l2',
        tags=['slvr_l2', 'wikidata']
    )
}}

-- Splits slvr_l1_country's comma-separated continent_names column into normalized bridge table
-- rows. Uses a LEFT JOIN to the continent_name_mapping reference data to map source continent
-- names to canonical names, then an INNER JOIN to slvr_l2.continent to resolve continent_ids.
--
-- A single country can be associated with multiple continents (e.g. Turkey spans Europe and Asia,
-- Russia spans Europe and Asia, Egypt spans Africa and Asia), so this model produces multiple
-- rows per country_id when continent_names contains comma-separated values.
--
-- The mapping approach:
--   1. Split comma-separated continent_names into individual source names
--   2. LEFT JOIN to continent_name_mapping to normalize (e.g., "Insular Oceania" -> "Oceania")
--   3. COALESCE fallback: if a source name isn't in the mapping, use it as-is (identity mapping)
--   4. INNER JOIN to slvr_l2.continent to resolve the continent_id from the canonical name
--   5. DISTINCT to deduplicate any cases where multiple source names map to the same canonical
--      name for the same country (e.g., if a country has both "Oceania" and "Insular Oceania")

WITH split_continents AS (
    SELECT
        country_id,
        TRIM(continent_name) AS source_continent_name,
        data_source
    FROM {{ ref('slvr_l1_country') }}
    CROSS JOIN LATERAL unnest(string_to_array(continent_names, ',')) AS continent_name
),

normalized_continents AS (
    SELECT
        split_continents.country_id,
        COALESCE(mapping.canonical_name, split_continents.source_continent_name) AS canonical_name,
        split_continents.data_source
    FROM split_continents
    LEFT JOIN {{ ref('slvr_l2_continent_name_mapping') }} mapping
        ON split_continents.source_continent_name = mapping.source_name
),

resolved_continents AS (
    SELECT
        normalized_continents.country_id,
        continent.continent_id,
        normalized_continents.data_source
    FROM normalized_continents
    INNER JOIN {{ ref('slvr_l2_continent') }} continent
        ON normalized_continents.canonical_name = continent.continent_name
)

SELECT DISTINCT
    country_id,
    continent_id,
    data_source,
    now() AS inserted_at
FROM resolved_continents
