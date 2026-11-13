-- DDL for the silver-l1-layer airport table. Same shape rationale as slvr_l1.continent/country
-- (see V07/V08): record_id is a plain PRIMARY KEY (1:1 lineage to the source brnz.airport_raw
-- row), and inserted_at reflects slvr_l1 load time.
--
-- record_id is NOT unique on wikidata_id here: brnz.airport_raw's SPARQL query has no GROUP BY,
-- so a single airport can legitimately produce multiple bronze rows (e.g. multiple IATA codes or
-- coordinate statements via its OPTIONAL clauses). slvr_l1 preserves that 1:1 lineage with
-- bronze rather than deduplicating; collapsing to one row per airport is slvr_l2 work.
--
-- coordinates is kept as the raw WKT string ("Point(lon lat)") from the bronze payload --
-- splitting it into separate longitude/latitude columns is slvr_l2 work.
CREATE TABLE slvr_l1.airport
(
    record_id           BIGINT PRIMARY KEY,
    wikidata_id         BIGINT      NOT NULL,
    name                TEXT,
    country_wikidata_id BIGINT      NOT NULL,
    iata_code           TEXT,
    coordinates         TEXT,
    data_source         TEXT        NOT NULL,
    inserted_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);
