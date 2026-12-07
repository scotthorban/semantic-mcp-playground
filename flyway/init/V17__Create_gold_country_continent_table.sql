-- Creates the gold.country_continent bridge table, resolving the many-to-many relationship
-- between countries and continents.

CREATE TABLE gold.country_continent (
    country_id BIGINT NOT NULL,
    continent_id BIGINT NOT NULL,
    data_source TEXT NOT NULL,
    inserted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (country_id, continent_id),
    CONSTRAINT fk_country_continent_country
        FOREIGN KEY (country_id)
        REFERENCES gold.country(country_id)
        ON DELETE CASCADE,
    CONSTRAINT fk_country_continent_continent
        FOREIGN KEY (continent_id)
        REFERENCES gold.continent(continent_id)
        ON DELETE CASCADE
);
