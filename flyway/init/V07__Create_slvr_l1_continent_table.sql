-- DDL for the silver-l1-layer continent table. This is the first table in slvr_l1: dbt flattens
-- and type-casts brnz.continent_raw.payload into this table, one row per bronze record.
--
-- record_id is a plain PRIMARY KEY, not GENERATED ALWAYS AS IDENTITY, because dbt supplies the
-- exact record_id of the source brnz.continent_raw row it was derived from (1:1 lineage), rather
-- than Postgres generating a new independent value.
--
-- inserted_at uses the same DEFAULT now() mechanism as every brnz table, populated by Postgres on
-- insert rather than supplied by dbt, so it reflects when the row landed in slvr_l1, not when the
-- source row landed in brnz.
CREATE TABLE slvr_l1.continent
(
    record_id      BIGINT PRIMARY KEY,
    continent_id   BIGINT      NOT NULL,
    continent_name TEXT,
    area           NUMERIC,
    population     NUMERIC,
    data_source    TEXT        NOT NULL,
    inserted_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
