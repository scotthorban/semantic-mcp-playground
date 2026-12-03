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
--
-- The INNER JOIN ensures only valid canonical names (that exist in slvr_l2.continent) are
-- included, so the WHERE continent_id IS NOT NULL filter is no longer needed.
--
-- This model uses TRUNCATE + full reload (not incremental merge) because it depends on the
-- continent_name_mapping reference data - any change to that mapping requires reprocessing all
-- country-continent relationships to maintain consistency. See Part 2 of the refactoring plan for
-- migrating other slvr_l2 models to true incremental merge.
--
-- Model name is layer-prefixed (slvr_l2_country_continent, not country_continent) for consistency
-- with slvr_l2_country, even though there's no slvr_l1_country_continent counterpart -- the
-- continent_names string lives in slvr_l1_country instead. alias='country_continent' plus
-- schema='slvr_l2' keep the physical relation as the plain slvr_l2.country_continent table
-- Flyway created (V13) -- schema='slvr_l2' only resolves correctly because of the
-- generate_schema_name macro override. See dbt/AGENTS.md's "Layer-prefixed model naming" section.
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
