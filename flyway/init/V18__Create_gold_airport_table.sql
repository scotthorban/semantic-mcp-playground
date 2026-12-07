-- Create the gold.airport fact table (Kimball dimensional model).
--
-- This is a fact table in the dimensional model, containing detailed airport information with a
-- foreign key reference to the gold.country dimension. Each row represents one airport.
--
-- The longitude/latitude columns are constrained to valid geographic coordinate ranges
-- (-180 to 180 for longitude, -90 to 90 for latitude).
--
-- The country_id foreign key enforces referential integrity with the gold.country dimension table,
-- allowing navigation from airport facts to country and (via the bridge table) continent dimensions.
--
-- iata_code is nullable (not all airports have IATA codes).

CREATE TABLE gold.airport (
    airport_id  BIGINT         PRIMARY KEY,
    airport_name TEXT           NOT NULL,
    iata_code    TEXT,
    longitude    NUMERIC(9, 6)  NOT NULL,
    latitude     NUMERIC(8, 6)  NOT NULL,
    country_id   BIGINT         NOT NULL,
    data_source  TEXT           NOT NULL,
    inserted_at  TIMESTAMPTZ    NOT NULL DEFAULT now(),
    
    CONSTRAINT airport_longitude_range CHECK (longitude >= -180 AND longitude <= 180),
    CONSTRAINT airport_latitude_range CHECK (latitude >= -90 AND latitude <= 90),
    CONSTRAINT fk_airport_country FOREIGN KEY (country_id) REFERENCES gold.country(country_id)
);
