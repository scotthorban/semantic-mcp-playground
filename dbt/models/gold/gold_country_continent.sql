{{
    config(
        materialized='incremental',
        incremental_strategy='append',
        pre_hook='TRUNCATE TABLE {{ this }}',
        alias='country_continent',
        schema='gold',
        tags=['gold', 'wikidata']
    )
}}

-- gold_country_continent.sql
--
-- Bridge table resolving many-to-many relationships between countries and continents.
-- Uses TRUNCATE-and-reload strategy rather than merge because this is a mapping table
-- where the entire set of relationships should be refreshed atomically on each run.
--
-- Source: slvr_l2.country_continent
-- Target: gold.country_continent (created by Flyway V17)

SELECT
    country_id,
    continent_id,
    data_source,
    now() AS inserted_at
FROM {{ ref('slvr_l2_country_continent') }}
