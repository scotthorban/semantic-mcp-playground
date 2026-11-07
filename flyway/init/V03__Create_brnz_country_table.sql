-- DDL for the bronze-layer country_raw table.
-- Uses a single payload column to store the data to account for future schema evolution.
CREATE TABLE brnz.country_raw
(
    record_id   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    payload     JSONB       NOT NULL,
    source      TEXT        NOT NULL DEFAULT 'wikidata',
    inserted_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
