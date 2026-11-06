-- DDL for the bronze-layer airport table.
CREATE TABLE brnz.airport (
    airport VARCHAR NOT NULL,
    airportLabel VARCHAR NOT NULL,
    country VARCHAR NOT NULL,
    countryLabel VARCHAR NOT NULL,
    iata VARCHAR NULL,
    coords VARCHAR NULL
);
