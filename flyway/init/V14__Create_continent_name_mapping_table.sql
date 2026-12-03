-- DDL for the silver-l2-layer continent name mapping table: reference data for normalizing
-- continent names from Wikidata (as they appear in slvr_l1.country.continent_names) to canonical
-- continent names in slvr_l2.continent.
--
-- Most mappings are identity mappings (e.g., "Africa" -> "Africa"), but some Wikidata continent
-- labels are subcategories or regional groupings that should map to a standard continent. For
-- example, "Insular Oceania" (a Wikidata subcategory used by some Pacific countries) maps to
-- "Oceania" (Q55643) since fetch_continents.rq only fetches the seven standard top-level
-- continents.
--
-- Data source: populated by the dbt model slvr_l2_continent_name_mapping (see
-- dbt/models/slvr_l2/slvr_l2_continent_name_mapping.sql), which hard-codes the mapping data as a
-- SELECT...FROM VALUES statement. Changes to mappings are made by editing that model file, not by
-- direct database updates.
--
-- Foreign key constraint: canonical_name must reference a valid continent in slvr_l2.continent.
-- This ensures that all normalized continent names resolve to actual continents. The dbt execution
-- order (via ref() dependencies) ensures slvr_l2_continent is populated before
-- slvr_l2_continent_name_mapping runs, so the FK constraint is always satisfied.
--
-- To enable the FK constraint, we first add a UNIQUE constraint on slvr_l2.continent.continent_name,
-- which makes semantic sense since continent names should be unique.
ALTER TABLE slvr_l2.continent ADD CONSTRAINT continent_name_unique UNIQUE (continent_name);

CREATE TABLE slvr_l2.continent_name_mapping
(
    source_name    TEXT PRIMARY KEY,
    canonical_name TEXT NOT NULL,
    FOREIGN KEY (canonical_name) REFERENCES slvr_l2.continent (continent_name)
);
