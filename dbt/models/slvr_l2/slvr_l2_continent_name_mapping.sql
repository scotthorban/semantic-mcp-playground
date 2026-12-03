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
