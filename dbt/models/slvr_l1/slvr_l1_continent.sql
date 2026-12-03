{{
    config(
        materialized='incremental',
        incremental_strategy='append',
        pre_hook='TRUNCATE TABLE {{ this }}',
        alias='continent',
        tags=['slvr_l1', 'wikidata']
    )
}}

-- Flattens brnz.continent_raw.payload into typed columns. The pre_hook truncate plus append
-- strategy fully reloads this table on every run without dbt ever issuing CREATE/DROP against it
-- (slvr_l1.continent is created by Flyway migration V07) -- see dbt/AGENTS.md.
--
-- inserted_at is set to now() explicitly: dbt's incremental "append" strategy always inserts
-- into every column of the pre-existing target relation (not just the columns selected here), so
-- relying on slvr_l1.continent's own DEFAULT now() isn't an option -- the insert's column list is
-- generated from the target table's actual columns, which would otherwise select a non-existent
-- "inserted_at" from the temp relation. now() here reflects slvr_l1 load time, not brnz load
-- time, matching the same "timestamp at insert" semantics brnz's DEFAULT now() provides.
SELECT
    record_id,
    {{ extract_wikidata_id("payload->>'continent'") }} AS continent_id,
    payload->>'continentLabel' AS continent_name,
    CAST(payload->>'area' AS NUMERIC) AS area,
    CAST(payload->>'population' AS NUMERIC) AS population,
    data_source,
    now() AS inserted_at
FROM {{ source('brnz', 'continent_raw') }}
