-- DDL for the silver-l2-layer country table: one row per country_id, using the business key
-- as primary key rather than record_id (which slvr_l1.country uses for 1:1 bronze lineage).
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
