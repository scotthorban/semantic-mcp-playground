{{
    config(
        materialized='incremental',
        incremental_strategy='append',
        pre_hook='TRUNCATE TABLE {{ this }} CASCADE',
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
-- Model name is layer-prefixed (slvr_l2_continent, not continent) because slvr_l1_continent also
-- exists and dbt model names must be unique project-wide. alias='continent' plus
-- schema='slvr_l2' keep the physical relation as the plain slvr_l2.continent table Flyway created
-- (V11) -- schema='slvr_l2' only resolves correctly because of the generate_schema_name macro
-- override. See dbt/AGENTS.md's "Layer-prefixed model naming" section.
SELECT
    continent_id,
    continent_name,
    area AS area_km2,
    {{ round_to_sig_figs('population', 4) }} AS population,
    data_source,
    now() AS inserted_at
FROM {{ ref('slvr_l1_continent') }}
WHERE continent_name IS NOT NULL
