-- DDL for the gold-layer continent dimension table: implements Kimball methodology dimension
-- table with one row per continent_id. This is the first dimension table in the gold layer,
-- part of a star/snowflake schema optimized for analytical queries.

CREATE TABLE gold.continent
(
    continent_id   BIGINT PRIMARY KEY,
    continent_name TEXT    NOT NULL,
    area_km2       NUMERIC CHECK (area_km2 >= 0),
    population     NUMERIC CHECK (population >= 0),
    data_source    TEXT    NOT NULL,
    inserted_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
