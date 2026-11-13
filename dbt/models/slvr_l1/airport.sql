{{
    config(
        materialized='incremental',
        incremental_strategy='append',
        pre_hook='TRUNCATE TABLE {{ this }}',
        tags=['slvr_l1', 'wikidata']
    )
}}

-- Flattens brnz.airport_raw.payload into typed columns. Same incremental+truncate+append
-- pattern as continent.sql/country.sql (see models/slvr_l1/continent.sql for the rationale).
--
-- No deduplication: brnz.airport_raw's SPARQL query has no GROUP BY, so a single airport can
-- produce multiple bronze rows via its OPTIONAL clauses (e.g. two coordinate statements). Those
-- rows are preserved as-is here, one slvr_l1 row per bronze record_id; collapsing to one row per
-- airport is slvr_l2 work. coordinates is likewise passed through as the raw WKT string.
SELECT
    record_id,
    {{ extract_wikidata_id("payload->>'airport'") }} AS wikidata_id,
    payload->>'airportLabel' AS name,
    {{ extract_wikidata_id("payload->>'country'") }} AS country_wikidata_id,
    payload->>'iata' AS iata_code,
    payload->>'coords' AS coordinates,
    data_source,
    now() AS inserted_at
FROM {{ source('brnz', 'airport_raw') }}
