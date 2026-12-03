-- DDL for the silver-l2-layer continent table: one row per continent_id, using the business key
-- as primary key rather than record_id (which slvr_l1.continent uses for 1:1 bronze lineage).
--
-- CHECK constraints enforce positive values for area_km2 and population when not null (nullable
-- columns pass CHECK when null, so this doesn't conflict with Antarctica's legitimately null
-- population).
CREATE TABLE slvr_l2.continent
(
    continent_id   BIGINT PRIMARY KEY,
    continent_name TEXT    NOT NULL,
    area_km2       NUMERIC CHECK (area_km2 > 0),
    population     NUMERIC CHECK (population > 0),
    data_source    TEXT    NOT NULL,
    inserted_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
