-- 'source' is a recognised (if unreserved) PostgreSQL keyword. Renaming to 'data_source' avoids
-- relying on an identifier that overlaps with the grammar, for clarity and future-proofing.
ALTER TABLE brnz.airport_raw RENAME COLUMN source TO data_source;
ALTER TABLE brnz.country_raw RENAME COLUMN source TO data_source;
ALTER TABLE brnz.continent_raw RENAME COLUMN source TO data_source;
