-- The default 'wikidata' value on brnz.*_raw.source columns is removed.
-- The fetching process must now supply the source value explicitly, rather than the schema assuming it.
ALTER TABLE brnz.airport_raw ALTER COLUMN source DROP DEFAULT;
ALTER TABLE brnz.country_raw ALTER COLUMN source DROP DEFAULT;
