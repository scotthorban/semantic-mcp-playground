-- DDL for the silver-l2-layer continent name mapping table: reference data for normalizing
-- continent names from Wikidata (as they appear in slvr_l1.country.continent_names) to canonical
-- continent names in slvr_l2.continent.
ALTER TABLE slvr_l2.continent ADD CONSTRAINT continent_name_unique UNIQUE (continent_name);

CREATE TABLE slvr_l2.continent_name_mapping
(
    source_name    TEXT PRIMARY KEY,
    canonical_name TEXT NOT NULL,
    FOREIGN KEY (canonical_name) REFERENCES slvr_l2.continent (continent_name)
);
