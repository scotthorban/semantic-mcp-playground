-- DDL for the silver-l2-layer country_continent bridge table: many-to-many relationship between
-- countries and continents, extracted from slvr_l1.country's comma-separated continent_names
-- column.
CREATE TABLE slvr_l2.country_continent
(
    country_id   BIGINT      NOT NULL,
    continent_id BIGINT      NOT NULL,
    data_source  TEXT        NOT NULL,
    inserted_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (country_id, continent_id),
    FOREIGN KEY (country_id) REFERENCES slvr_l2.country (country_id),
    FOREIGN KEY (continent_id) REFERENCES slvr_l2.continent (continent_id)
);
