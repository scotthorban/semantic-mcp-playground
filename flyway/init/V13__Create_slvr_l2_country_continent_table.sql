-- DDL for the silver-l2-layer country_continent bridge table: many-to-many relationship between
-- countries and continents, extracted from slvr_l1.country's comma-separated continent_names
-- column.
--
-- A single country can be associated with multiple continents (e.g. Turkey spans Europe and Asia,
-- Russia spans Europe and Asia, Egypt spans Africa and Asia), so the composite primary key is
-- (country_id, continent_id) rather than country_id alone.
--
-- Foreign key constraints enforce referential integrity: every country_id must exist in
-- slvr_l2.country, and every continent_id must exist in slvr_l2.continent. These constraints are
-- safe because dbt's execution order ensures slvr_l2_country and slvr_l2_continent are populated
-- before slvr_l2_country_continent runs (via ref() dependencies).
--
-- The dbt model that populates this table (dbt/models/slvr_l2/slvr_l2_country_continent.sql)
-- splits the comma-separated continent_names string from slvr_l1.country, maps each continent
-- label to its continent_id (including the special "Insular Oceania" -> Oceania mapping), and
-- creates one row per (country_id, continent_id) pair.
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
