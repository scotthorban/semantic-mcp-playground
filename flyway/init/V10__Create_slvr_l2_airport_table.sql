-- DDL for the silver-l2-layer airport table: one row per airport_id.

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
