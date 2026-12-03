-- DDL for the silver-l2-layer country table: one row per country_id, using the business key
-- as primary key rather than record_id (which slvr_l1.country uses for 1:1 bronze lineage).
--
-- area is renamed to area_km2 for unit clarity (matching slvr_l2.continent's convention), and
-- population is rounded to 4 significant figures for readability by the dbt model that populates
-- this table (see dbt/models/slvr_l2/slvr_l2_country.sql).
--
-- CHECK constraints enforce positive values for area_km2 and population when not null (nullable
-- columns pass CHECK when null, so this doesn't conflict with countries that may have null values
-- for these fields).
--
-- country_name is NOT NULL here: fetch_countries.rq's SERVICE wikibase:label provides English
-- labels for all countries, so this table should never see a null country_name row (the dbt model
-- additionally has a defensive WHERE clause filtering them out).
--
-- iso2 is NOT NULL: fetch_countries.rq requires an ISO-3166-1 alpha-2 code at the SPARQL source
-- (countries without one are excluded before they ever reach bronze), so this table should never
-- see a null iso2 row.
--
-- iso3 is nullable: not all countries have an ISO-3166-1 alpha-3 code in Wikidata.
--
-- continent_names from slvr_l1.country is intentionally not present here: the country-to-continent
-- relationship is normalized into the slvr_l2.country_continent bridge table (see V13) instead of
-- being stored as a comma-separated string.
CREATE TABLE slvr_l2.country
(
    country_id   BIGINT PRIMARY KEY,
    country_name TEXT    NOT NULL,
    iso2         TEXT    NOT NULL,
    iso3         TEXT,
    area_km2     NUMERIC CHECK (area_km2 > 0),
    population   NUMERIC CHECK (population > 0),
    data_source  TEXT    NOT NULL,
    inserted_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
