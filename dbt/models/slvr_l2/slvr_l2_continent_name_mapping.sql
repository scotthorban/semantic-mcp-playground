{{
    config(
        materialized='incremental',
        incremental_strategy='append',
        pre_hook='TRUNCATE TABLE {{ this }}',
        alias='continent_name_mapping',
        schema='slvr_l2',
        tags=['slvr_l2', 'reference']
    )
}}

{# Explicit dependency on slvr_l2_continent ensures this model runs after the continent table is populated,
   which is required because the mapping table has a FK constraint to continent.continent_name. #}
{% set _ = ref('slvr_l2_continent') %}

-- Reference data model: maps source continent names (as they appear in Wikidata/bronze data) to
-- canonical continent names (as they exist in slvr_l2.continent).
--
-- Most mappings are identity mappings (e.g., "Africa" -> "Africa"), but some Wikidata continent
-- labels are subcategories or regional groupings that should map to a standard continent:
--   - "Insular Oceania" (a Wikidata subcategory/region used by some Pacific island countries)
--     maps to "Oceania" because fetch_continents.rq only fetches the seven standard top-level
--     continents (Africa, Asia, Europe, North America, South America, Antarctica, Oceania), not
--     regional subdivisions.
--
-- Why hard-coded: This is a small, stable reference dataset (8 rows) that rarely changes. Hard-
-- coding it in SQL keeps it version-controlled and doesn't require external CSV files or seed
-- management. Changes to mappings are made by editing this file and running `dbt build`.
--
-- Why TRUNCATE: This model replaces all data on every run (static reference data, no versioning).
-- The TRUNCATE ensures old mappings are removed if the VALUES list is updated.
--
-- Model name is layer-prefixed (slvr_l2_continent_name_mapping) with alias='continent_name_mapping'
-- and schema='slvr_l2' following the established convention for multi-layer entities.
SELECT
    source_name,
    canonical_name
FROM (VALUES
    ('Africa', 'Africa'),
    ('Asia', 'Asia'),
    ('Europe', 'Europe'),
    ('North America', 'North America'),
    ('South America', 'South America'),
    ('Antarctica', 'Antarctica'),
    ('Oceania', 'Oceania'),
    ('Insular Oceania', 'Oceania')
) AS t (source_name, canonical_name)
