-- DDL for the gold-layer country dimension table: implements Kimball methodology dimension
-- table with one row per country_id. This is a dimension table in the gold layer's star/snowflake
-- schema optimized for analytical queries. The table does NOT include a foreign key to
-- gold.continent; that many-to-many relationship is resolved via the gold.country_continent bridge
-- table, following the snowflake pattern where dimensions can relate to each other through bridge
-- tables rather than direct foreign keys.

CREATE TABLE gold.country
(
    country_id   BIGINT PRIMARY KEY,
    country_name TEXT    NOT NULL,
    iso2         TEXT    NOT NULL,
    iso3         TEXT,
    area_km2     NUMERIC CHECK (area_km2 >= 0),
    population   NUMERIC CHECK (population >= 0),
    data_source  TEXT    NOT NULL,
    inserted_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
