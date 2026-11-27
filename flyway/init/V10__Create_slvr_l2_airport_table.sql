-- DDL for the silver-l2-layer airport table: one row per airport_id, unlike slvr_l1.airport
-- (see V09), which keeps slvr_1's 1:1 lineage with bronze and can have multiple rows per
-- airport_id. airport_id is therefore the primary key here -- record_id is dropped entirely,
-- since it stops identifying a unique row once dbt collapses multiple slvr_l1 rows down to one
-- per airport (picking the row with the least precise coordinate statement; see the
-- slvr_l2_airport dbt model for the dedup rule itself).
--
-- coordinates (the raw WKT "Point(lon lat)" string in slvr_l1) is split into longitude/latitude
-- here. Both are NUMERIC(9,6) -- enough digits for +/-180.000000 and +/-90.000000 respectively,
-- matching the ~6 decimal places Wikidata's coordinate statements typically carry -- and stay
-- nullable, since some airports have no coordinate statement at all. CHECK constraints enforce
-- valid ranges at the database level (a NULL value satisfies a CHECK, so this doesn't conflict
-- with nullability); the dbt model additionally runs dbt_utils.accepted_range tests for the same
-- ranges, so a violation is caught clearly by `dbt build` rather than surfacing as a raw insert
-- failure.
--
-- airport_name is NOT NULL here: fetch_airports.rq now requires an English label at the SPARQL
-- source (airports without one are excluded before they ever reach bronze), so this table should
-- never see a null airport_name row.
CREATE TABLE slvr_l2.airport
(
    airport_id   BIGINT PRIMARY KEY,
    airport_name TEXT          NOT NULL,
    country_id   BIGINT        NOT NULL,
    iata_code    TEXT,
    longitude    NUMERIC(9, 6) CHECK (longitude BETWEEN -180 AND 180),
    latitude     NUMERIC(9, 6) CHECK (latitude BETWEEN -90 AND 90),
    data_source  TEXT          NOT NULL,
    inserted_at  TIMESTAMPTZ   NOT NULL DEFAULT now()
);
