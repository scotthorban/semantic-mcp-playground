{{
    config(
        materialized='incremental',
        incremental_strategy='append',
        pre_hook='TRUNCATE TABLE {{ this }}',
        alias='airport',
        tags=['slvr_l1', 'wikidata']
    )
}}

-- Flattens brnz.airport_raw.payload into typed columns. Same incremental+truncate+append
-- pattern as continent.sql/country.sql (see models/slvr_l1/continent.sql for the rationale).
--
-- Model name is layer-prefixed (slvr_l1_airport, not airport) because slvr_l2_airport also
-- exists and dbt model names must be unique project-wide, not just per-folder. alias='airport'
-- keeps the physical relation plain (slvr_l1.airport, as Flyway V09 created it) -- see
-- dbt/AGENTS.md's "Layer-prefixed model naming" section.
--
-- No deduplication: brnz.airport_raw's SPARQL query has no GROUP BY, so a single airport can
-- produce multiple bronze rows via its OPTIONAL clauses (e.g. two coordinate statements). Those
-- rows are preserved as-is here, one slvr_l1 row per bronze record_id; collapsing to one row per
-- airport is slvr_l2_airport's job (see models/slvr_l2/slvr_l2_airport.sql). coordinates is
-- likewise passed through as the raw WKT string.
SELECT
    record_id,
    {{ extract_wikidata_id("payload->>'airport'") }} AS airport_id,
    payload->>'airportLabel' AS airport_name,
    {{ extract_wikidata_id("payload->>'country'") }} AS country_id,
    payload->>'iata' AS iata_code,
    payload->>'coords' AS coordinates,
    data_source,
    now() AS inserted_at
FROM {{ source('brnz', 'airport_raw') }}
