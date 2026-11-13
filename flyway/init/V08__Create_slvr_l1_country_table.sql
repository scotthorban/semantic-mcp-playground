-- DDL for the silver-l1-layer country table. Same shape rationale as slvr_l1.continent (see
-- V07): record_id is a plain PRIMARY KEY (1:1 lineage to the source brnz.country_raw row, not an
-- independently generated identity), and inserted_at reflects slvr_l1 load time.
--
-- continent_labels is kept as the raw comma-separated text from the bronze payload -- splitting
-- it into a proper one-to-many relationship is slvr_l2 work, not slvr_l1.
CREATE TABLE slvr_l1.country
(
    record_id        BIGINT PRIMARY KEY,
    wikidata_id      BIGINT      NOT NULL,
    name             TEXT,
    iso2             TEXT        NOT NULL,
    iso3             TEXT,
    area             NUMERIC,
    population       NUMERIC,
    continent_labels TEXT,
    data_source      TEXT        NOT NULL,
    inserted_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
